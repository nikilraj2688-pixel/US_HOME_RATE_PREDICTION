import random
from datetime import date, timedelta
from sqlalchemy.orm import Session
from database.models import (
    Parcel, Building, Transaction, Assessment, LandSale, ZoningRecord, CostSchedule
)
from pipelines.ingestion.registry import register_source, start_ingestion_run, complete_ingestion_run

COUNTY_CONFIGS = {
    "53033": {
        "state_fips": "53",
        "name": "King County, WA",
        "cities": [("Seattle", "98101", 47.6062, -122.3321), ("Bellevue", "98004", 47.6101, -122.2015), ("Redmond", "98052", 47.6740, -122.1215), ("Kirkland", "98033", 47.6769, -122.2060)],
        "base_ppsf": 430.0,
        "land_ppsf": 48.0,
        "authority": "King County Department of Assessments",
        "assessment_ratio": 0.94,
        "region_code": "WA-KING",
    },
    "48453": {
        "state_fips": "48",
        "name": "Travis County, TX",
        "cities": [("Austin", "78701", 30.2672, -97.7431), ("Round Rock", "78664", 30.5083, -97.6789), ("Cedar Park", "78613", 30.5052, -97.8203), ("Pflugerville", "78660", 30.4394, -97.6200)],
        "base_ppsf": 285.0,
        "land_ppsf": 24.0,
        "authority": "Travis Central Appraisal District (TCAD)",
        "assessment_ratio": 0.98,
        "region_code": "TX-TRAVIS",
    },
    "17031": {
        "state_fips": "17",
        "name": "Cook County, IL",
        "cities": [("Chicago", "60611", 41.8781, -87.6298), ("Evanston", "60201", 42.0451, -87.6877), ("Oak Park", "60302", 41.8850, -87.7845), ("Skokie", "60076", 42.0324, -87.7416)],
        "base_ppsf": 245.0,
        "land_ppsf": 22.0,
        "authority": "Cook County Assessor's Office",
        "assessment_ratio": 0.10,  # Cook County residential assessment level is 10%
        "region_code": "IL-COOK",
    },
}

STREETS = ["Oak", "Maple", "Cedar", "Pine", "Elm", "Washington", "Lakeview", "Park", "Sunset", "Highland", "River", "Forest"]
SUFFIXES = ["Ave", "St", "Blvd", "Dr", "Ln", "Way", "Ct"]
CONDITIONS = ["Fair", "Average", "Good", "Excellent"]
QUALITIES = ["Fair", "Average", "Good", "Luxury"]
PROP_TYPES = ["SFR", "SFR", "SFR", "Townhome", "Condo"]


def seed_tier1_counties(db: Session, parcels_per_county: int = 5000, sales_per_county: int = 15000):
    register_source(
        db,
        source_id="synthetic_tier1_seed_v1",
        name="Synthetic Tier-1 Pilot County Seed Generator",
        source_url="internal://pipelines/ingestion/seed_tier1_counties.py",
        vintage="2021-2025",
        licence="Synthetic Sample Data (No Private Owner Info)",
        description="Generates 5,000 parcels and 15,000 sales per Tier 1 county for demo and ML benchmarking.",
    )
    run = start_ingestion_run(db, "synthetic_tier1_seed_v1", f"Seeding {parcels_per_county} parcels & {sales_per_county} sales per Tier 1 county")

    rng = random.Random(2025)
    total_rows = 0

    # Regional Cost Schedules
    for cfips, cfg in COUNTY_CONFIGS.items():
        for q, mult in [("Fair", 0.85), ("Average", 1.0), ("Good", 1.22), ("Luxury", 1.55)]:
            db.add(CostSchedule(
                region_code=cfg["region_code"],
                property_type="SFR",
                quality=q,
                base_cost_per_sqft=round(cfg["base_ppsf"] * 0.68 * mult, 2),
                version="2025.1",
                source="RSMeans Regional Benchmark (Synthetic)",
                effective_date=date(2025, 1, 1),
                licence="Demo Reference",
            ))
        # Zoning records
        for zcode, desc, min_lot in [("R-1", "Single-Family Residential", 5000), ("R-2", "Medium Density Residential", 3500), ("R-3", "Multi-Family / Condo", 2000)]:
            db.add(ZoningRecord(
                county_fips=cfips,
                zoning_code=zcode,
                description=desc,
                min_lot_sqft=min_lot,
                max_height_ft=35.0 if zcode == "R-1" else 45.0,
                allowed_uses="Residential",
                source="synthetic_tier1_seed_v1",
                effective_date=date(2025, 1, 1),
                licence="Synthetic",
            ))
    db.commit()

    start_date = date(2021, 1, 1)
    cond_mult = {"Fair": 0.88, "Average": 1.0, "Good": 1.12, "Excellent": 1.25}
    qual_mult = {"Fair": 0.85, "Average": 1.0, "Good": 1.18, "Luxury": 1.45}

    for cfips, cfg in COUNTY_CONFIGS.items():
        parcels_batch = []
        buildings_batch = []
        assessments_batch = []
        tx_batch = []
        land_batch = []

        parcel_meta = []
        for i in range(parcels_per_county):
            city, zip_code, clat, clon = rng.choice(cfg["cities"])
            lat = round(clat + rng.uniform(-0.045, 0.045), 6)
            lon = round(clon + rng.uniform(-0.045, 0.045), 6)
            ptype = rng.choice(PROP_TYPES)
            lot_sqft = round(rng.uniform(4000, 12000) if ptype == "SFR" else rng.uniform(1200, 3500), 0)
            living_sqft = round(rng.uniform(1100, 3800) if ptype == "SFR" else rng.uniform(750, 2200), 0)
            year_built = rng.randint(1950, 2023)
            eff_age = max(1, 2025 - year_built - rng.randint(0, 5))
            beds = rng.randint(2, 5) if ptype == "SFR" else rng.randint(1, 3)
            baths = round(rng.choice([1.0, 1.5, 2.0, 2.5, 3.0, 3.5]), 1)
            cond = rng.choice(CONDITIONS)
            qual = rng.choice(QUALITIES)
            garage = rng.choice([0, 1, 2, 2, 3]) if ptype != "Condo" else rng.choice([0, 1])
            basement = round(rng.choice([0, 0, 400, 800]), 0)
            has_pool = rng.random() < (0.18 if cfips == "48453" else 0.05)

            pid = f"{cfips}-{i+1:05d}"
            addr = f"{rng.randint(100, 9999)} {rng.choice(STREETS)} {rng.choice(SUFFIXES)}"
            zoning = "R-1" if ptype == "SFR" else ("R-2" if ptype == "Townhome" else "R-3")

            parcels_batch.append({
                "parcel_id": pid,
                "source_parcel_id": f"SRC-{pid}",
                "state_fips": cfg["state_fips"],
                "county_fips": cfips,
                "address": addr,
                "city": city,
                "zip_code": zip_code,
                "census_tract": f"{cfips}010{rng.randint(1,9)}00",
                "lat": lat,
                "lon": lon,
                "parcel_area_sqft": lot_sqft,
                "frontage_ft": round(lot_sqft / 100.0, 1),
                "land_use": "Residential",
                "zoning": zoning,
                "property_type": ptype,
                "is_sample": True,
                "source": "synthetic_tier1_seed_v1",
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
                "construction_type": "Frame" if cfips != "17031" else rng.choice(["Frame", "Brick"]),
                "condition": cond,
                "quality": qual,
                "garage_spaces": garage,
                "basement_sqft": basement,
                "has_pool": has_pool,
                "renovated_year": year_built + 15 if year_built < 2000 and rng.random() < 0.3 else None,
                "source": "synthetic_tier1_seed_v1",
                "effective_date": date(2025, 1, 1),
                "licence": "Synthetic Sample Data",
            })

            # Base intrinsic 2021 value
            age_factor = max(0.65, 1.0 - eff_age * 0.004)
            base_val = (
                living_sqft * cfg["base_ppsf"] * cond_mult[cond] * qual_mult[qual] * age_factor
                + lot_sqft * cfg["land_ppsf"] * 0.5
                + garage * 15000
                + (25000 if has_pool else 0)
            )
            # Assessment (tax value) != Market value
            assessed_total = round(base_val * 1.15 * cfg["assessment_ratio"] * rng.uniform(0.90, 1.05), -2)
            assessed_land = round(assessed_total * 0.30, -2)
            assessed_imp = round(assessed_total - assessed_land, -2)

            assessments_batch.append({
                "parcel_id": pid,
                "tax_year": 2025,
                "assessed_land_value": assessed_land,
                "assessed_improvement_value": assessed_imp,
                "assessed_total_value": assessed_total,
                "assessment_ratio": cfg["assessment_ratio"],
                "exemption_flags": "Homestead" if rng.random() < 0.65 else None,
                "authority": cfg["authority"],
                "source": "synthetic_tier1_seed_v1",
                "effective_date": date(2025, 1, 1),
                "licence": "Synthetic Sample Data",
            })

            parcel_meta.append((pid, base_val))

        # Generate ~15,000 sales over 5 years (2021-2025)
        for s_idx in range(sales_per_county):
            pid, base_val = parcel_meta[s_idx % parcels_per_county]
            days_offset = rng.randint(0, 1820)
            s_date = start_date + timedelta(days=days_offset)
            # ~6% annual appreciation
            time_mult = (1.06 ** (days_offset / 365.25))
            is_arms_length = rng.random() > 0.04
            noise = rng.uniform(0.92, 1.08) if is_arms_length else rng.uniform(0.55, 0.80)
            s_price = round(base_val * time_mult * noise, -2)

            tx_batch.append({
                "parcel_id": pid,
                "sale_date": s_date,
                "sale_price": s_price,
                "deed_type": "Warranty Deed" if is_arms_length else rng.choice(["Quitclaim Deed", "Foreclosure"]),
                "is_arms_length": is_arms_length,
                "sale_flags": None if is_arms_length else "Non-arms-length",
                "verification_status": "verified" if is_arms_length else "flagged",
                "source": "synthetic_tier1_seed_v1",
                "effective_date": s_date,
                "licence": "Synthetic Sample Data",
            })

        # Generate 50 vacant land sales per county for Land Decomposition evidence
        for l_idx in range(50):
            city, zip_code, clat, clon = rng.choice(cfg["cities"])
            lot_sqft = round(rng.uniform(4500, 15000), 0)
            days_offset = rng.randint(365, 1800)
            s_date = start_date + timedelta(days=days_offset)
            s_price = round(lot_sqft * cfg["land_ppsf"] * rng.uniform(0.85, 1.15), -2)
            land_batch.append({
                "county_fips": cfips,
                "address": f"Lot {l_idx+1} {rng.choice(STREETS)} {rng.choice(SUFFIXES)}, {city}",
                "lat": round(clat + rng.uniform(-0.04, 0.04), 6),
                "lon": round(clon + rng.uniform(-0.04, 0.04), 6),
                "lot_area_sqft": lot_sqft,
                "sale_date": s_date,
                "sale_price": s_price,
                "zoning": "R-1",
                "is_arms_length": True,
                "source": "synthetic_tier1_seed_v1",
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
