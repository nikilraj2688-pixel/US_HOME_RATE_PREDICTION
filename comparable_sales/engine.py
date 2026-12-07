import math
from datetime import date, timedelta
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from database.models import Parcel, Building, Transaction


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 3958.8
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


COND_SCORE = {"Poor": 1, "Fair": 2, "Average": 3, "Good": 4, "Excellent": 5}


def find_and_adjust_comps(
    db: Session,
    subject_parcel: Parcel,
    subject_bldg: Building,
    valuation_date: date,
    max_comps: int = 5,
    lookback_days: int = 540,
) -> Dict[str, Any]:
    min_date = valuation_date - timedelta(days=lookback_days)

    # Query arm's-length sales in same county strictly <= valuation_date (no future leakage)
    candidates = (
        db.query(Transaction, Parcel, Building)
        .join(Parcel, Transaction.parcel_id == Parcel.parcel_id)
        .join(Building, Parcel.parcel_id == Building.parcel_id)
        .filter(
            Parcel.county_fips == subject_parcel.county_fips,
            Parcel.parcel_id != subject_parcel.parcel_id,
            Parcel.property_type == subject_parcel.property_type,
            Transaction.sale_date <= valuation_date,
            Transaction.sale_date >= min_date,
            Transaction.is_arms_length == True,
        )
        .limit(400)
        .all()
    )

    scored = []
    for tx, c_parcel, c_bldg in candidates:
        dist = haversine_miles(subject_parcel.lat, subject_parcel.lon, c_parcel.lat, c_parcel.lon)
        if dist > 15.0:
            continue
        days_ago = (valuation_date - tx.sale_date).days
        sqft_diff_pct = abs(c_bldg.living_area_sqft - subject_bldg.living_area_sqft) / max(subject_bldg.living_area_sqft, 1.0)
        age_diff = abs(c_bldg.effective_age - subject_bldg.effective_age)

        # Similarity score (0 to 100)
        sim = max(0.0, 100.0 - dist * 4.5 - (days_ago / 30.0) * 1.5 - sqft_diff_pct * 40.0 - age_diff * 0.4)
        scored.append((sim, dist, days_ago, tx, c_parcel, c_bldg))

    scored.sort(key=lambda x: x[0], reverse=True)
    top = scored[:max_comps]

    if not top:
        return {
            "indicated_value": None,
            "confidence": 0.0,
            "thin_market": True,
            "comps": [],
            "reason": "No arm's-length comparable sales found within 15 miles and 18 months prior to valuation date.",
        }

    # Regional $/sqft proxy from comps
    avg_ppsf = sum(tx.sale_price / max(cb.living_area_sqft, 1.0) for _, _, _, tx, _, cb in top) / len(top)
    adj_ppsf = avg_ppsf * 0.55  # Marginal living area adjustment

    comps_out: List[Dict[str, Any]] = []
    adj_prices = []
    for sim, dist, days_ago, tx, cp, cb in top:
        sqft_adj = (subject_bldg.living_area_sqft - cb.living_area_sqft) * adj_ppsf
        lot_adj = (subject_parcel.parcel_area_sqft - cp.parcel_area_sqft) * 4.0
        age_adj = (cb.effective_age - subject_bldg.effective_age) * 1200.0
        cond_adj = (COND_SCORE.get(subject_bldg.condition, 3) - COND_SCORE.get(cb.condition, 3)) * 12000.0
        garage_adj = (subject_bldg.garage_spaces - cb.garage_spaces) * 10000.0
        pool_adj = (1 if subject_bldg.has_pool else 0 - (1 if cb.has_pool else 0)) * 15000.0
        time_adj = tx.sale_price * (0.055 * (days_ago / 365.25))  # 5.5% annual time trend

        total_adj = sqft_adj + lot_adj + age_adj + cond_adj + garage_adj + pool_adj + time_adj
        adjusted_price = round(tx.sale_price + total_adj, -2)
        adj_prices.append(adjusted_price)

        reasons = []
        if dist < 2.0:
            reasons.append(f"nearby ({dist:.1f} mi)")
        if days_ago < 180:
            reasons.append(f"recent ({days_ago}d ago)")
        if abs(subject_bldg.living_area_sqft - cb.living_area_sqft) < 300:
            reasons.append("similar living area")
        if not reasons:
            reasons.append(f"same type ({cp.property_type}) in county")

        comps_out.append({
            "comp_parcel_id": cp.parcel_id,
            "address": cp.address,
            "city": cp.city,
            "lat": cp.lat,
            "lon": cp.lon,
            "sale_date": tx.sale_date.isoformat(),
            "sale_price": tx.sale_price,
            "adjusted_price": adjusted_price,
            "distance_miles": round(dist, 2),
            "similarity_score": round(sim, 1),
            "living_area_sqft": cb.living_area_sqft,
            "selection_reason": ", ".join(reasons).capitalize(),
            "adjustments": {
                "living_area": round(sqft_adj, 0),
                "lot_size": round(lot_adj, 0),
                "effective_age": round(age_adj, 0),
                "condition": round(cond_adj, 0),
                "garage": round(garage_adj, 0),
                "pool": round(pool_adj, 0),
                "time_trend": round(time_adj, 0),
                "total_adjustment": round(total_adj, 0),
            },
        })

    indicated = round(sum(adj_prices) / len(adj_prices), -2)
    avg_sim = sum(c["similarity_score"] for c in comps_out) / len(comps_out)
    thin_market = len(comps_out) < 3

    return {
        "indicated_value": indicated,
        "confidence": round(min(0.95, avg_sim / 100.0) * (0.75 if thin_market else 1.0), 2),
        "thin_market": thin_market,
        "comps": comps_out,
        "reason": "OK" if not thin_market else "Thin market: fewer than 3 comparable sales found.",
    }
