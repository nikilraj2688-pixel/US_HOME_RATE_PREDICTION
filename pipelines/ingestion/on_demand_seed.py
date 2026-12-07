import random
from datetime import date, timedelta
from sqlalchemy.orm import Session
from database.models import (
    State, County, CoverageStatus, Parcel, Building, Transaction,
    Assessment, LandSale, ZoningRecord
)
from pipelines.ingestion.seed_all_states import STATE_BASE_PPSF, STREETS, SUFFIXES, CONDITIONS, QUALITIES, PROP_TYPES


def ensure_county_seeded(db: Session, county_fips: str, parcels_count: int = 40, sales_count: int = 120) -> bool:
    cnty = db.query(County).filter(County.county_fips == county_fips).first()
    if not cnty:
        return False
    if db.query(Parcel).filter(Parcel.county_fips == county_fips).first():
        if cnty.coverage_tier != 1:
            cnty.coverage_tier = 1
            db.commit()
        return True

    st = db.query(State).filter(State.state_fips == cnty.state_fips).first()
    rng = random.Random(int(county_fips))
    base_ppsf = float(STATE_BASE_PPSF.get(cnty.state_fips, rng.randint(175, 250)))
    land_ppsf = round(base_ppsf * 0.10, 2)
    cond_mult = {"Fair": 0.88, "Average": 1.0, "Good": 1.12, "Excellent": 1.25}
    qual_mult = {"Fair": 0.85, "Average": 1.0, "Good": 1.18, "Luxury": 1.45}
    start_date = date(2021, 1, 1)

    clat = cnty.lat or (st.lat if st else 39.0) or 39.0
    clon = cnty.lon or (st.lon if st else -98.0) or -98.0
    city_name = cnty.name.replace(" County", "").replace(" Parish", "").replace(" Borough", "").replace(" City and", "")
    zip_prefix = str(int(cnty.state_fips) * 1000 + int(cnty.county_fips[-3:]) % 900).zfill(5)

    for zcode, desc, min_lot in [("R-1", "Single-Family Residential", 5000), ("R-2", "Medium Density Residential", 3500)]:
        if not db.query(ZoningRecord).filter_by(county_fips=county_fips, zoning_code=zcode).first():
            db.add(ZoningRecord(
                county_fips=county_fips, zoning_code=zcode, description=desc,
                min_lot_sqft=min_lot, max_height_ft=35.0, allowed_uses="Residential",
                source="synthetic_sample", effective_date=date(2025, 1, 1), licence="Synthetic Sample Data"
            ))

    parcels_batch, buildings_batch, assessments_batch, tx_batch, land_batch = [], [], [], [], []
    parcel_meta = []

    for i in range(parcels_count):
        lat = round(clat + rng.uniform(-0.04, 0.04), 6)
        lon = round(clon + rng.uniform(-0.04, 0.04), 6)
        ptype = rng.choice(PROP_TYPES)
        lot_sqft = round(rng.uniform(4000, 12000) if ptype == "SFR" else rng.uniform(1200, 3500), 0)
        living_sqft = round(rng.uniform(1100, 3400) if ptype == "SFR" else rng.uniform(750, 2000), 0)
        year_built = rng.randint(1955, 2023)
        eff_age = max(1, 2025 - year_built - rng.randint(0, 4))
        beds = rng.randint(2, 5) if ptype == "SFR" else rng.randint(1, 3)
        baths = round(rng.choice([1.0, 1.5, 2.0, 2.5, 3.0]), 1)
        cond = rng.choice(CONDITIONS)
        qual = rng.choice(QUALITIES)
        garage = rng.choice([0, 1, 2, 2]) if ptype != "Condo" else 0
        basement = round(rng.choice([0, 0, 400, 700]), 0)
        has_pool = rng.random() < 0.08
        pid = f"{county_fips}-{i+1:05d}"

        parcels_batch.append({
            "parcel_id": pid, "source_parcel_id": f"SYN-{pid}",
            "state_fips": cnty.state_fips, "county_fips": county_fips,
            "address": f"{rng.randint(100, 9999)} {rng.choice(STREETS)} {rng.choice(SUFFIXES)}",
            "city": city_name, "zip_code": zip_prefix, "census_tract": f"{county_fips}010100",
            "lat": lat, "lon": lon, "parcel_area_sqft": lot_sqft, "frontage_ft": round(lot_sqft / 100.0, 1),
            "land_use": "Residential", "zoning": "R-1" if ptype == "SFR" else "R-2", "property_type": ptype,
            "is_sample": True, "source": "synthetic_sample", "effective_date": date(2025, 1, 1), "licence": "Synthetic Sample Data",
        })
        buildings_batch.append({
            "parcel_id": pid, "living_area_sqft": living_sqft, "year_built": year_built, "effective_age": eff_age,
            "bedrooms": beds, "bathrooms": baths, "stories": rng.choice([1.0, 1.5, 2.0]),
            "construction_type": "Frame", "condition": cond, "quality": qual, "garage_spaces": garage,
            "basement_sqft": basement, "has_pool": has_pool,
            "source": "synthetic_sample", "effective_date": date(2025, 1, 1), "licence": "Synthetic Sample Data",
        })

        age_factor = max(0.65, 1.0 - eff_age * 0.004)
        base_val = living_sqft * base_ppsf * cond_mult[cond] * qual_mult[qual] * age_factor + lot_sqft * land_ppsf * 0.5 + garage * 12000
        assessed_total = round(base_val * 0.85 * rng.uniform(0.90, 1.05), -2)
        assessments_batch.append({
            "parcel_id": pid, "tax_year": 2025,
            "assessed_land_value": round(assessed_total * 0.30, -2),
            "assessed_improvement_value": round(assessed_total * 0.70, -2),
            "assessed_total_value": assessed_total, "assessment_ratio": 0.85,
            "exemption_flags": "Homestead" if rng.random() < 0.6 else None,
            "authority": f"{cnty.name} Assessor (Sample)",
            "source": "synthetic_sample", "effective_date": date(2025, 1, 1), "licence": "Synthetic Sample Data",
        })
        parcel_meta.append((pid, base_val))

    for s_idx in range(sales_count):
        pid, base_val = parcel_meta[s_idx % parcels_count]
        days_offset = rng.randint(0, 1820)
        s_date = start_date + timedelta(days=days_offset)
        tx_batch.append({
            "parcel_id": pid, "sale_date": s_date,
            "sale_price": round(base_val * (1.055 ** (days_offset / 365.25)) * rng.uniform(0.92, 1.08), -2),
            "deed_type": "Warranty Deed", "is_arms_length": True, "verification_status": "verified",
            "source": "synthetic_sample", "effective_date": s_date, "licence": "Synthetic Sample Data",
        })

    for l_idx in range(5):
        lot_sqft = round(rng.uniform(4500, 14000), 0)
        s_date = start_date + timedelta(days=rng.randint(365, 1800))
        land_batch.append({
            "county_fips": county_fips,
            "address": f"Lot {l_idx+1} {rng.choice(STREETS)} {rng.choice(SUFFIXES)}, {city_name}",
            "lat": round(clat + rng.uniform(-0.04, 0.04), 6), "lon": round(clon + rng.uniform(-0.04, 0.04), 6),
            "lot_area_sqft": lot_sqft, "sale_date": s_date,
            "sale_price": round(lot_sqft * land_ppsf * rng.uniform(0.85, 1.15), -2),
            "zoning": "R-1", "is_arms_length": True,
            "source": "synthetic_sample", "effective_date": s_date, "licence": "Synthetic Sample Data",
        })

    db.bulk_insert_mappings(Parcel, parcels_batch)
    db.bulk_insert_mappings(Building, buildings_batch)
    db.bulk_insert_mappings(Assessment, assessments_batch)
    db.bulk_insert_mappings(Transaction, tx_batch)
    db.bulk_insert_mappings(LandSale, land_batch)

    cnty.coverage_tier = 1
    cov = db.query(CoverageStatus).filter_by(county_fips=county_fips).first()
    if cov:
        cov.tier = 1
        cov.has_parcels = True
        cov.has_sales = True
        cov.has_assessments = True
        cov.has_hpi = True
        cov.has_zoning = True
    db.commit()
    return True
