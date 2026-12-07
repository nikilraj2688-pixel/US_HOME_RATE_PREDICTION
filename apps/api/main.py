import os
import sys
import uuid
from datetime import date, datetime
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import or_

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from database.session import get_db
from database.models import (
    User, State, County, Parcel, Building, Transaction, Assessment,
    MarketIndex, JurisdictionRule, CoverageStatus, CoverageRequest,
    ValuationJob, ValuationResult, ComparableSale, ModelRegistry, ModelMetric,
    SourceRegistry, SourceIngestionRun, AuditEvent
)
from apps.api.auth import pwd_context, create_access_token, get_current_user_optional, require_role
from comparable_sales.engine import find_and_adjust_comps
from land_value.engine import compute_cost_and_land
from market_value.reconciliation import reconcile_valuation
from models.predict import predict_parcel_ml
from pipelines.ingestion.on_demand_seed import ensure_county_seeded

app = FastAPI(
    title="US Property Intelligence API",
    version="1.0.0",
    description="Jurisdiction-aware US residential property valuation and market-intelligence API (all 50 states + DC).",
)

DISCLAIMER = "Analytical estimate, not a certified appraisal, lender appraisal, tax determination or legal opinion."


class ValuationRequest(BaseModel):
    parcel_id: str
    valuation_date: date = date(2025, 11, 1)
    purpose: str = "market_analysis"


class PredictionRequest(BaseModel):
    county_fips: str
    city: str = ""
    zip_code: str = ""
    lat: Optional[float] = None
    lon: Optional[float] = None
    property_type: str = "SFR"
    living_area_sqft: float = 2000.0
    lot_size_sqft: float = 6500.0
    year_built: int = 2005
    bedrooms: int = 3
    bathrooms: float = 2.5
    stories: float = 2.0
    condition: str = "Average"
    quality: str = "Average"
    garage_spaces: int = 2
    has_basement: bool = False
    has_pool: bool = False
    renovated_year: Optional[int] = None
    valuation_date: date = date(2025, 11, 1)
    purpose: str = "market_value_estimate"


class CoverageRequestCreate(BaseModel):
    state_fips: str
    county_fips: Optional[str] = None
    requested_by: str
    reason: Optional[str] = None


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "service": "us-property-intelligence"}


@app.post("/api/v1/auth/token")
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == form_data.username).first()
    if not user or not pwd_context.verify(form_data.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    token = create_access_token({"sub": user.username, "role": user.role})
    return {"access_token": token, "token_type": "bearer", "role": user.role}


@app.get("/api/v1/search")
def unified_search(
    q: str = Query("", min_length=0),
    county_fips: Optional[str] = Query(None),
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
):
    raw = q.strip()
    # Forgiving normalization: strip punctuation
    cleaned = "".join(ch if ch.isalnum() or ch.isspace() else " " for ch in raw).strip()
    ql = f"%{cleaned}%"

    places = []
    if cleaned:
        states = db.query(State).filter(or_(State.name.ilike(ql), State.usps.ilike(ql))).limit(3).all()
        for s in states:
            places.append({
                "kind": "state",
                "label": f"{s.name} ({s.usps})",
                "state_fips": s.state_fips,
                "usps": s.usps,
                "name": s.name,
                "coverage_tier": s.coverage_tier,
            })
        counties = (
            db.query(County, State.usps)
            .join(State, County.state_fips == State.state_fips)
            .filter(County.name.ilike(ql))
            .limit(6)
            .all()
        )
        for c, usps in counties:
            places.append({
                "kind": "county",
                "label": f"{c.name}, {usps}",
                "county_fips": c.county_fips,
                "state_fips": c.state_fips,
                "state_usps": usps,
                "name": c.name,
                "coverage_tier": c.coverage_tier,
            })

    if county_fips and county_fips != "all":
        ensure_county_seeded(db, county_fips)

    p_query = db.query(Parcel, Building).join(Building, Parcel.parcel_id == Building.parcel_id)
    if county_fips and county_fips != "all":
        p_query = p_query.filter(Parcel.county_fips == county_fips)
    if cleaned:
        p_query = p_query.filter(
            or_(
                Parcel.address.ilike(ql),
                Parcel.city.ilike(ql),
                Parcel.zip_code.ilike(ql),
                Parcel.parcel_id.ilike(ql),
            )
        )

    total_addresses = p_query.count()
    rows = p_query.limit(limit).all()
    addresses = [
        {
            "parcel_id": p.parcel_id,
            "address": p.address,
            "city": p.city,
            "zip_code": p.zip_code,
            "state_fips": p.state_fips,
            "county_fips": p.county_fips,
            "property_type": p.property_type,
            "bedrooms": b.bedrooms,
            "bathrooms": b.bathrooms,
            "living_area_sqft": b.living_area_sqft,
        }
        for p, b in rows
    ]

    return {
        "query": raw,
        "places": places[:4],
        "addresses": addresses,
        "total_addresses": total_addresses,
    }


@app.get("/api/v1/geographies/search")
def search_geographies(q: str = Query(..., min_length=1), db: Session = Depends(get_db)):
    ql = f"%{q.strip()}%"
    states = db.query(State).filter(or_(State.name.ilike(ql), State.usps.ilike(ql), State.state_fips == q.strip())).limit(10).all()
    counties = db.query(County).filter(or_(County.name.ilike(ql), County.county_fips == q.strip())).limit(20).all()
    return {
        "states": [{"state_fips": s.state_fips, "usps": s.usps, "name": s.name, "coverage_tier": s.coverage_tier, "lat": s.lat, "lon": s.lon} for s in states],
        "counties": [{"county_fips": c.county_fips, "state_fips": c.state_fips, "name": c.name, "coverage_tier": c.coverage_tier, "lat": c.lat, "lon": c.lon} for c in counties],
    }


@app.get("/api/v1/properties/search")
def search_properties(
    q: str = Query("", min_length=0),
    county_fips: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(15, ge=1, le=50),
    db: Session = Depends(get_db),
):
    query = db.query(Parcel)
    if county_fips and county_fips != "all":
        query = query.filter(Parcel.county_fips == county_fips)
    if q.strip():
        ql = f"%{q.strip()}%"
        query = query.filter(or_(Parcel.address.ilike(ql), Parcel.parcel_id.ilike(ql), Parcel.city.ilike(ql), Parcel.zip_code.ilike(ql)))

    total = query.count()
    parcels = query.offset((page - 1) * limit).limit(limit).all()
    return {
        "count": len(parcels),
        "total": total,
        "page": page,
        "limit": limit,
        "note": "Address/parcel search is available only in Tier 1 pilot counties.",
        "results": [
            {
                "parcel_id": p.parcel_id,
                "address": p.address,
                "city": p.city,
                "state_fips": p.state_fips,
                "county_fips": p.county_fips,
                "zip_code": p.zip_code,
                "property_type": p.property_type,
                "is_sample": p.is_sample,
            }
            for p in parcels
        ],
    }


@app.get("/api/v1/properties/{parcel_id}")
def get_property(parcel_id: str, db: Session = Depends(get_db)):
    parcel = db.query(Parcel).filter(Parcel.parcel_id == parcel_id).first()
    if not parcel:
        raise HTTPException(status_code=404, detail="Parcel not found (only Tier 1 pilot counties have parcel records)")
    bldg = db.query(Building).filter(Building.parcel_id == parcel_id).first()
    txs = db.query(Transaction).filter(Transaction.parcel_id == parcel_id).order_by(Transaction.sale_date.desc()).all()
    assess = db.query(Assessment).filter(Assessment.parcel_id == parcel_id).order_by(Assessment.tax_year.desc()).first()
    county = db.query(County).filter(County.county_fips == parcel.county_fips).first()

    return {
        "parcel": {
            "parcel_id": parcel.parcel_id,
            "address": parcel.address,
            "city": parcel.city,
            "zip_code": parcel.zip_code,
            "zip_note": "ZCTA approximation",
            "state_fips": parcel.state_fips,
            "county_fips": parcel.county_fips,
            "county_name": county.name if county else None,
            "lat": parcel.lat,
            "lon": parcel.lon,
            "parcel_area_sqft": parcel.parcel_area_sqft,
            "zoning": parcel.zoning,
            "property_type": parcel.property_type,
            "is_sample": parcel.is_sample,
            "source": parcel.source,
            "licence": parcel.licence,
        },
        "building": {
            "living_area_sqft": bldg.living_area_sqft,
            "year_built": bldg.year_built,
            "effective_age": bldg.effective_age,
            "bedrooms": bldg.bedrooms,
            "bathrooms": bldg.bathrooms,
            "condition": bldg.condition,
            "quality": bldg.quality,
            "garage_spaces": bldg.garage_spaces,
            "basement_sqft": bldg.basement_sqft,
            "has_pool": bldg.has_pool,
        } if bldg else None,
        "transactions": [
            {
                "sale_date": t.sale_date.isoformat(),
                "sale_price": t.sale_price,
                "deed_type": t.deed_type,
                "is_arms_length": t.is_arms_length,
                "sale_flags": t.sale_flags,
            }
            for t in txs
        ],
        "assessment": {
            "tax_year": assess.tax_year,
            "assessed_land_value": assess.assessed_land_value,
            "assessed_improvement_value": assess.assessed_improvement_value,
            "assessed_total_value": assess.assessed_total_value,
            "assessment_ratio": assess.assessment_ratio,
            "exemption_flags": assess.exemption_flags,
            "authority": assess.authority,
            "note": "Assessed value is for tax purposes only and is NOT a market sale price.",
        } if assess else None,
    }


@app.post("/api/v1/valuations")
def create_valuation(
    req: ValuationRequest,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    parcel = db.query(Parcel).filter(Parcel.parcel_id == req.parcel_id).first()
    if not parcel:
        # Check if req.parcel_id looks like a county/state FIPS outside Tier 1
        return {
            "status": "insufficient_data",
            "message": "Insufficient data: valuation not available for this location",
            "missing_data": ["parcel attributes", "arm's-length comparable sales", "regional cost schedule", "trained county ML model"],
            "disclaimer": DISCLAIMER,
        }

    county = db.query(County).filter(County.county_fips == parcel.county_fips).first()
    if not county or county.coverage_tier != 1:
        return {
            "status": "insufficient_data",
            "message": "Insufficient data: valuation not available for this location",
            "coverage_tier": county.coverage_tier if county else 4,
            "missing_data": ["Tier 1 parcel/sales/assessment coverage"],
            "disclaimer": DISCLAIMER,
        }

    bldg = db.query(Building).filter(Building.parcel_id == parcel.parcel_id).first()
    if not bldg:
        raise HTTPException(status_code=400, detail="Building record missing for parcel")

    comps_res = find_and_adjust_comps(db, parcel, bldg, req.valuation_date)
    cost_res = compute_cost_and_land(db, parcel, bldg, req.valuation_date)
    ml_res = predict_parcel_ml(parcel, bldg, req.valuation_date)
    recon = reconcile_valuation(comps_res, cost_res, ml_res, parcel.property_type)

    val_id = f"VAL-{uuid.uuid4().hex[:10].upper()}"
    job = ValuationJob(
        valuation_id=val_id,
        parcel_id=parcel.parcel_id,
        valuation_date=req.valuation_date,
        purpose=req.purpose,
        status=recon["status"],
        requested_by=user.username if user else "anonymous",
    )
    db.add(job)

    explanation = {
        "methods": recon["methods"],
        "rationale": recon["rationale"],
        "drivers": ml_res["drivers"] if ml_res else [],
        "hbu_flags": cost_res.get("hbu_flags", {}),
        "thin_market": comps_res.get("thin_market", False),
        "disclaimer": DISCLAIMER,
    }

    res = ValuationResult(
        valuation_id=val_id,
        parcel_id=parcel.parcel_id,
        valuation_date=req.valuation_date,
        predicted_market_value=recon["predicted_market_value"],
        lower_bound=recon["lower_bound"],
        upper_bound=recon["upper_bound"],
        land_estimate=cost_res.get("land_estimate"),
        improvement_estimate=cost_res.get("improvement_estimate"),
        land_evidence_status=cost_res.get("land_evidence_status", "Land value not reliably estimated"),
        method="Reconciled (Sales + Cost + ML)",
        model_version=ml_res["model_version"] if ml_res else "none",
        confidence_grade=recon["confidence_grade"],
        explanation_json=explanation,
    )
    db.add(res)

    for c in comps_res.get("comps", []):
        db.add(ComparableSale(
            valuation_id=val_id,
            subject_parcel_id=parcel.parcel_id,
            comp_parcel_id=c["comp_parcel_id"],
            sale_date=date.fromisoformat(c["sale_date"]),
            sale_price=c["sale_price"],
            adjusted_price=c["adjusted_price"],
            distance_miles=c["distance_miles"],
            similarity_score=c["similarity_score"],
            adjustments_json=c["adjustments"],
            selection_reason=c["selection_reason"],
        ))

    db.add(AuditEvent(
        event_type="valuation_created",
        actor=user.username if user else "anonymous",
        target_id=val_id,
        details_json={"parcel_id": parcel.parcel_id, "valuation_date": req.valuation_date.isoformat()},
    ))
    db.commit()

    return {
        "valuation_id": val_id,
        "status": recon["status"],
        "parcel_id": parcel.parcel_id,
        "valuation_date": req.valuation_date.isoformat(),
        "predicted_market_value": recon["predicted_market_value"],
        "lower_bound": recon["lower_bound"],
        "upper_bound": recon["upper_bound"],
        "confidence_grade": recon["confidence_grade"],
        "land_estimate": cost_res.get("land_estimate"),
        "improvement_estimate": cost_res.get("improvement_estimate"),
        "land_evidence_status": cost_res.get("land_evidence_status"),
        "methods": recon["methods"],
        "rationale": recon["rationale"],
        "drivers": ml_res["drivers"] if ml_res else [],
        "model_version": ml_res["model_version"] if ml_res else None,
        "comps": comps_res.get("comps", []),
        "disclaimer": DISCLAIMER,
    }


@app.post("/api/v1/predictions")
def create_prediction(
    req: PredictionRequest,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    county = db.query(County).filter(County.county_fips == req.county_fips).first()
    if county and county.coverage_tier != 1:
        ensure_county_seeded(db, req.county_fips)
        db.refresh(county)
    if not county or county.coverage_tier != 1:
        return {
            "status": "insufficient_data",
            "message": "Insufficient data: valuation not available for this location (outside Tier 1 coverage).",
            "coverage_tier": county.coverage_tier if county else 4,
            "missing_data": ["Tier 1 parcel/sales/assessment coverage", "trained county ML model"],
            "disclaimer": DISCLAIMER,
        }

    # Range checks (do not extrapolate silently)
    warnings = []
    if req.living_area_sqft < 300 or req.living_area_sqft > 15000:
        return {
            "status": "insufficient_data",
            "message": f"Input living_area_sqft ({req.living_area_sqft}) is outside the model's supported range (300 - 15,000 sqft).",
            "missing_data": ["in-range training samples"],
            "disclaimer": DISCLAIMER,
        }
    if req.lot_size_sqft < 400 or req.lot_size_sqft > 200000:
        return {
            "status": "insufficient_data",
            "message": f"Input lot_size_sqft ({req.lot_size_sqft}) is outside the model's supported range (400 - 200,000 sqft).",
            "missing_data": ["in-range training samples"],
            "disclaimer": DISCLAIMER,
        }
    if req.valuation_date < date(2021, 1, 1) or req.valuation_date > date(2026, 12, 31):
        return {
            "status": "insufficient_data",
            "message": f"Valuation date {req.valuation_date} is outside supported range (2021-01-01 to 2026-12-31).",
            "missing_data": ["historical/current market index"],
            "disclaimer": DISCLAIMER,
        }
    if req.living_area_sqft > 6000 or req.bedrooms > 7:
        warnings.append("Unusual property size: fewer comparable sales may be available.")

    # Default coordinates to county centroid if not provided
    lat = req.lat if req.lat is not None else (county.lat or 47.6062)
    lon = req.lon if req.lon is not None else (county.lon or -122.3321)
    eff_age = max(1, req.valuation_date.year - req.year_built)
    if req.renovated_year and req.renovated_year > req.year_built:
        eff_age = max(1, eff_age - 10)

    # Construct transient Parcel & Building objects for the engines
    hyp_id = f"HYP-{uuid.uuid4().hex[:8].upper()}"
    t_parcel = Parcel(
        parcel_id=hyp_id,
        source_parcel_id=hyp_id,
        state_fips=county.state_fips,
        county_fips=county.county_fips,
        address=f"Hypothetical Property ({req.city or county.name})",
        city=req.city or county.name,
        zip_code=req.zip_code or "00000",
        lat=lat,
        lon=lon,
        parcel_area_sqft=req.lot_size_sqft,
        land_use="Residential",
        zoning="R-1" if req.property_type == "SFR" else "R-2",
        property_type=req.property_type,
        is_sample=True,
    )
    t_bldg = Building(
        parcel_id=hyp_id,
        living_area_sqft=req.living_area_sqft,
        year_built=req.year_built,
        effective_age=eff_age,
        bedrooms=req.bedrooms,
        bathrooms=req.bathrooms,
        stories=req.stories,
        condition=req.condition,
        quality=req.quality,
        garage_spaces=req.garage_spaces,
        basement_sqft=600.0 if req.has_basement else 0.0,
        has_pool=req.has_pool,
        renovated_year=req.renovated_year,
    )

    comps_res = find_and_adjust_comps(db, t_parcel, t_bldg, req.valuation_date)
    cost_res = compute_cost_and_land(db, t_parcel, t_bldg, req.valuation_date)
    ml_res = predict_parcel_ml(t_parcel, t_bldg, req.valuation_date)
    recon = reconcile_valuation(comps_res, cost_res, ml_res, req.property_type)

    val_id = f"PRED-{uuid.uuid4().hex[:10].upper()}"
    db.add(ValuationJob(
        valuation_id=val_id,
        parcel_id=hyp_id,
        valuation_date=req.valuation_date,
        purpose=req.purpose,
        status=recon["status"],
        requested_by=user.username if user else "anonymous",
    ))
    db.add(ValuationResult(
        valuation_id=val_id,
        parcel_id=hyp_id,
        valuation_date=req.valuation_date,
        predicted_market_value=recon["predicted_market_value"],
        lower_bound=recon["lower_bound"],
        upper_bound=recon["upper_bound"],
        land_estimate=cost_res.get("land_estimate"),
        improvement_estimate=cost_res.get("improvement_estimate"),
        land_evidence_status=cost_res.get("land_evidence_status", "Land value not reliably estimated"),
        method="Reconciled (Sales + Cost + ML)",
        model_version=ml_res["model_version"] if ml_res else "none",
        confidence_grade=recon["confidence_grade"],
        explanation_json={"methods": recon["methods"], "rationale": recon["rationale"], "disclaimer": DISCLAIMER},
    ))
    db.add(AuditEvent(
        event_type="prediction_created",
        actor=user.username if user else "anonymous",
        target_id=val_id,
        details_json={"county_fips": req.county_fips, "property_type": req.property_type, "valuation_date": req.valuation_date.isoformat()},
    ))
    db.commit()

    # Approximate dollar impacts for top drivers
    pred_val = recon["predicted_market_value"] or 0.0
    drivers_with_impact = []
    if ml_res and ml_res.get("drivers"):
        for idx, d in enumerate(ml_res["drivers"]):
            direction = "negative" if "age" in d["feature"] else "positive"
            approx_dollars = round(pred_val * d["importance"] * 0.25, -2)
            drivers_with_impact.append({
                "feature": d["feature"],
                "importance": d["importance"],
                "direction": direction,
                "approx_dollar_impact": approx_dollars if direction == "positive" else -approx_dollars,
            })

    return {
        "valuation_id": val_id,
        "status": recon["status"],
        "county_fips": req.county_fips,
        "county_name": county.name,
        "valuation_date": req.valuation_date.isoformat(),
        "predicted_market_value": recon["predicted_market_value"],
        "lower_bound": recon["lower_bound"],
        "upper_bound": recon["upper_bound"],
        "confidence_grade": recon["confidence_grade"],
        "confidence_explanation": f"Grade {recon['confidence_grade']} based on {len(comps_res.get('comps', []))} comps and time-split LightGBM model.",
        "model_name": "LightGBM + Conformal 90%",
        "model_version": ml_res["model_version"] if ml_res else None,
        "local_median_benchmark": county.acs_median_home_value,
        "baseline_comp_estimate": comps_res.get("indicated_value"),
        "land_estimate": cost_res.get("land_estimate"),
        "improvement_estimate": cost_res.get("improvement_estimate"),
        "land_evidence_status": cost_res.get("land_evidence_status"),
        "methods": recon["methods"],
        "rationale": recon["rationale"],
        "drivers": drivers_with_impact,
        "comps": comps_res.get("comps", []),
        "warnings": warnings,
        "is_sample": True,
        "tax_note": "Assessed value is for local tax purposes only and is NOT market value.",
        "disclaimer": DISCLAIMER,
    }


@app.get("/api/v1/valuations/{valuation_id}")
def get_valuation(valuation_id: str, db: Session = Depends(get_db)):
    res = db.query(ValuationResult).filter(ValuationResult.valuation_id == valuation_id).first()
    if not res:
        raise HTTPException(status_code=404, detail="Valuation not found")
    comps = db.query(ComparableSale).filter(ComparableSale.valuation_id == valuation_id).all()
    return {
        "valuation_id": res.valuation_id,
        "parcel_id": res.parcel_id,
        "valuation_date": res.valuation_date.isoformat(),
        "predicted_market_value": res.predicted_market_value,
        "lower_bound": res.lower_bound,
        "upper_bound": res.upper_bound,
        "land_estimate": res.land_estimate,
        "improvement_estimate": res.improvement_estimate,
        "land_evidence_status": res.land_evidence_status,
        "confidence_grade": res.confidence_grade,
        "model_version": res.model_version,
        "explanation": res.explanation_json,
        "comps": [
            {
                "comp_parcel_id": c.comp_parcel_id,
                "sale_date": c.sale_date.isoformat(),
                "sale_price": c.sale_price,
                "adjusted_price": c.adjusted_price,
                "distance_miles": c.distance_miles,
                "similarity_score": c.similarity_score,
                "selection_reason": c.selection_reason,
                "adjustments": c.adjustments_json,
            }
            for c in comps
        ],
        "disclaimer": DISCLAIMER,
    }


@app.get("/api/v1/comparables/{parcel_id}")
def get_comparables(parcel_id: str, valuation_date: date = date(2025, 11, 1), db: Session = Depends(get_db)):
    parcel = db.query(Parcel).filter(Parcel.parcel_id == parcel_id).first()
    if not parcel:
        raise HTTPException(status_code=404, detail="Parcel not found")
    bldg = db.query(Building).filter(Building.parcel_id == parcel_id).first()
    return find_and_adjust_comps(db, parcel, bldg, valuation_date)


@app.get("/api/v1/jurisdictions/{state}/{county}")
def get_jurisdiction_rule(state: str, county: str, db: Session = Depends(get_db)):
    state_rule = db.query(JurisdictionRule).filter(JurisdictionRule.state_fips == state, JurisdictionRule.county_fips == None).first()
    county_rule = db.query(JurisdictionRule).filter(JurisdictionRule.state_fips == state, JurisdictionRule.county_fips == county).first()
    rule = county_rule or state_rule
    if not rule:
        raise HTTPException(status_code=404, detail="Jurisdiction not found")
    st_status = state_rule.verification_status if state_rule else "not verified"
    cnty_status = county_rule.verification_status if county_rule else "not verified"
    status_label = f"State rule: {st_status} (county rules: {cnty_status})"
    return {
        "state_fips": rule.state_fips,
        "county_fips": county if county != "00000" else None,
        "assessment_authority": rule.assessment_authority,
        "assessment_date_desc": rule.assessment_date_desc,
        "tax_year": rule.tax_year,
        "assessment_ratio": rule.assessment_ratio,
        "property_class": rule.property_class,
        "exemptions": rule.exemptions_json,
        "appeal_url": rule.appeal_url,
        "source_url": rule.source_url,
        "verification_status": rule.verification_status,
        "state_verification_status": st_status,
        "county_verification_status": cnty_status,
        "status_label": status_label,
        "tax_calc_enabled": rule.verification_status == "verified",
    }


@app.get("/api/v1/market-trends")
def get_market_trends(geography: str = Query(...), db: Session = Depends(get_db)):
    rows = db.query(MarketIndex).filter(MarketIndex.geo_id == geography).order_by(MarketIndex.year, MarketIndex.quarter).all()
    if not rows:
        return {"geography": geography, "status": "Data unavailable", "series": []}
    return {
        "geography": geography,
        "geo_name": rows[0].geo_name,
        "geo_type": rows[0].geo_type,
        "status": "ok",
        "series": [
            {
                "period": f"{r.year} Q{r.quarter}",
                "index_nsa": r.index_nsa,
                "yoy_change_pct": r.yoy_change_pct,
                "five_yr_change_pct": r.five_yr_change_pct,
            }
            for r in rows
        ],
    }


@app.get("/api/v1/coverage")
def get_national_coverage(db: Session = Depends(get_db)):
    states = db.query(State).order_by(State.name).all()
    counties = db.query(County).all()
    by_state = {}
    for c in counties:
        st_d = by_state.setdefault(c.state_fips, {1: 0, 2: 0, 3: 0, 4: 0, "total": 0})
        st_d[c.coverage_tier] = st_d.get(c.coverage_tier, 0) + 1
        st_d["total"] += 1

    # Latest YoY HPI per state
    hpi_rows = db.query(MarketIndex).filter(MarketIndex.geo_type == "state", MarketIndex.year == 2025, MarketIndex.quarter == 4).all()
    hpi_map = {h.geo_id: h.yoy_change_pct for h in hpi_rows}

    return {
        "total_states": len(states),
        "total_counties": len(counties),
        "states": [
            {
                "state_fips": s.state_fips,
                "usps": s.usps,
                "name": s.name,
                "coverage_tier": s.coverage_tier,
                "lat": s.lat,
                "lon": s.lon,
                "latest_yoy_hpi": hpi_map.get(s.state_fips),
                "county_counts": by_state.get(s.state_fips, {1: 0, 2: 0, 3: 0, 4: 0, "total": 0}),
            }
            for s in states
        ],
    }


@app.get("/api/v1/coverage/{state_fips}")
def get_state_coverage(state_fips: str, db: Session = Depends(get_db)):
    state = db.query(State).filter(State.state_fips == state_fips).first()
    if not state:
        raise HTTPException(status_code=404, detail="State not found")
    counties = db.query(County).filter(County.state_fips == state_fips).order_by(County.name).all()
    return {
        "state": {"state_fips": state.state_fips, "usps": state.usps, "name": state.name, "coverage_tier": state.coverage_tier},
        "counties": [
            {
                "county_fips": c.county_fips,
                "name": c.name,
                "coverage_tier": c.coverage_tier,
                "acs_median_home_value": c.acs_median_home_value,
                "acs_median_income": c.acs_median_income,
                "acs_households": c.acs_households,
            }
            for c in counties
        ],
    }


@app.post("/api/v1/coverage/requests")
def request_coverage(req: CoverageRequestCreate, db: Session = Depends(get_db)):
    cr = CoverageRequest(
        state_fips=req.state_fips,
        county_fips=req.county_fips,
        requested_by=req.requested_by,
        reason=req.reason,
    )
    db.add(cr)
    db.commit()
    return {"status": "submitted", "id": cr.id}


@app.get("/api/v1/admin/sources")
def admin_sources(db: Session = Depends(get_db), user: User = Depends(require_role("admin", "analyst"))):
    return {"sources": db.query(SourceRegistry).all()}


@app.get("/api/v1/admin/runs")
def admin_runs(db: Session = Depends(get_db), user: User = Depends(require_role("admin", "analyst"))):
    return {"runs": db.query(SourceIngestionRun).order_by(SourceIngestionRun.started_at.desc()).limit(50).all()}


@app.get("/api/v1/admin/audit")
def admin_audit(db: Session = Depends(get_db), user: User = Depends(require_role("admin"))):
    return {"events": db.query(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(100).all()}


# --- Static Frontend Serving & SPA Fallback ---
WEB_OUT_DIR = os.path.join(ROOT, "apps", "web", "out")
NEXT_STATIC_DIR = os.path.join(WEB_OUT_DIR, "_next")
if os.path.isdir(NEXT_STATIC_DIR):
    app.mount("/_next", StaticFiles(directory=NEXT_STATIC_DIR), name="next-static")


@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa(full_path: str):
    if full_path.startswith("api/") or full_path == "api":
        return JSONResponse(status_code=404, content={"detail": "API endpoint not found"})
    if not os.path.isdir(WEB_OUT_DIR):
        return JSONResponse(status_code=404, content={"detail": "Frontend build not found. Run 'python run.py' to build."})

    candidate = os.path.join(WEB_OUT_DIR, full_path)
    if full_path and os.path.isfile(candidate):
        return FileResponse(candidate)

    index_file = os.path.join(WEB_OUT_DIR, "index.html")
    if os.path.isfile(index_file):
        return FileResponse(index_file)
    return JSONResponse(status_code=404, content={"detail": "index.html not found"})
