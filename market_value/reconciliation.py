from typing import Dict, Any, Optional


def reconcile_valuation(
    comps_res: Dict[str, Any],
    cost_res: Dict[str, Any],
    ml_res: Optional[Dict[str, Any]],
    property_type: str,
) -> Dict[str, Any]:
    methods = []
    weights = []

    comp_val = comps_res.get("indicated_value")
    if comp_val is not None:
        w = 0.50 if not comps_res.get("thin_market") else 0.30
        methods.append({"method": "Sales Comparison", "estimate": comp_val, "weight": w, "evidence": f"{len(comps_res.get('comps', []))} comps"})
        weights.append(w)

    cost_val = cost_res.get("cost_indicated_value")
    if cost_val is not None:
        w = 0.20
        methods.append({"method": "Cost Approach", "estimate": cost_val, "weight": w, "evidence": cost_res.get("cost_schedule_version", "Regional Schedule")})
        weights.append(w)

    ml_val = ml_res.get("point_estimate") if ml_res else None
    if ml_val is not None:
        w = 0.30
        methods.append({"method": f"ML ({ml_res.get('model_version', 'v1')})", "estimate": ml_val, "weight": w, "evidence": "Time-split trained model"})
        weights.append(w)

    if not methods:
        return {
            "status": "insufficient_data",
            "predicted_market_value": None,
            "lower_bound": None,
            "upper_bound": None,
            "confidence_grade": "D",
            "methods": [],
            "rationale": "Insufficient comparable sales, cost data, or ML model for this property.",
        }

    total_w = sum(m["weight"] for m in methods)
    for m in methods:
        m["normalized_weight"] = round(m["weight"] / total_w, 3)

    final_val = round(sum(m["estimate"] * m["normalized_weight"] for m in methods), -2)

    # Interval: use ML conformal/quantile interval if available, else +/- 10%
    if ml_res and ml_res.get("lower_bound") and ml_res.get("upper_bound"):
        spread_low = max(0.05, (ml_val - ml_res["lower_bound"]) / max(ml_val, 1.0))
        spread_high = max(0.05, (ml_res["upper_bound"] - ml_val) / max(ml_val, 1.0))
        lower = round(final_val * (1.0 - spread_low), -2)
        upper = round(final_val * (1.0 + spread_high), -2)
    else:
        lower = round(final_val * 0.90, -2)
        upper = round(final_val * 1.10, -2)

    # Confidence grade A-D
    comp_conf = comps_res.get("confidence", 0.0)
    if comp_conf >= 0.78 and ml_val is not None and not comps_res.get("thin_market"):
        grade = "A"
    elif comp_conf >= 0.60 or (ml_val is not None and comp_val is not None):
        grade = "B"
    elif comp_val is not None or ml_val is not None:
        grade = "C"
    else:
        grade = "D"

    return {
        "status": "ok",
        "predicted_market_value": final_val,
        "lower_bound": lower,
        "upper_bound": upper,
        "confidence_grade": grade,
        "methods": methods,
        "rationale": (
            f"Reconciled {len(methods)} approaches: "
            + ", ".join(f"{m['method']} ({int(m['normalized_weight']*100)}%)" for m in methods)
            + "."
        ),
    }
