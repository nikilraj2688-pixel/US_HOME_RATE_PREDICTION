# US Property Intelligence — Architecture & Plan

## 1. System Architecture

```mermaid
flowchart TB
    subgraph Client["Frontend (Next.js + TypeScript + Tailwind)"]
        MapUI["US Choropleth & Drilldown Map (Leaflet)"]
        SearchUI["Geography & Parcel Search"]
        ValUI["Valuation Report & Comps"]
        JurisUI["Assessment & Jurisdiction View"]
        MatrixUI["National Coverage Matrix"]
        MonitorUI["Model Monitoring & Admin"]
    end

    subgraph API["Backend (FastAPI /api/v1)"]
        Auth["JWT Auth & RBAC (viewer, analyst, admin)"]
        GeoRouter["Geographies & Coverage Router"]
        PropRouter["Properties & Comps Router"]
        ValRouter["Valuation Engine Router"]
        JurisRouter["Jurisdiction Rules Router"]
        AdminRouter["Admin, Ingestion & Audit Router"]
    end

    subgraph Engines["Domain & ML Engines"]
        Comps["Sales Comparison Engine"]
        Cost["Cost Approach & Land Decomposition"]
        Income["Income Approach (Optional)"]
        Recon["Reconciliation Engine"]
        ML["Benchmark-First ML (Baseline -> Ridge -> RF -> LightGBM + Conformal Intervals)"]
        Rules["Jurisdiction Rules Engine (50 States + DC)"]
    end

    subgraph Data["Data & Storage (SQLite / PostGIS-ready SQLAlchemy)"]
        DB[("Canonical DB: States, Counties, Parcels, Sales, Assessments, HPI, Rules, Audit")]
        Adapters["Ingestion Adapters (TIGER/Gazetteer, FHFA HPI, ACS 5-yr, Synthetic Tier-1 Seed)"]
    end

    Client -->|REST /api/v1| API
    API --> Engines
    Engines --> DB
    Adapters --> DB
```

## 2. Coverage Tiers
- **Tier 1 (Full Valuation)**: Parcel + sales + assessment data loaded. 3 demo counties: King County WA (`53033`), Travis County TX (`48453`), Cook County IL (`17031`) with ~5,000 synthetic parcels and ~15,000 sales each.
- **Tier 2 (Market Trends Only)**: FHFA HPI available (state/metro/county/ZIP/tract). Valuations refused with explicit missing-data message.
- **Tier 3 (Geography Only)**: Official FIPS boundaries & IDs loaded; no market data.
- **Tier 4 (Unavailable / Unverified)**: Data unavailable or rule not verified.

## 3. Core Guarantees
1. **No Silent Fallbacks**: Never guess geography or fall back across tiers.
2. **Concept Separation**: Market Value != Assessed Value; Land/Building split only when evidence permits.
3. **Leakage Prevention**: Strict time-based splits; no post-valuation-date features.
4. **Fairness & Legal**: No protected-class proxies; ACS is area context only; explicit non-appraisal disclaimer on every report.
