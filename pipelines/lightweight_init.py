import os

import database.models  # Register all SQLAlchemy models

from database.session import Base, engine, SessionLocal
from database.models import State, County, JurisdictionRule
from pipelines.ingestion.us_geography_loader import load_us_geography
from jurisdiction.rules.seed_rules import seed_jurisdiction_rules


def main():
    # Create all database tables
    Base.metadata.create_all(bind=engine)
    print("Database tables created successfully.")

    db = SessionLocal()

    try:
        # Load US geography if the database is empty
        state_count = db.query(State).count()
        county_count = db.query(County).count()

        if state_count == 0 or county_count == 0:
            project_root = os.path.dirname(
                os.path.dirname(os.path.abspath(__file__))
            )
            reference_dir = os.path.join(
                project_root, "data", "reference"
            )

            rows = load_us_geography(db, reference_dir)
            print(f"Geography records processed: {rows}")
        else:
            print("Geography data already exists. Skipping.")

        # Seed jurisdiction rules if missing
        rules_count = seed_jurisdiction_rules(db)
        print(f"Jurisdiction rules added: {rules_count}")

        print("Lightweight initialization completed.")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
