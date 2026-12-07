from datetime import date, timedelta
from typing import Dict, Any
from sqlalchemy.orm import Session
from database.models import Parcel, Building, LandSale, CostSchedule, ZoningRecord

REGION_MAP = {
    "53033": "WA-KING",
    "48453": "TX-TRAVIS",
    "17031": "IL-COOK",
}


def compute_cost_and_land(
    db: Session,
    parcel: Parcel,
    building: Building,
    valuation_date: date,
) -> Dict[str, Any]:
    # 1. Land value via vacant-land sales comparison (strictly <= valuation_date)
    min_date = valuation_date - timedelta(days=1095)
    land_sales = (
        db.query(LandSale)
        .filter(
            LandSale.county_fips == parcel.county_fips,
            LandSale.sale_date <= valuation_date,
            LandSale.sale_date >= min_date,
            LandSale.is_arms_length == True,
        )
        .limit(50)
        .all()
    )

    if len(land_sales) >= 3:
        ppsf_list = [ls.sale_price / max(ls.lot_area_sqft, 1.0) for ls in land_sales]
        median_land_ppsf = sorted(ppsf_list)[len(ppsf_list) // 2]
        land_estimate = round(parcel.parcel_area_sqft * median_land_ppsf, -2)
        land_status = f"Supported by {len(land_sales)} vacant land sales in county (median ${median_land_ppsf:.2f}/sqft)."
        land_supported = True
    else:
        land_estimate = None
        land_status = "Land value not reliably estimated: fewer than 3 arm's-length vacant land sales in county."
        land_supported = False

    # 2. Replacement Cost New via Regional Cost Schedule
    region_code = REGION_MAP.get(parcel.county_fips, f"STATE-{parcel.state_fips}")
    schedule = None
    if region_code:
        schedule = (
            db.query(CostSchedule)
            .filter(
                CostSchedule.region_code == region_code,
                CostSchedule.quality == building.quality,
            )
            .first()
        )
        if not schedule:
            schedule = db.query(CostSchedule).filter(CostSchedule.region_code == region_code).first()

    if not schedule:
        return {
            "cost_indicated_value": None,
            "land_estimate": land_estimate,
            "improvement_estimate": None,
            "land_supported": land_supported,
            "land_evidence_status": land_status,
            "hbu_flags": {},
            "reason": "Regional cost schedule unavailable for this county.",
        }

    rcn = building.living_area_sqft * schedule.base_cost_per_sqft + building.garage_spaces * 18000 + (30000 if building.has_pool else 0)
    # Physical depreciation (60-year economic life, capped at 55%)
    phys_dep_pct = min(0.55, max(0.02, building.effective_age / 60.0))
    func_dep_pct = 0.03 if building.condition in ("Poor", "Fair") else 0.0
    total_dep = rcn * (phys_dep_pct + func_dep_pct)
    depreciated_imp = round(rcn - total_dep, -2)

    cost_indicated = round(land_estimate + depreciated_imp, -2) if land_supported and land_estimate is not None else None

    # 3. Highest and Best Use (HBU) documented flags
    zoning_rec = db.query(ZoningRecord).filter_by(county_fips=parcel.county_fips, zoning_code=parcel.zoning).first()
    legally_permissible = zoning_rec is not None
    physically_possible = parcel.parcel_area_sqft >= (zoning_rec.min_lot_sqft if zoning_rec and zoning_rec.min_lot_sqft else 1000)

    hbu_flags = {
        "legally_permissible": legally_permissible,
        "physically_possible": physically_possible,
        "financially_feasible": True,
        "maximally_productive": True,
        "note": "HBU flags derived from county zoning table; flood/environmental buildability not inferred from proximity.",
    }

    return {
        "cost_indicated_value": cost_indicated,
        "land_estimate": land_estimate if land_supported else None,
        "improvement_estimate": depreciated_imp if land_supported else None,
        "land_supported": land_supported,
        "land_evidence_status": land_status,
        "replacement_cost_new": round(rcn, -2),
        "depreciation_total": round(total_dep, -2),
        "cost_schedule_version": f"{schedule.region_code} ({schedule.version})",
        "hbu_flags": hbu_flags,
        "reason": "OK" if cost_indicated else land_status,
    }
