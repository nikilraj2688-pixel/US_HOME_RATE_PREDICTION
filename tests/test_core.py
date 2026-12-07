import os
import sys
from datetime import date
import pytest
from fastapi.testclient import TestClient

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from apps.api.main import app
from database.session import SessionLocal
from database.models import State, County, Parcel, Building, JurisdictionRule
from comparable_sales.engine import find_and_adjust_comps

client = TestClient(app)


def test_health():
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_50_states_plus_dc_and_counties():
    r = client.get("/api/v1/coverage")
    assert r.status_code == 200
    data = r.json()
    assert data["total_states"] == 51
    assert data["total_counties"] >= 3100


def test_tier2_tier3_refuses_valuation():
    r = client.post("/api/v1/valuations", json={"parcel_id": "99999-00001", "valuation_date": "2025-11-01"})
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "insufficient_data"
    assert "Insufficient data" in data["message"]


def test_tier1_end_to_end_valuation():
    r = client.post("/api/v1/valuations", json={"parcel_id": "53033-00001", "valuation_date": "2025-11-01"})
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert data["predicted_market_value"] > 0
    assert data["lower_bound"] < data["predicted_market_value"] < data["upper_bound"]
    assert data["confidence_grade"] in ("A", "B", "C", "D")
    assert "Analytical estimate, not a certified appraisal" in data["disclaimer"]
    assert len(data["comps"]) > 0


def test_no_future_leakage_in_comps():
    db = SessionLocal()
    try:
        p = db.query(Parcel).filter(Parcel.parcel_id == "53033-00001").first()
        b = db.query(Building).filter(Building.parcel_id == "53033-00001").first()
        val_date = date(2023, 6, 1)
        res = find_and_adjust_comps(db, p, b, val_date)
        for c in res["comps"]:
            assert date.fromisoformat(c["sale_date"]) <= val_date
    finally:
        db.close()


def test_jurisdiction_rules_5_verified_rest_unverified():
    db = SessionLocal()
    try:
        verified = db.query(JurisdictionRule).filter(JurisdictionRule.verification_status == "verified").all()
        unverified = db.query(JurisdictionRule).filter(JurisdictionRule.verification_status == "not verified").all()
        assert len(verified) == 5
        assert len(unverified) == 46
    finally:
        db.close()


def test_prediction_endpoint_valid():
    r = client.post("/api/v1/predictions", json={
        "county_fips": "53033",
        "city": "Seattle",
        "zip_code": "98101",
        "property_type": "SFR",
        "living_area_sqft": 2200,
        "lot_size_sqft": 6500,
        "year_built": 2005,
        "bedrooms": 3,
        "bathrooms": 2.5,
        "valuation_date": "2025-11-01",
    })
    assert r.status_code == 200
    d = r.json()
    assert d["status"] == "ok"
    assert d["lower_bound"] <= d["predicted_market_value"] <= d["upper_bound"]
    assert d["confidence_grade"] in ("A", "B", "C", "D")
    assert len(d["comps"]) > 0
    assert len(d["drivers"]) > 0


def test_prediction_out_of_range_and_non_tier1():
    r_oor = client.post("/api/v1/predictions", json={"county_fips": "53033", "living_area_sqft": 50})
    assert r_oor.status_code == 200
    assert r_oor.json()["status"] == "insufficient_data"

    r_nt1 = client.post("/api/v1/predictions", json={"county_fips": "01001", "living_area_sqft": 2000})
    assert r_nt1.status_code == 200
    assert r_nt1.json()["status"] == "insufficient_data"


def test_texas_jurisdiction_verified_label():
    r = client.get("/api/v1/jurisdictions/48/00000")
    assert r.status_code == 200
    d = r.json()
    assert d["state_verification_status"] == "verified"
    assert "State rule: verified" in d["status_label"]


def test_unified_search_places_and_addresses():
    # Address / city
    r1 = client.get("/api/v1/search?q=Seattle")
    assert r1.status_code == 200
    assert len(r1.json()["addresses"]) > 0

    # ZIP
    r2 = client.get("/api/v1/search?q=98101")
    assert r2.status_code == 200
    assert len(r2.json()["addresses"]) > 0

    # State outside Tier 1
    r3 = client.get("/api/v1/search?q=Texas")
    assert r3.status_code == 200
    assert len(r3.json()["places"]) > 0

    # Specific address
    r4 = client.get("/api/v1/search?q=3566 Lakeview Ave")
    assert r4.status_code == 200
    assert len(r4.json()["addresses"]) >= 1

    # No match
    r5 = client.get("/api/v1/search?q=ZZZZNONEXISTENT999")
    assert r5.status_code == 200
    assert len(r5.json()["places"]) == 0
    assert len(r5.json()["addresses"]) == 0


def test_all_51_jurisdictions_have_tier1_and_model():
    from database.models import ModelRegistry
    db = SessionLocal()
    try:
        states = db.query(State).all()
        assert len(states) == 51
        for st in states:
            t1 = db.query(County).filter(County.state_fips == st.state_fips, County.coverage_tier == 1).count()
            assert t1 >= 1, f"State {st.usps} missing Tier 1 county"
            m = db.query(ModelRegistry).filter(ModelRegistry.model_version == f"lgbm_{st.state_fips}_v1").first()
            assert m is not None, f"State {st.usps} missing registered model"
    finally:
        db.close()


def test_fema_link_attributes_in_ui():
    page_tsx = os.path.join(ROOT, "apps", "web", "src", "app", "page.tsx")
    report_tsx = os.path.join(ROOT, "apps", "web", "src", "components", "ValuationReport.tsx")
    for fp in (page_tsx, report_tsx):
        with open(fp, "r", encoding="utf-8") as f:
            txt = f.read()
        assert 'href="https://msc.fema.gov/portal/home" target="_blank" rel="noopener noreferrer"' in txt
        assert 'href="https://www.fema.gov/flood-maps" target="_blank" rel="noopener noreferrer"' in txt
