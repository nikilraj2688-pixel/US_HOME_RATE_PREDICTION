-- PostgreSQL + PostGIS Migration Schema for US Property Intelligence
-- Note: SQLite is used for local demo; this schema mirrors SQLAlchemy models for production PostGIS.

CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS states (
    state_fips VARCHAR(2) PRIMARY KEY,
    usps VARCHAR(2) UNIQUE NOT NULL,
    name VARCHAR(64) NOT NULL,
    lat DOUBLE PRECISION,
    lon DOUBLE PRECISION,
    geom GEOMETRY(MultiPolygon, 4326),
    coverage_tier INTEGER DEFAULT 3,
    source VARCHAR(128),
    effective_date DATE,
    ingestion_date TIMESTAMP DEFAULT NOW(),
    licence VARCHAR(128)
);

CREATE TABLE IF NOT EXISTS counties (
    county_fips VARCHAR(5) PRIMARY KEY,
    state_fips VARCHAR(2) REFERENCES states(state_fips),
    name VARCHAR(128) NOT NULL,
    lat DOUBLE PRECISION,
    lon DOUBLE PRECISION,
    geom GEOMETRY(MultiPolygon, 4326),
    land_area_sqmi DOUBLE PRECISION,
    coverage_tier INTEGER DEFAULT 3,
    acs_median_home_value DOUBLE PRECISION,
    acs_median_income DOUBLE PRECISION,
    acs_households INTEGER,
    source VARCHAR(128),
    effective_date DATE,
    ingestion_date TIMESTAMP DEFAULT NOW(),
    licence VARCHAR(128)
);

CREATE TABLE IF NOT EXISTS parcels (
    parcel_id VARCHAR(64) PRIMARY KEY,
    source_parcel_id VARCHAR(64) NOT NULL,
    state_fips VARCHAR(2) REFERENCES states(state_fips),
    county_fips VARCHAR(5) REFERENCES counties(county_fips),
    address VARCHAR(256) NOT NULL,
    city VARCHAR(128) NOT NULL,
    zip_code VARCHAR(10) NOT NULL,
    census_tract VARCHAR(16),
    lat DOUBLE PRECISION NOT NULL,
    lon DOUBLE PRECISION NOT NULL,
    geom GEOMETRY(Point, 4326),
    parcel_area_sqft DOUBLE PRECISION NOT NULL,
    frontage_ft DOUBLE PRECISION,
    land_use VARCHAR(64),
    zoning VARCHAR(32),
    property_type VARCHAR(64),
    is_sample BOOLEAN DEFAULT TRUE,
    source VARCHAR(128),
    effective_date DATE,
    ingestion_date TIMESTAMP DEFAULT NOW(),
    licence VARCHAR(128)
);

CREATE INDEX IF NOT EXISTS idx_parcels_geom ON parcels USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_counties_geom ON counties USING GIST (geom);
