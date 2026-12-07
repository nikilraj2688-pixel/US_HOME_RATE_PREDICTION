import csv
import os
import sys
from sqlalchemy import func

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from database.session import SessionLocal
from database.models import County, State, Parcel, Transaction, ModelRegistry


def run_audit():
    db = SessionLocal()
    try:
        states = {s.state_fips: s.usps for s in db.query(State).all()}
        models = {m.county_fips for m in db.query(ModelRegistry).all()}
        parcel_counts = dict(db.query(Parcel.county_fips, func.count(Parcel.parcel_id)).group_by(Parcel.county_fips).all())
        sales_counts = dict(
            db.query(Parcel.county_fips, func.count(Transaction.id))
            .join(Transaction, Parcel.parcel_id == Transaction.parcel_id)
            .group_by(Parcel.county_fips)
            .all()
        )

        counties = db.query(County).order_by(County.county_fips).all()
        tier_counts = {1: 0, 2: 0, 3: 0, 4: 0}
        no_data_count = 0

        out_path = os.path.join(ROOT, "docs", "coverage_audit.csv")
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["county_fips", "state_usps", "county_name", "coverage_tier", "parcel_count", "sales_count", "has_model"])
            for c in counties:
                pc = parcel_counts.get(c.county_fips, 0)
                sc = sales_counts.get(c.county_fips, 0)
                has_m = (c.county_fips in models) or (c.state_fips in models)
                tier_counts[c.coverage_tier] = tier_counts.get(c.coverage_tier, 0) + 1
                if pc == 0:
                    no_data_count += 1
                writer.writerow([c.county_fips, states.get(c.state_fips, ""), c.name, c.coverage_tier, pc, sc, has_m])

        print(f"Total counties audited: {len(counties)}")
        print(f"Tier counts: {tier_counts}")
        print(f"Counties with 0 parcels: {no_data_count}")
        print(f"Saved audit to {out_path}")
    finally:
        db.close()


if __name__ == "__main__":
    run_audit()
