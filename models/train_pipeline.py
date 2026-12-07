import os
import pickle
from datetime import date, datetime
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, root_mean_squared_error, median_absolute_error
import lightgbm as lgb
from sqlalchemy.orm import Session
from database.models import Transaction, Parcel, Building, ModelRegistry, ModelMetric

ARTIFACTS_DIR = os.path.join(os.path.dirname(__file__), "artifacts")
os.makedirs(ARTIFACTS_DIR, exist_ok=True)

COND_MAP = {"Poor": 1, "Fair": 2, "Average": 3, "Good": 4, "Excellent": 5}
QUAL_MAP = {"Fair": 1, "Average": 2, "Good": 3, "Luxury": 4}
PTYPE_MAP = {"SFR": 1, "Townhome": 2, "Condo": 3, "Multi-Family": 4}

FEATURE_COLS = [
    "living_area_sqft",
    "parcel_area_sqft",
    "effective_age",
    "effective_age_sq",
    "bedrooms",
    "bathrooms",
    "condition_num",
    "quality_num",
    "garage_spaces",
    "basement_sqft",
    "has_pool",
    "ptype_num",
    "lat",
    "lon",
    "sale_year",
    "sale_month",
    "area_x_qual",
]


def _build_features(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    out["living_area_sqft"] = df["living_area_sqft"].astype(float)
    out["parcel_area_sqft"] = df["parcel_area_sqft"].astype(float)
    out["effective_age"] = df["effective_age"].astype(float)
    out["effective_age_sq"] = out["effective_age"] ** 2
    out["bedrooms"] = df["bedrooms"].astype(float)
    out["bathrooms"] = df["bathrooms"].astype(float)
    out["condition_num"] = df["condition"].map(COND_MAP).fillna(3).astype(float)
    out["quality_num"] = df["quality"].map(QUAL_MAP).fillna(2).astype(float)
    out["garage_spaces"] = df["garage_spaces"].astype(float)
    out["basement_sqft"] = df["basement_sqft"].astype(float)
    out["has_pool"] = df["has_pool"].astype(float)
    out["ptype_num"] = df["property_type"].map(PTYPE_MAP).fillna(1).astype(float)
    out["lat"] = df["lat"].astype(float)
    out["lon"] = df["lon"].astype(float)
    s_dates = pd.to_datetime(df["sale_date"])
    out["sale_year"] = s_dates.dt.year.astype(float)
    out["sale_month"] = s_dates.dt.month.astype(float)
    out["area_x_qual"] = out["living_area_sqft"] * out["quality_num"]
    return out[FEATURE_COLS]


def _compute_metrics(y_true: np.ndarray, y_pred: np.ndarray, q_half: float = None):
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(root_mean_squared_error(y_true, y_pred))
    med_ae = float(median_absolute_error(y_true, y_pred))
    mape = float(np.mean(np.abs((y_true - y_pred) / np.maximum(y_true, 1.0))) * 100.0)
    cov = None
    if q_half is not None:
        in_iv = (y_true >= (y_pred - q_half)) & (y_true <= (y_pred + q_half))
        cov = float(np.mean(in_iv) * 100.0)
    return mae, rmse, med_ae, mape, cov


def train_county_models(db: Session, county_fips: str) -> dict:
    rows = (
        db.query(
            Transaction.sale_date,
            Transaction.sale_price,
            Parcel.parcel_id,
            Parcel.parcel_area_sqft,
            Parcel.property_type,
            Parcel.lat,
            Parcel.lon,
            Building.living_area_sqft,
            Building.effective_age,
            Building.bedrooms,
            Building.bathrooms,
            Building.condition,
            Building.quality,
            Building.garage_spaces,
            Building.basement_sqft,
            Building.has_pool,
        )
        .join(Parcel, Transaction.parcel_id == Parcel.parcel_id)
        .join(Building, Parcel.parcel_id == Building.parcel_id)
        .filter(Parcel.county_fips == county_fips, Transaction.is_arms_length == True)
        .all()
    )
    if len(rows) < 200:
        return {"county_fips": county_fips, "status": "skipped", "reason": "Insufficient sales"}

    df = pd.DataFrame(rows)
    df["sale_date_dt"] = pd.to_datetime(df["sale_date"])

    train_df = df[df["sale_date_dt"] <= "2023-12-31"]
    val_df = df[(df["sale_date_dt"] > "2023-12-31") & (df["sale_date_dt"] <= "2024-06-30")]
    test_df = df[df["sale_date_dt"] > "2024-06-30"]

    X_train, y_train = _build_features(train_df), train_df["sale_price"].values
    X_val, y_val = _build_features(val_df), val_df["sale_price"].values
    X_test, y_test = _build_features(test_df), test_df["sale_price"].values

    # 1. Local Median Baseline
    median_price = float(np.median(y_train))
    base_pred_test = np.full_like(y_test, median_price)
    base_mae, _, _, _, _ = _compute_metrics(y_test, base_pred_test)

    # 2. Hedonic Ridge
    ridge = Ridge(alpha=10.0)
    ridge.fit(X_train, y_train)
    ridge_mae, _, _, _, _ = _compute_metrics(y_test, ridge.predict(X_test))

    # 3. Random Forest
    rf = RandomForestRegressor(n_estimators=60, max_depth=12, random_state=42, n_jobs=-1)
    rf.fit(X_train, y_train)
    rf_mae, _, _, _, _ = _compute_metrics(y_test, rf.predict(X_test))

    # 4. LightGBM
    lgbm = lgb.LGBMRegressor(n_estimators=200, learning_rate=0.06, num_leaves=31, random_state=42, verbose=-1)
    lgbm.fit(X_train, y_train)
    val_preds = lgbm.predict(X_val)
    # Conformal 90% interval half-width from validation residuals
    q_half = float(np.quantile(np.abs(y_val - val_preds), 0.90))

    test_preds = lgbm.predict(X_test)
    lgb_mae, lgb_rmse, lgb_med_ae, lgb_mape, lgb_cov = _compute_metrics(y_test, test_preds, q_half)

    promoted = lgb_mae < base_mae
    model_version = f"lgbm_{county_fips}_v1"

    # Feature importance
    importances = dict(zip(FEATURE_COLS, [float(x) for x in lgbm.feature_importances_]))
    total_imp = sum(importances.values()) or 1.0
    importances = {k: round(v / total_imp, 4) for k, v in sorted(importances.items(), key=lambda x: x[1], reverse=True)}

    artifact_path = os.path.join(ARTIFACTS_DIR, f"{county_fips}_model.pkl")
    with open(artifact_path, "wb") as f:
        pickle.dump({"model": lgbm, "q_half": q_half, "feature_cols": FEATURE_COLS, "importances": importances, "model_version": model_version}, f)

    # Register in DB
    existing = db.query(ModelRegistry).filter_by(model_version=model_version).first()
    if existing:
        db.query(ModelMetric).filter_by(model_version=model_version).delete()
        db.delete(existing)
        db.commit()

    reg = ModelRegistry(
        model_version=model_version,
        county_fips=county_fips,
        algorithm="LightGBM + Conformal 90%",
        train_start_date=date(2021, 1, 1),
        train_end_date=date(2023, 12, 31),
        test_start_date=date(2024, 7, 1),
        test_end_date=date(2025, 12, 31),
        is_promoted=promoted,
        artifact_path=artifact_path,
        feature_importance_json=importances,
    )
    db.add(reg)
    db.flush()

    # Overall metric
    db.add(ModelMetric(
        model_version=model_version,
        segment_type="overall",
        segment_value="all",
        mae=round(lgb_mae, 2),
        rmse=round(lgb_rmse, 2),
        median_ae=round(lgb_med_ae, 2),
        mape_pct=round(lgb_mape, 2),
        interval_coverage_pct=round(lgb_cov or 0.0, 2),
        sample_count=len(y_test),
    ))

    # Segment metrics by property_type
    for ptype in test_df["property_type"].unique():
        mask = (test_df["property_type"] == ptype).values
        if mask.sum() >= 10:
            m_mae, m_rmse, m_med, m_mape, m_cov = _compute_metrics(y_test[mask], test_preds[mask], q_half)
            db.add(ModelMetric(
                model_version=model_version,
                segment_type="property_type",
                segment_value=ptype,
                mae=round(m_mae, 2),
                rmse=round(m_rmse, 2),
                median_ae=round(m_med, 2),
                mape_pct=round(m_mape, 2),
                interval_coverage_pct=round(m_cov or 0.0, 2),
                sample_count=int(mask.sum()),
            ))

    db.commit()
    return {
        "county_fips": county_fips,
        "model_version": model_version,
        "baseline_mae": round(base_mae, 2),
        "ridge_mae": round(ridge_mae, 2),
        "rf_mae": round(rf_mae, 2),
        "lgbm_mae": round(lgb_mae, 2),
        "interval_coverage_pct": round(lgb_cov or 0.0, 2),
        "promoted": promoted,
    }


def train_state_models(db: Session, state_fips: str, force: bool = False) -> dict:
    model_version = f"lgbm_{state_fips}_v1"
    artifact_path = os.path.join(ARTIFACTS_DIR, f"state_{state_fips}_model.pkl")
    if not force and os.path.exists(artifact_path) and db.query(ModelRegistry).filter_by(model_version=model_version).first():
        return {"state_fips": state_fips, "model_version": model_version, "status": "skipped_existing"}

    rows = (
        db.query(
            Transaction.sale_date,
            Transaction.sale_price,
            Parcel.parcel_id,
            Parcel.parcel_area_sqft,
            Parcel.property_type,
            Parcel.lat,
            Parcel.lon,
            Building.living_area_sqft,
            Building.effective_age,
            Building.bedrooms,
            Building.bathrooms,
            Building.condition,
            Building.quality,
            Building.garage_spaces,
            Building.basement_sqft,
            Building.has_pool,
        )
        .join(Parcel, Transaction.parcel_id == Parcel.parcel_id)
        .join(Building, Parcel.parcel_id == Building.parcel_id)
        .filter(Parcel.state_fips == state_fips, Transaction.is_arms_length == True)
        .all()
    )
    if len(rows) < 100:
        return {"state_fips": state_fips, "status": "skipped", "reason": "Insufficient sales"}

    df = pd.DataFrame(rows)
    df["sale_date_dt"] = pd.to_datetime(df["sale_date"])
    train_df = df[df["sale_date_dt"] <= "2023-12-31"]
    val_df = df[(df["sale_date_dt"] > "2023-12-31") & (df["sale_date_dt"] <= "2024-06-30")]
    test_df = df[df["sale_date_dt"] > "2024-06-30"]

    X_train, y_train = _build_features(train_df), train_df["sale_price"].values
    X_val, y_val = _build_features(val_df), val_df["sale_price"].values
    X_test, y_test = _build_features(test_df), test_df["sale_price"].values

    median_price = float(np.median(y_train))
    base_mae, _, _, _, _ = _compute_metrics(y_test, np.full_like(y_test, median_price))

    lgbm = lgb.LGBMRegressor(n_estimators=150, learning_rate=0.07, num_leaves=31, random_state=42, verbose=-1)
    lgbm.fit(X_train, y_train)
    val_preds = lgbm.predict(X_val)
    q_half = float(np.quantile(np.abs(y_val - val_preds), 0.90))

    test_preds = lgbm.predict(X_test)
    lgb_mae, lgb_rmse, lgb_med_ae, lgb_mape, lgb_cov = _compute_metrics(y_test, test_preds, q_half)
    promoted = lgb_mae < base_mae

    importances = dict(zip(FEATURE_COLS, [float(x) for x in lgbm.feature_importances_]))
    total_imp = sum(importances.values()) or 1.0
    importances = {k: round(v / total_imp, 4) for k, v in sorted(importances.items(), key=lambda x: x[1], reverse=True)}

    with open(artifact_path, "wb") as f:
        pickle.dump({"model": lgbm, "q_half": q_half, "feature_cols": FEATURE_COLS, "importances": importances, "model_version": model_version}, f)

    existing = db.query(ModelRegistry).filter_by(model_version=model_version).first()
    if existing:
        db.query(ModelMetric).filter_by(model_version=model_version).delete()
        db.delete(existing)
        db.commit()

    reg = ModelRegistry(
        model_version=model_version,
        county_fips=state_fips,
        algorithm="LightGBM + Conformal 90% (State)",
        train_start_date=date(2021, 1, 1),
        train_end_date=date(2023, 12, 31),
        test_start_date=date(2024, 7, 1),
        test_end_date=date(2025, 12, 31),
        is_promoted=promoted,
        artifact_path=artifact_path,
        feature_importance_json=importances,
    )
    db.add(reg)
    db.flush()

    db.add(ModelMetric(
        model_version=model_version,
        segment_type="overall",
        segment_value="all",
        mae=round(lgb_mae, 2),
        rmse=round(lgb_rmse, 2),
        median_ae=round(lgb_med_ae, 2),
        mape_pct=round(lgb_mape, 2),
        interval_coverage_pct=round(lgb_cov or 0.0, 2),
        sample_count=len(y_test),
    ))
    db.commit()

    return {
        "state_fips": state_fips,
        "model_version": model_version,
        "baseline_mae": round(base_mae, 2),
        "lgbm_mae": round(lgb_mae, 2),
        "promoted": promoted,
    }
