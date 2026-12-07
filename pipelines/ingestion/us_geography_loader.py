import os
import csv
from datetime import date
from sqlalchemy.orm import Session
from database.models import State, County, CoverageStatus
from pipelines.ingestion.registry import register_source, start_ingestion_run, complete_ingestion_run

# Official 50 States + DC with approximate centroids
STATES_DATA = [
    ("01", "AL", "Alabama", 32.806671, -86.791130),
    ("02", "AK", "Alaska", 61.370716, -152.404419),
    ("04", "AZ", "Arizona", 33.729759, -111.431221),
    ("05", "AR", "Arkansas", 34.969704, -92.373123),
    ("06", "CA", "California", 36.116203, -119.681564),
    ("08", "CO", "Colorado", 39.059811, -105.311104),
    ("09", "CT", "Connecticut", 41.597782, -72.755371),
    ("10", "DE", "Delaware", 39.318523, -75.507141),
    ("11", "DC", "District of Columbia", 38.897438, -77.026817),
    ("12", "FL", "Florida", 27.766279, -81.686783),
    ("13", "GA", "Georgia", 33.040619, -83.643074),
    ("15", "HI", "Hawaii", 21.094318, -157.498337),
    ("16", "ID", "Idaho", 44.240459, -114.478828),
    ("17", "IL", "Illinois", 40.349457, -88.986137),
    ("18", "IN", "Indiana", 39.849426, -86.258278),
    ("19", "IA", "Iowa", 42.011539, -93.210526),
    ("20", "KS", "Kansas", 38.526600, -96.726486),
    ("21", "KY", "Kentucky", 37.668140, -84.670067),
    ("22", "LA", "Louisiana", 31.169546, -91.867805),
    ("23", "ME", "Maine", 44.693947, -69.381927),
    ("24", "MD", "Maryland", 39.063946, -76.802101),
    ("25", "MA", "Massachusetts", 42.230171, -71.530106),
    ("26", "MI", "Michigan", 43.326618, -84.536095),
    ("27", "MN", "Minnesota", 45.694454, -93.900192),
    ("28", "MS", "Mississippi", 32.741646, -89.678696),
    ("29", "MO", "Missouri", 38.456085, -92.288368),
    ("30", "MT", "Montana", 46.921925, -110.454353),
    ("31", "NE", "Nebraska", 41.125370, -98.268082),
    ("32", "NV", "Nevada", 38.313515, -117.055374),
    ("33", "NH", "New Hampshire", 43.452492, -71.563896),
    ("34", "NJ", "New Jersey", 40.298904, -74.521011),
    ("35", "NM", "New Mexico", 34.840515, -106.248482),
    ("36", "NY", "New York", 42.165726, -74.948051),
    ("37", "NC", "North Carolina", 35.630066, -79.806419),
    ("38", "ND", "North Dakota", 47.528912, -99.784012),
    ("39", "OH", "Ohio", 40.388783, -82.764915),
    ("40", "OK", "Oklahoma", 35.565342, -96.928917),
    ("41", "OR", "Oregon", 44.572021, -122.070938),
    ("42", "PA", "Pennsylvania", 40.590752, -77.209755),
    ("44", "RI", "Rhode Island", 41.680893, -71.511780),
    ("45", "SC", "South Carolina", 33.856892, -80.945007),
    ("46", "SD", "South Dakota", 44.299782, -99.438828),
    ("47", "TN", "Tennessee", 35.747845, -86.692345),
    ("48", "TX", "Texas", 31.054487, -97.563461),
    ("49", "UT", "Utah", 40.150032, -111.862434),
    ("50", "VT", "Vermont", 44.045876, -72.710686),
    ("51", "VA", "Virginia", 37.769337, -78.169968),
    ("53", "WA", "Washington", 47.400902, -121.490494),
    ("54", "WV", "West Virginia", 38.491226, -80.954453),
    ("55", "WI", "Wisconsin", 44.268543, -89.616508),
    ("56", "WY", "Wyoming", 42.755966, -107.302490),
]

TIER_1_COUNTIES = {"53033", "48453", "17031"}


def load_us_geography(db: Session, ref_dir: str):
    register_source(
        db,
        source_id="census_fips_2020",
        name="US Census Bureau National County & State FIPS",
        source_url="https://www2.census.gov/geo/docs/reference/codes2020/national_county2020.txt",
        vintage="2020",
        licence="Public Domain (US Government)",
        description="Official FIPS codes for all 50 states, DC, and US counties.",
    )
    run = start_ingestion_run(db, "census_fips_2020", "Loading 50 states + DC and counties")

    state_map = {}
    for fips, usps, name, lat, lon in STATES_DATA:
        st = db.query(State).filter_by(state_fips=fips).first()
        if not st:
            st = State(
                state_fips=fips,
                usps=usps,
                name=name,
                lat=lat,
                lon=lon,
                coverage_tier=2,  # Tier 2 (FHFA HPI at state level)
                source="census_fips_2020",
                effective_date=date(2020, 1, 1),
                licence="Public Domain",
            )
            db.add(st)
        state_map[fips] = st
    db.commit()

    county_file = os.path.join(ref_dir, "national_county2020.txt")
    rows_ingested = len(STATES_DATA)
    rows_failed = 0

    if os.path.exists(county_file):
        with open(county_file, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f, delimiter="|")
            for row in reader:
                st_fips = row.get("STATEFP", "").strip().zfill(2)
                cnty_fips = row.get("COUNTYFP", "").strip().zfill(3)
                if st_fips not in state_map:
                    continue  # Skip territories (PR, VI, GU, etc.) for 50 states + DC scope
                full_fips = f"{st_fips}{cnty_fips}"
                name = row.get("COUNTYNAME", "").strip()
                tier = 1 if full_fips in TIER_1_COUNTIES else 3

                existing = db.query(County).filter_by(county_fips=full_fips).first()
                if not existing:
                    st_obj = state_map[st_fips]
                    cnty = County(
                        county_fips=full_fips,
                        state_fips=st_fips,
                        name=name,
                        lat=st_obj.lat,
                        lon=st_obj.lon,
                        coverage_tier=tier,
                        source="census_fips_2020",
                        effective_date=date(2020, 1, 1),
                        licence="Public Domain",
                    )
                    db.add(cnty)
                    cov = CoverageStatus(
                        state_fips=st_fips,
                        county_fips=full_fips,
                        tier=tier,
                        has_parcels=(tier == 1),
                        has_sales=(tier == 1),
                        has_assessments=(tier == 1),
                        has_hpi=(tier == 1),
                        has_zoning=(tier == 1),
                        rules_verified=(st_fips in {"06", "08", "12", "36", "48"}),
                    )
                    db.add(cov)
                    rows_ingested += 1
        db.commit()
    else:
        rows_failed += 1

    complete_ingestion_run(db, run, rows_ingested=rows_ingested, rows_failed=rows_failed)
    return rows_ingested
