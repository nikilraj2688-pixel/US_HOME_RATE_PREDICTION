import os
import pickle
from datetime import date
from typing import Optional, Dict, Any
import pandas as pd
from database.models import Parcel, Building
from models.train_pipeline import _build_features, ARTIFACTS_DIR


def predict_parcel_ml(parcel: Parcel, building: Building, valuation_date: date) -> Optional[Dict[str, Any]]:
    state_artifact = os.path.join(ARTIFACTS_DIR, f"state_{parcel.state_fips}_model.pkl")
    county_artifact = os.path.join(ARTIFACTS_DIR, f"{parcel.county_fips}_model.pkl")
    artifact_path = state_artifact if os.path.exists(state_artifact) else county_artifact
    if not os.path.exists(artifact_path):
        return None

    with open(artifact_path, "rb") as f:
        bundle = pickle.load(f)

    row = pd.DataFrame([{
        "living_area_sqft": building.living_area_sqft,
        "parcel_area_sqft": parcel.parcel_area_sqft,
        "effective_age": building.effective_age,
        "bedrooms": building.bedrooms,
        "bathrooms": building.bathrooms,
        "condition": building.condition,
        "quality": building.quality,
        "garage_spaces": building.garage_spaces,
        "basement_sqft": building.basement_sqft,
        "has_pool": building.has_pool,
        "property_type": parcel.property_type,
        "lat": parcel.lat,
        "lon": parcel.lon,
        "sale_date": valuation_date.isoformat(),
    }])

    X = _build_features(row)
    pred = float(bundle["model"].predict(X)[0])
    q_half = float(bundle["q_half"])
    point = round(pred, -2)
    lower = round(max(10000.0, pred - q_half), -2)
    upper = round(pred + q_half, -2)

    top_drivers = [
        {"feature": k, "importance": v}
        for k, v in list(bundle["importances"].items())[:5]
    ]

    return {
        "point_estimate": point,
        "lower_bound": lower,
        "upper_bound": upper,
        "model_version": bundle["model_version"],
        "drivers": top_drivers,
    }
