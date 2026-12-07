import os
import sys
import random
from datetime import date, timedelta
from sqlalchemy.orm import Session

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from database.models import (
    State, County, CoverageStatus, Parcel, Building, Transaction,
    Assessment, LandSale, ZoningRecord, CostSchedule
)
from pipelines.ingestion.registry import register_source, start_ingestion_run, complete_ingestion_run

# State-level $/sqft base price benchmarks (synthetic, calibrated to state tiers)
STATE_BASE_PPSF = {
    "06": 460, "36": 410, "53": 420, "25": 430, "15": 510, "11": 490,
    "08": 340, "12": 295, "48": 265, "17": 245, "51": 290, "24": 285,
    "34": 330, "09": 295, "41": 330, "49": 310, "04": 285, "32": 275,
    "37": 250, "13": 235, "47": 245, "27": 240, "50": 265, "02": 255,
}

STREETS = ["Oak", "Maple", "Cedar", "Pine", "Elm", "Washington", "Lakeview", "Park", "Sunset", "Highland", "River", "Forest"]
SUFFIXES = ["Ave", "St", "Blvd", "Dr", "Ln", "Way", "Ct"]
CONDITIONS = ["Fair", "Average", "Good", "Excellent"]
QUALITIES = ["Fair", "Average", "Good", "Luxury"]
PROP_TYPES = ["SFR", "SFR", "SFR", "Townhome", "Condo"]


def seed_all_states_tier1(db: Session, parcels_per_county: int = 400, sales_per_county: int = 1200):
    register_source(
        db,
        source_id="synthetic_sample",
        name="Synthetic Sample Data Generator (All 50 States + DC)",
        source_url="internal://pipelines/ingestion/seed_all_states.py",
        vintage="2021-2025 (v2.0)",
        licence="Synthetic Sample Data (No Private Owner Info)",
        description="Generates synthetic Tier 1 parcels, sales, assessments, and land sales for 2 counties per state + DC.",
    )
    run = start_ingestion_run(db, "synthetic_sample", f"Seeding {parcels_per_county} parcels & {sales_per_county} sales per Tier 1 county")

    rng = random.Random(2025)
    states = db.query(State).all()
    total_rows = 0
    start_date = date(2021, 1, 1)
    cond_mult = {"Fair": 0.88, "Average": 1.0, "Good": 1.12, "Excellent": 1.25}
    qual_mult = {"Fair": 0.85, "Average": 1.0, "Good": 1.18, "Luxury": 1.45}

    for st in states:
        base_ppsf = float(STATE_BASE_PPSF.get(st.state_fips, rng.randint(175, 250)))
        land_ppsf = round(base_ppsf * 0.10, 2)
        region_code = f"STATE-{st.state_fips}"

        # Ensure regional cost schedule exists for this state
        if not db.query(CostSchedule).filter_by(region_code=region_code).first():
            for q, mult in [("Fair", 0.85), ("Average", 1.0), ("Good", 1.22), ("Luxury", 1.55)]:
                db.add(CostSchedule(
                    region_code=region_code,
                    property_type="SFR",
                    quality=q,
                    base_cost_per_sqft=round(base_ppsf * 0.68 * mult, 2),
                    version="2025.1",
                    source="synthetic_sample",
                    effective_date=date(2025, 1, 1),
                    licence="Synthetic Sample Data",
                ))

        # Pick existing Tier 1 counties or top 2 counties for this state
        counties = db.query(County).filter(County.state_fips == st.state_fips).order_by(County.coverage_tier.asc(), County.county_fips.asc()).all()
        target_counties = [c for c in counties if c.coverage_tier == 1]
        if not target_counties:
            target_counties = counties[:1] if st.state_fips == "11" else counties[:2]

        for cnty in target_counties:
            cnty.coverage_tier = 1
            cov = db.query(CoverageStatus).filter_by(county_fips=cnty.county_fips).first()
            if cov:
                cov.tier = 1
                cov.has_parcels = True
                cov.has_sales = True
                cov.has_assessments = True
                cov.has_hpi = True
                cov.has_zoning = True

            # Skip if already seeded
            if db.query(Parcel).filter(Parcel.county_fips == cnty.county_fips).first():
                continue

            # Ensure zoning records
            for zcode, desc, min_lot in [("R-1", "Single-Family Residential", 5000), ("R-2", "Medium Density Residential", 3500), ("R-3", "Multi-Family / Condo", 2000)]:
                db.add(ZoningRecord(
                    county_fips=cnty.county_fips,
                    zoning_code=zcode,
                    description=desc,
                    min_lot_sqft=min_lot,
                    max_height_ft=35.0,
                    allowed_uses="Residential",
                    source="synthetic_sample",
                    effective_date=date(2025, 1, 1),
                    licence="Synthetic Sample Data",
                ))

            clat = cnty.lat or st.lat or 39.0
            clon = cnty.lon or st.lon or -98.0
            city_name = cnty.name.replace(" County", "").replace(" Parish", "")
            zip_prefix = str(int(st.state_fips) * 1000 + int(cnty.county_fips[-3:]) % 900).zfill(5)

            parcels_batch, buildings_batch, assessments_batch, tx_batch, land_batch = [], [], [], [], []
            parcel_meta = []

            for i in range(parcels_per_county):
                lat = round(clat + rng.uniform(-0.05, 0.05), 6)
                lon = round(clon + rng.uniform(-0.05, 0.05), 6)
                ptype = rng.choice(PROP_TYPES)
                lot_sqft = round(rng.uniform(4000, 12000) if ptype == "SFR" else rng.uniform(1200, 3500), 0)
                living_sqft = round(rng.uniform(1100, 3600) if ptype == "SFR" else rng.uniform(750, 2100), 0)
                year_built = rng.randint(1955, 2023)
                eff_age = max(1, 2025 - year_built - rng.randint(0, 4))
                beds = rng.randint(2, 5) if ptype == "SFR" else rng.randint(1, 3)
                baths = round(rng.choice([1.0, 1.5, 2.0, 2.5, 3.0]), 1)
                cond = rng.choice(CONDITIONS)
                qual = rng.choice(QUALITIES)
                garage = rng.choice([0, 1, 2, 2]) if ptype != "Condo" else 0
                basement = round(rng.choice([0, 0, 400, 700]), 0)
                has_pool = rng.random() < 0.08
                pid = f"{cnty.county_fips}-{i+1:05d}"

                parcels_batch.append({
                    "parcel_id": pid,
                    "source_parcel_id": f"SYN-{pid}",
                    "state_fips": st.state_fips,
                    "county_fips": cnty.county_fips,
                    "address": f"{rng.randint(100, 9999)} {rng.choice(STREETS)} {rng.choice(SUFFIXES)}",
                    "city": city_name,
                    "zip_code": zip_prefix,
                    "census_tract": f"{cnty.county_fips}010100",
                    "lat": lat,
                    "lon": lon,
                    "parcel_area_sqft": lot_sqft,
                    "frontage_ft": round(lot_sqft / 100.0, 1),
                    "land_use": "Residential",
                    "zoning": "R-1" if ptype == "SFR" else "R-2",
                    "property_type": ptype,
                    "is_sample": True,
                    "source": "synthetic_sample",
                    "effective_date": date(2025, 1, 1),
                    "licence": "Synthetic Sample Data",
                })
                buildings_batch.append({
                    "parcel_id": pid,
                    "living_area_sqft": living_sqft,
                    "year_built": year_built,
                    "effective_age": eff_age,
                    "bedrooms": beds,
                    "bathrooms": baths,
                    "stories": rng.choice([1.0, 1.5, 2.0]),
                    "construction_type": "Frame",
                    "condition": cond,
                    "quality": qual,
                    "garage_spaces": garage,
                    "basement_sqft": basement,
                    "has_pool": has_pool,
                    "source": "synthetic_sample",
                    "effective_date": date(2025, 1, 1),
                    "licence": "Synthetic Sample Data",
                })

                age_factor = max(0.65, 1.0 - eff_age * 0.004)
                base_val = (
                    living_sqft * base_ppsf * cond_mult[cond] * qual_mult[qual] * age_factor
                    + lot_sqft * land_ppsf * 0.5
                    + garage * 12000
                    + (20000 if has_pool else 0)
                )
                assessed_total = round(base_val * 0.85 * rng.uniform(0.90, 1.05), -2)
                assessments_batch.append({
                    "parcel_id": pid,
                    "tax_year": 2025,
                    "assessed_land_value": round(assessed_total * 0.30, -2),
                    "assessed_improvement_value": round(assessed_total * 0.70, -2),
                    "assessed_total_value": assessed_total,
                    "assessment_ratio": 0.85,
                    "exemption_flags": "Homestead" if rng.random() < 0.6 else None,
                    "authority": f"{cnty.name} Assessor (Sample)",
                    "source": "synthetic_sample",
                    "effective_date": date(2025, 1, 1),
                    "licence": "Synthetic Sample Data",
                })
                parcel_meta.append((pid, base_val))

            for s_idx in range(sales_per_county):
                pid, base_val = parcel_meta[s_idx % parcels_per_county]
                days_offset = rng.randint(0, 1820)
                s_date = start_date + timedelta(days=days_offset)
                time_mult = 1.055 ** (days_offset / 365.25)
                is_arms = rng.random() > 0.04
                noise = rng.uniform(0.92, 1.08) if is_arms else rng.uniform(0.60, 0.80)
                tx_batch.append({
                    "parcel_id": pid,
                    "sale_date": s_date,
                    "sale_price": round(base_val * time_mult * noise, -2),
                    "deed_type": "Warranty Deed" if is_arms else "Quitclaim Deed",
                    "is_arms_length": is_arms,
                    "sale_flags": None if is_arms else "Non-arms-length",
                    "verification_status": "verified" if is_arms else "flagged",
                    "source": "synthetic_sample",
                    "effective_date": s_date,
                    "licence": "Synthetic Sample Data",
                })

            for l_idx in range(10):
                lot_sqft = round(rng.uniform(4500, 14000), 0)
                s_date = start_date + timedelta(days=rng.randint(365, 1800))
                land_batch.append({
                    "county_fips": cnty.county_fips,
                    "address": f"Lot {l_idx+1} {rng.choice(STREETS)} {rng.choice(SUFFIXES)}, {city_name}",
                    "lat": round(clat + rng.uniform(-0.04, 0.04), 6),
                    "lon": round(clon + rng.uniform(-0.04, 0.04), 6),
                    "lot_area_sqft": lot_sqft,
                    "sale_date": s_date,
                    "sale_price": round(lot_sqft * land_ppsf * rng.uniform(0.85, 1.15), -2),
                    "zoning": "R-1",
                    "is_arms_length": True,
                    "source": "synthetic_sample",
                    "effective_date": s_date,
                    "licence": "Synthetic Sample Data",
                })

            db.bulk_insert_mappings(Parcel, parcels_batch)
            db.bulk_insert_mappings(Building, buildings_batch)
            db.bulk_insert_mappings(Assessment, assessments_batch)
            db.bulk_insert_mappings(Transaction, tx_batch)
            db.bulk_insert_mappings(LandSale, land_batch)
            db.commit()
            total_rows += len(parcels_batch) + len(buildings_batch) + len(assessments_batch) + len(tx_batch) + len(land_batch)

    complete_ingestion_run(db, run, rows_ingested=total_rows)
    return total_rows
