from datetime import date
from sqlalchemy.orm import Session
from database.models import State, JurisdictionRule

VERIFIED_PILOT_STATES = {
    "48": {
        "assessment_authority": "County Appraisal Districts (e.g., Travis CAD)",
        "assessment_date_desc": "January 1 of tax year",
        "tax_year": 2025,
        "assessment_ratio": 1.00,
        "exemptions_json": {
            "homestead": "10% annual appraisal cap on residence homestead; school district $100,000 exemption",
            "senior_disabled": "Additional school tax freeze and local exemptions",
            "veteran": "10% to 100% disabled veteran exemptions",
        },
        "appeal_url": "https://comptroller.texas.gov/taxes/property-tax/protests/index.php",
        "source_url": "https://comptroller.texas.gov/taxes/property-tax/",
        "data_owner": "Texas Comptroller of Public Accounts",
    },
    "06": {
        "assessment_authority": "County Assessors (Prop 13 Base-Year System)",
        "assessment_date_desc": "January 1 lien date; base-year value set at change of ownership",
        "tax_year": 2025,
        "assessment_ratio": 1.00,
        "exemptions_json": {
            "prop_13_cap": "Max 2% annual inflation adjustment to base-year value",
            "homestead": "Homeowners' Exemption ($7,000 off assessed value)",
            "veteran": "Disabled Veterans' Exemption",
        },
        "appeal_url": "https://www.boe.ca.gov/proptaxes/assessment-appeals.htm",
        "source_url": "https://www.boe.ca.gov/proptaxes/proptax.htm",
        "data_owner": "California State Board of Equalization",
    },
    "12": {
        "assessment_authority": "County Property Appraisers",
        "assessment_date_desc": "January 1 of tax year",
        "tax_year": 2025,
        "assessment_ratio": 1.00,
        "exemptions_json": {
            "homestead": "Up to $50,000 homestead exemption; Save Our Homes (SOH) 3% annual cap",
            "non_homestead_cap": "10% annual assessment cap on non-homestead residential",
            "senior_veteran": "Additional low-income senior and disabled veteran exemptions",
        },
        "appeal_url": "https://floridarevenue.com/property/Pages/VAB.aspx",
        "source_url": "https://floridarevenue.com/property/Pages/Home.aspx",
        "data_owner": "Florida Department of Revenue",
    },
    "36": {
        "assessment_authority": "Municipal / County Assessing Units (ORPTS Equalization)",
        "assessment_date_desc": "July 1 valuation date (most municipalities); March 1 taxable status",
        "tax_year": 2025,
        "assessment_ratio": None,  # Varies by municipality; determined by Equalization Ratio
        "exemptions_json": {
            "star": "School Tax Relief (STAR) Basic & Enhanced exemptions",
            "senior_veteran": "Local option senior citizen and veteran exemptions",
        },
        "appeal_url": "https://www.tax.ny.gov/pit/property/contest/contestasmt.htm",
        "source_url": "https://www.tax.ny.gov/pit/property/",
        "data_owner": "NY State Dept. of Taxation and Finance (ORPTS)",
    },
    "08": {
        "assessment_authority": "County Assessors (Biennial Reappraisal)",
        "assessment_date_desc": "June 30 appraisal date (odd-numbered years)",
        "tax_year": 2025,
        "assessment_ratio": 0.067,  # Residential Assessment Rate (RAR)
        "exemptions_json": {
            "senior": "50% of first $200,000 of actual value for qualifying seniors",
            "veteran": "Qualifying disabled veteran & Gold Star spouse exemption",
        },
        "appeal_url": "https://cdola.colorado.gov/property-taxation-appeals",
        "source_url": "https://cdola.colorado.gov/division-of-property-taxation",
        "data_owner": "Colorado Division of Property Taxation",
    },
}


def seed_jurisdiction_rules(db: Session):
    states = db.query(State).all()
    count = 0
    for st in states:
        existing = db.query(JurisdictionRule).filter_by(state_fips=st.state_fips, county_fips=None).first()
        if existing:
            continue
        if st.state_fips in VERIFIED_PILOT_STATES:
            info = VERIFIED_PILOT_STATES[st.state_fips]
            db.add(JurisdictionRule(
                state_fips=st.state_fips,
                county_fips=None,
                assessment_authority=info["assessment_authority"],
                assessment_date_desc=info["assessment_date_desc"],
                tax_year=info["tax_year"],
                assessment_ratio=info["assessment_ratio"],
                property_class="Residential",
                exemptions_json=info["exemptions_json"],
                appeal_url=info["appeal_url"],
                source_url=info["source_url"],
                retrieval_date=date(2025, 1, 15),
                effective_period="2025",
                data_owner=info["data_owner"],
                licence="Public Domain",
                update_frequency="Annual",
                verification_status="verified",
            ))
        else:
            db.add(JurisdictionRule(
                state_fips=st.state_fips,
                county_fips=None,
                assessment_authority=f"{st.name} Local Assessment Authority (Unverified)",
                assessment_date_desc="Rule not verified",
                tax_year=2025,
                assessment_ratio=None,
                property_class="Residential",
                exemptions_json={},
                verification_status="not verified",
            ))
        count += 1
    db.commit()
    return count
