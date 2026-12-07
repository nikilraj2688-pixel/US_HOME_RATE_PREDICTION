import os
import sys

# Ensure project root is on sys.path
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from passlib.context import CryptContext
from database.session import engine, SessionLocal, Base
from database.models import User
from pipelines.ingestion.us_geography_loader import load_us_geography, TIER_1_COUNTIES
from pipelines.ingestion.fhfa_acs_loader import load_fhfa_hpi_and_acs
from pipelines.ingestion.seed_tier1_counties import seed_tier1_counties
from jurisdiction.rules.seed_rules import seed_jurisdiction_rules
from models.train_pipeline import train_county_models

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def run_bootstrap():
    print("1. Creating database tables...")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        # Seed default users
        for uname, role, pw in [("viewer", "viewer", "viewer123"), ("analyst", "analyst", "analyst123"), ("admin", "admin", "admin123")]:
            if not db.query(User).filter_by(username=uname).first():
                db.add(User(username=uname, hashed_password=pwd_context.hash(pw), role=role))
        db.commit()

        ref_dir = os.path.join(ROOT, "data", "reference")
        print("2. Loading US states + DC and ~3,143 counties...")
        geo_count = load_us_geography(db, ref_dir)
        print(f"   Loaded {geo_count} geography records.")

        print("3. Loading FHFA HPI and ACS 5-year context...")
        hpi_count = load_fhfa_hpi_and_acs(db)
        print(f"   Loaded {hpi_count} HPI records.")

        print("4. Seeding 3 Tier 1 counties (5,000 parcels & 15,000 sales each)...")
        seed_count = seed_tier1_counties(db, parcels_per_county=5000, sales_per_county=15000)
        print(f"   Seeded {seed_count} Tier 1 records.")

        print("5. Seeding jurisdiction rules (50 states + DC; 5 pilot states verified)...")
        rule_count = seed_jurisdiction_rules(db)
        print(f"   Seeded {rule_count} jurisdiction rules.")

        print("6. Training benchmark-first ML models for Tier 1 counties...")
        for cfips in sorted(TIER_1_COUNTIES):
            res = train_county_models(db, cfips)
            print(f"   County {cfips}: {res}")

        print("Bootstrap complete!")
    finally:
        db.close()


if __name__ == "__main__":
    run_bootstrap()
