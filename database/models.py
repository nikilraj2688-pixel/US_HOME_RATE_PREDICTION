from datetime import datetime, date
from typing import Optional
from sqlalchemy import (
    String, Integer, Float, Boolean, Date, DateTime, Text, ForeignKey, JSON, Index
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from database.session import Base


class ProvenanceMixin:
    source: Mapped[str] = mapped_column(String(128), default="system")
    effective_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    ingestion_date: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    licence: Mapped[str] = mapped_column(String(128), default="Public Domain / Synthetic")


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(256))
    role: Mapped[str] = mapped_column(String(32), default="viewer")  # viewer, analyst, admin
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class State(Base, ProvenanceMixin):
    __tablename__ = "states"
    state_fips: Mapped[str] = mapped_column(String(2), primary_key=True)
    usps: Mapped[str] = mapped_column(String(2), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(64), index=True)
    lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    lon: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    coverage_tier: Mapped[int] = mapped_column(Integer, default=3)  # 1, 2, 3, 4


class County(Base, ProvenanceMixin):
    __tablename__ = "counties"
    county_fips: Mapped[str] = mapped_column(String(5), primary_key=True)
    state_fips: Mapped[str] = mapped_column(String(2), ForeignKey("states.state_fips"), index=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    lon: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    land_area_sqmi: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    coverage_tier: Mapped[int] = mapped_column(Integer, default=3)
    acs_median_home_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    acs_median_income: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    acs_households: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)


class Jurisdiction(Base, ProvenanceMixin):
    __tablename__ = "jurisdictions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    state_fips: Mapped[str] = mapped_column(String(2), ForeignKey("states.state_fips"), index=True)
    county_fips: Mapped[Optional[str]] = mapped_column(String(5), ForeignKey("counties.county_fips"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(128))
    authority_name: Mapped[str] = mapped_column(String(256))
    authority_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)


class Parcel(Base, ProvenanceMixin):
    __tablename__ = "parcels"
    parcel_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_parcel_id: Mapped[str] = mapped_column(String(64), index=True)
    state_fips: Mapped[str] = mapped_column(String(2), ForeignKey("states.state_fips"), index=True)
    county_fips: Mapped[str] = mapped_column(String(5), ForeignKey("counties.county_fips"), index=True)
    address: Mapped[str] = mapped_column(String(256), index=True)
    city: Mapped[str] = mapped_column(String(128), index=True)
    zip_code: Mapped[str] = mapped_column(String(10), index=True)
    census_tract: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    lat: Mapped[float] = mapped_column(Float, index=True)
    lon: Mapped[float] = mapped_column(Float, index=True)
    parcel_area_sqft: Mapped[float] = mapped_column(Float)
    frontage_ft: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    land_use: Mapped[str] = mapped_column(String(64))
    zoning: Mapped[str] = mapped_column(String(32))
    property_type: Mapped[str] = mapped_column(String(64), index=True)  # SFR, Condo, Townhome, Multi-Family
    is_sample: Mapped[bool] = mapped_column(Boolean, default=True)


class Building(Base, ProvenanceMixin):
    __tablename__ = "buildings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    parcel_id: Mapped[str] = mapped_column(String(64), ForeignKey("parcels.parcel_id"), index=True)
    living_area_sqft: Mapped[float] = mapped_column(Float)
    year_built: Mapped[int] = mapped_column(Integer)
    effective_age: Mapped[int] = mapped_column(Integer)
    bedrooms: Mapped[int] = mapped_column(Integer)
    bathrooms: Mapped[float] = mapped_column(Float)
    stories: Mapped[float] = mapped_column(Float, default=1.0)
    construction_type: Mapped[str] = mapped_column(String(64), default="Frame")
    condition: Mapped[str] = mapped_column(String(32), default="Average")  # Poor, Fair, Average, Good, Excellent
    quality: Mapped[str] = mapped_column(String(32), default="Average")
    garage_spaces: Mapped[int] = mapped_column(Integer, default=0)
    basement_sqft: Mapped[float] = mapped_column(Float, default=0.0)
    has_pool: Mapped[bool] = mapped_column(Boolean, default=False)
    renovated_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)


class Transaction(Base, ProvenanceMixin):
    __tablename__ = "transactions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    parcel_id: Mapped[str] = mapped_column(String(64), ForeignKey("parcels.parcel_id"), index=True)
    sale_date: Mapped[date] = mapped_column(Date, index=True)
    sale_price: Mapped[float] = mapped_column(Float)
    deed_type: Mapped[str] = mapped_column(String(64), default="Warranty Deed")
    is_arms_length: Mapped[bool] = mapped_column(Boolean, default=True)
    sale_flags: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(32), default="verified")


class Assessment(Base, ProvenanceMixin):
    __tablename__ = "assessments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    parcel_id: Mapped[str] = mapped_column(String(64), ForeignKey("parcels.parcel_id"), index=True)
    tax_year: Mapped[int] = mapped_column(Integer, index=True)
    assessed_land_value: Mapped[float] = mapped_column(Float)
    assessed_improvement_value: Mapped[float] = mapped_column(Float)
    assessed_total_value: Mapped[float] = mapped_column(Float)
    assessment_ratio: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    exemption_flags: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    authority: Mapped[str] = mapped_column(String(128))


class LandSale(Base, ProvenanceMixin):
    __tablename__ = "land_sales"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    county_fips: Mapped[str] = mapped_column(String(5), ForeignKey("counties.county_fips"), index=True)
    address: Mapped[str] = mapped_column(String(256))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    lot_area_sqft: Mapped[float] = mapped_column(Float)
    sale_date: Mapped[date] = mapped_column(Date)
    sale_price: Mapped[float] = mapped_column(Float)
    zoning: Mapped[str] = mapped_column(String(32))
    is_arms_length: Mapped[bool] = mapped_column(Boolean, default=True)


class ZoningRecord(Base, ProvenanceMixin):
    __tablename__ = "zoning_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    county_fips: Mapped[str] = mapped_column(String(5), index=True)
    zoning_code: Mapped[str] = mapped_column(String(32), index=True)
    description: Mapped[str] = mapped_column(String(256))
    min_lot_sqft: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    max_height_ft: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    allowed_uses: Mapped[str] = mapped_column(String(256))


class MarketIndex(Base, ProvenanceMixin):
    __tablename__ = "market_indices"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    geo_type: Mapped[str] = mapped_column(String(32), index=True)  # state, county, metro, zip
    geo_id: Mapped[str] = mapped_column(String(32), index=True)
    geo_name: Mapped[str] = mapped_column(String(128))
    year: Mapped[int] = mapped_column(Integer, index=True)
    quarter: Mapped[int] = mapped_column(Integer)
    index_nsa: Mapped[float] = mapped_column(Float)
    yoy_change_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    five_yr_change_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)


class SourceRegistry(Base):
    __tablename__ = "source_registry"
    source_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    source_url: Mapped[str] = mapped_column(String(512))
    vintage: Mapped[str] = mapped_column(String(64))
    licence: Mapped[str] = mapped_column(String(128))
    description: Mapped[str] = mapped_column(Text)


class SourceIngestionRun(Base):
    __tablename__ = "source_ingestion_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_id: Mapped[str] = mapped_column(String(64), ForeignKey("source_registry.source_id"))
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="running")
    rows_ingested: Mapped[int] = mapped_column(Integer, default=0)
    rows_failed: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class ValuationJob(Base):
    __tablename__ = "valuation_jobs"
    valuation_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    parcel_id: Mapped[str] = mapped_column(String(64), index=True)
    valuation_date: Mapped[date] = mapped_column(Date)
    purpose: Mapped[str] = mapped_column(String(64), default="market_analysis")
    status: Mapped[str] = mapped_column(String(32), default="completed")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    requested_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)


class ValuationResult(Base):
    __tablename__ = "valuation_results"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    valuation_id: Mapped[str] = mapped_column(String(64), ForeignKey("valuation_jobs.valuation_id"), unique=True)
    parcel_id: Mapped[str] = mapped_column(String(64), index=True)
    valuation_date: Mapped[date] = mapped_column(Date)
    predicted_market_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    lower_bound: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    upper_bound: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    land_estimate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    improvement_estimate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    land_evidence_status: Mapped[str] = mapped_column(String(256), default="Land value not reliably estimated")
    method: Mapped[str] = mapped_column(String(64))
    model_version: Mapped[str] = mapped_column(String(64))
    confidence_grade: Mapped[str] = mapped_column(String(4))
    explanation_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ComparableSale(Base):
    __tablename__ = "comparable_sales"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    valuation_id: Mapped[str] = mapped_column(String(64), ForeignKey("valuation_jobs.valuation_id"), index=True)
    subject_parcel_id: Mapped[str] = mapped_column(String(64), index=True)
    comp_parcel_id: Mapped[str] = mapped_column(String(64))
    sale_date: Mapped[date] = mapped_column(Date)
    sale_price: Mapped[float] = mapped_column(Float)
    adjusted_price: Mapped[float] = mapped_column(Float)
    distance_miles: Mapped[float] = mapped_column(Float)
    similarity_score: Mapped[float] = mapped_column(Float)
    adjustments_json: Mapped[dict] = mapped_column(JSON, default=dict)
    selection_reason: Mapped[str] = mapped_column(String(256))


class ModelRegistry(Base):
    __tablename__ = "model_registry"
    model_version: Mapped[str] = mapped_column(String(64), primary_key=True)
    county_fips: Mapped[str] = mapped_column(String(5), index=True)
    algorithm: Mapped[str] = mapped_column(String(64))
    trained_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    train_start_date: Mapped[date] = mapped_column(Date)
    train_end_date: Mapped[date] = mapped_column(Date)
    test_start_date: Mapped[date] = mapped_column(Date)
    test_end_date: Mapped[date] = mapped_column(Date)
    is_promoted: Mapped[bool] = mapped_column(Boolean, default=False)
    artifact_path: Mapped[str] = mapped_column(String(256))
    feature_importance_json: Mapped[dict] = mapped_column(JSON, default=dict)


class ModelMetric(Base):
    __tablename__ = "model_metrics"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    model_version: Mapped[str] = mapped_column(String(64), ForeignKey("model_registry.model_version"), index=True)
    segment_type: Mapped[str] = mapped_column(String(64))  # overall, property_type, price_band
    segment_value: Mapped[str] = mapped_column(String(64))
    mae: Mapped[float] = mapped_column(Float)
    rmse: Mapped[float] = mapped_column(Float)
    median_ae: Mapped[float] = mapped_column(Float)
    mape_pct: Mapped[float] = mapped_column(Float)
    interval_coverage_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sample_count: Mapped[int] = mapped_column(Integer)


class JurisdictionRule(Base):
    __tablename__ = "jurisdiction_rules"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    state_fips: Mapped[str] = mapped_column(String(2), index=True)
    county_fips: Mapped[Optional[str]] = mapped_column(String(5), nullable=True, index=True)
    assessment_authority: Mapped[str] = mapped_column(String(256))
    assessment_date_desc: Mapped[str] = mapped_column(String(128))
    tax_year: Mapped[int] = mapped_column(Integer)
    assessment_ratio: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    property_class: Mapped[str] = mapped_column(String(64), default="Residential")
    exemptions_json: Mapped[dict] = mapped_column(JSON, default=dict)
    appeal_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    source_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    retrieval_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    effective_period: Mapped[str] = mapped_column(String(64), default="2025")
    data_owner: Mapped[str] = mapped_column(String(128), default="State/County Authority")
    licence: Mapped[str] = mapped_column(String(64), default="Public")
    update_frequency: Mapped[str] = mapped_column(String(64), default="Annual")
    verification_status: Mapped[str] = mapped_column(String(32), default="not verified")  # verified, not verified


class CostSchedule(Base, ProvenanceMixin):
    __tablename__ = "cost_schedules"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    region_code: Mapped[str] = mapped_column(String(32), index=True)  # e.g., WA-KING, TX-TRAVIS, IL-COOK
    property_type: Mapped[str] = mapped_column(String(64))
    quality: Mapped[str] = mapped_column(String(32))
    base_cost_per_sqft: Mapped[float] = mapped_column(Float)
    version: Mapped[str] = mapped_column(String(32))


class CoverageStatus(Base):
    __tablename__ = "coverage_status"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    state_fips: Mapped[str] = mapped_column(String(2), index=True)
    county_fips: Mapped[Optional[str]] = mapped_column(String(5), nullable=True, index=True)
    tier: Mapped[int] = mapped_column(Integer)
    has_parcels: Mapped[bool] = mapped_column(Boolean, default=False)
    has_sales: Mapped[bool] = mapped_column(Boolean, default=False)
    has_assessments: Mapped[bool] = mapped_column(Boolean, default=False)
    has_hpi: Mapped[bool] = mapped_column(Boolean, default=False)
    has_zoning: Mapped[bool] = mapped_column(Boolean, default=False)
    rules_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CoverageRequest(Base):
    __tablename__ = "coverage_requests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    state_fips: Mapped[str] = mapped_column(String(2))
    county_fips: Mapped[Optional[str]] = mapped_column(String(5), nullable=True)
    requested_by: Mapped[str] = mapped_column(String(128))
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    actor: Mapped[str] = mapped_column(String(64))
    target_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    details_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
