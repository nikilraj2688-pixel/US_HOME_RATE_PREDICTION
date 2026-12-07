import argparse
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from database.session import SessionLocal
from database.models import State
from pipelines.ingestion.seed_all_states import seed_all_states_tier1
from models.train_pipeline import train_state_models


def main():
    parser = argparse.ArgumentParser(description="Seed all 50 states + DC and train per-state LightGBM models")
    parser.add_argument("--small", action="store_true", help="Use smaller counts (200 parcels, 600 sales per county) for quick demo")
    parser.add_argument("--force-train", action="store_true", help="Retrain even if state model artifact exists")
    args = parser.parse_args()

    parcels = int(os.getenv("PARCELS_PER_COUNTY", "200" if args.small else "400"))
    sales = int(os.getenv("SALES_PER_COUNTY", "600" if args.small else "1200"))

    db = SessionLocal()
    try:
        print(f"Seeding Tier 1 synthetic sample data for all 50 states + DC ({parcels} parcels, {sales} sales per county)...")
        rows = seed_all_states_tier1(db, parcels_per_county=parcels, sales_per_county=sales)
        print(f"Seeded {rows} new records.")

        states = db.query(State).order_by(State.state_fips).all()
        print(f"\nTraining per-state LightGBM models ({len(states)} states + DC)...")
        results = []
        for idx, st in enumerate(states, 1):
            res = train_state_models(db, st.state_fips, force=args.force_train)
            results.append((st.usps, res))
            if idx % 10 == 0 or idx == len(states):
                print(f"  Progress: {idx}/{len(states)} states trained.")

        print("\nSummary (Sample):")
        for usps, r in results[:10]:
            print(f"  {usps}: {r}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
