"use client";

import React, { useEffect, useState } from "react";
import {
  Search, MapPin, Building2, TrendingUp, ShieldCheck, BarChart3,
  Globe, AlertTriangle, CheckCircle2, Info, Sun, Moon, ExternalLink,
  X, Calculator, Loader2, Printer, PlusCircle, RotateCcw
} from "lucide-react";
import ValuationReport from "@/components/ValuationReport";

const API_BASE = "/api/v1";

const TIER_BADGE: Record<number, { label: string; cls: string }> = {
  1: { label: "Tier 1: Full Valuation", cls: "bg-emerald-100 text-emerald-800 border-emerald-300" },
  2: { label: "Tier 2: Market Trends Only", cls: "bg-sky-100 text-sky-800 border-sky-300" },
  3: { label: "Tier 3: Geography Only", cls: "bg-amber-100 text-amber-800 border-amber-300" },
  4: { label: "Tier 4: Unavailable", cls: "bg-slate-200 text-slate-700 border-slate-300" },
};

const GRADE_BADGE: Record<string, string> = {
  A: "bg-emerald-600 text-white",
  B: "bg-sky-600 text-white",
  C: "bg-amber-500 text-white",
  D: "bg-rose-600 text-white",
};

const DEFAULT_PRED_FORM = {
  county_fips: "53033",
  city: "Seattle",
  zip_code: "98101",
  lat: "",
  lon: "",
  property_type: "SFR",
  living_area_sqft: 2200,
  lot_size_sqft: 6500,
  year_built: 2005,
  bedrooms: 3,
  bathrooms: 2.5,
  stories: 2,
  condition: "Good",
  quality: "Good",
  garage_spaces: 2,
  has_basement: false,
  has_pool: false,
  renovated_year: "",
  valuation_date: "2025-11-01",
  purpose: "market_value_estimate",
};

export default function HomePage() {
  const [dark, setDark] = useState(false);
  const [tab, setTab] = useState<"explore" | "predict" | "valuation" | "matrix" | "methodology">("explore");

  // Unified Search
  const [searchQuery, setSearchQuery] = useState("");
  const [searchCounty, setSearchCounty] = useState("all");
  const [searchLimit, setSearchLimit] = useState(10);
  const [acOpen, setAcOpen] = useState(false);
  const [acIndex, setAcIndex] = useState(-1);
  const [acData, setAcData] = useState<any>({ places: [], addresses: [] });
  const [searchResults, setSearchResults] = useState<any>({ places: [], addresses: [], total_addresses: 0 });
  const [searchLoading, setSearchLoading] = useState(false);
  const [hasSearched, setHasSearched] = useState(false);

  // Map & State Panel
  const [coverage, setCoverage] = useState<any>(null);
  const [mapColorMode, setMapColorMode] = useState<"tier" | "hpi">("tier");
  const [selectedState, setSelectedState] = useState<any>(null);
  const [stateCounties, setStateCounties] = useState<any[]>([]);
  const [hpiData, setHpiData] = useState<any>(null);
  const [jurisdiction, setJurisdiction] = useState<any>(null);

  // Property Profile & Valuation
  const [selectedProp, setSelectedProp] = useState<any>(null);
  const [valuation, setValuation] = useState<any>(null);
  const [loading, setLoading] = useState(false);

  // House Price Prediction Tab
  const [predStateFips, setPredStateFips] = useState("53");
  const [predCounties, setPredCounties] = useState<any[]>([{ county_fips: "53033", name: "King County", coverage_tier: 1 }]);
  const [predForm, setPredForm] = useState<any>(DEFAULT_PRED_FORM);
  const [loadParcelId, setLoadParcelId] = useState("53033-00001");
  const [predLoading, setPredLoading] = useState(false);
  const [predResult, setPredResult] = useState<any>(null);
  const [basePredValue, setBasePredValue] = useState<number | null>(null);
  const [savedPreds, setSavedPreds] = useState<any[]>([]);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
  }, [dark]);

  useEffect(() => {
    fetch(`${API_BASE}/coverage`).then(r => r.json()).then(setCoverage).catch(() => {});
  }, []);

  useEffect(() => {
    if (searchQuery.trim().length < 2) {
      setAcData({ places: [], addresses: [] });
      setAcOpen(false);
      return;
    }
    const timer = setTimeout(async () => {
      const r = await fetch(`${API_BASE}/search?q=${encodeURIComponent(searchQuery.trim())}&county_fips=${searchCounty}&limit=5`);
      if (r.ok) {
        const d = await r.json();
        setAcData({ places: (d.places || []).slice(0, 4), addresses: (d.addresses || []).slice(0, 4) });
        setAcOpen(true);
        setAcIndex(-1);
      }
    }, 200);
    return () => clearTimeout(timer);
  }, [searchQuery, searchCounty]);

  async function runUnifiedSearch(q = searchQuery, county = searchCounty, limit = 10) {
    setSearchLoading(true);
    setAcOpen(false);
    setHasSearched(true);
    try {
      const r = await fetch(`${API_BASE}/search?q=${encodeURIComponent(q.trim())}&county_fips=${county}&limit=${limit}`);
      const d = await r.json();
      setSearchResults(d);
      if (d.places?.length > 0 && d.addresses?.length === 0) {
        const st = coverage?.states?.find((s: any) => s.state_fips === d.places[0].state_fips);
        if (st) await selectState(st);
      }
    } finally {
      setSearchLoading(false);
    }
  }

  async function selectState(st: any) {
    setSelectedState(st);
    const [hpiRes, jurRes, covRes] = await Promise.all([
      fetch(`${API_BASE}/market-trends?geography=${st.state_fips}`),
      fetch(`${API_BASE}/jurisdictions/${st.state_fips}/00000`),
      fetch(`${API_BASE}/coverage/${st.state_fips}`),
    ]);
    setHpiData(await hpiRes.json());
    if (jurRes.ok) setJurisdiction(await jurRes.json());
    if (covRes.ok) {
      const cd = await covRes.json();
      setStateCounties(cd.counties || []);
    }
  }

  async function openPropertyProfile(parcelId: string) {
    setLoading(true);
    const pr = await fetch(`${API_BASE}/properties/${parcelId}`);
    const pd = await pr.json();
    setSelectedProp(pd);
    setLoading(false);
  }

  async function loadPropertyAndValue(parcelId: string) {
    setLoading(true);
    setTab("valuation");
    try {
      const pr = await fetch(`${API_BASE}/properties/${parcelId}`);
      const pd = await pr.json();
      setSelectedProp(pd);

      const vr = await fetch(`${API_BASE}/valuations`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ parcel_id: parcelId, valuation_date: "2025-11-01", purpose: "market_analysis" }),
      });
      setValuation(await vr.json());

      if (pd.parcel) {
        const jr = await fetch(`${API_BASE}/jurisdictions/${pd.parcel.state_fips}/${pd.parcel.county_fips}`);
        if (jr.ok) setJurisdiction(await jr.json());
      }
    } finally {
      setLoading(false);
    }
  }

  async function runPrediction(formOverride?: any, isWhatIf = false) {
    const f = formOverride || predForm;
    setPredLoading(true);
    try {
      const payload = {
        ...f,
        lat: f.lat ? parseFloat(f.lat) : null,
        lon: f.lon ? parseFloat(f.lon) : null,
        living_area_sqft: Number(f.living_area_sqft),
        lot_size_sqft: Number(f.lot_size_sqft),
        year_built: Number(f.year_built),
        bedrooms: Number(f.bedrooms),
        bathrooms: Number(f.bathrooms),
        stories: Number(f.stories),
        garage_spaces: Number(f.garage_spaces),
        renovated_year: f.renovated_year ? Number(f.renovated_year) : null,
      };
      const r = await fetch(`${API_BASE}/predictions`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await r.json();
      setPredResult(data);
      if (!isWhatIf && data.predicted_market_value) {
        setBasePredValue(data.predicted_market_value);
      }
    } finally {
      setPredLoading(false);
    }
  }

  async function handlePredStateChange(stFips: string) {
    setPredStateFips(stFips);
    const r = await fetch(`${API_BASE}/coverage/${stFips}`);
    if (r.ok) {
      const d = await r.json();
      const t1 = (d.counties || []).filter((c: any) => c.coverage_tier === 1);
      setPredCounties(t1);
      if (t1.length > 0) {
        setPredForm((prev: any) => ({ ...prev, county_fips: t1[0].county_fips, city: t1[0].name }));
      }
    }
  }

  async function prefillFromParcel() {
    if (!loadParcelId.trim()) return;
    const r = await fetch(`${API_BASE}/properties/${encodeURIComponent(loadParcelId.trim())}`);
    if (!r.ok) {
      alert("Parcel not found in Tier 1 counties.");
      return;
    }
    const d = await r.json();
    if (d.parcel && d.building) {
      setPredForm({
        ...predForm,
        county_fips: d.parcel.county_fips,
        city: d.parcel.city,
        zip_code: d.parcel.zip_code,
        lat: String(d.parcel.lat),
        lon: String(d.parcel.lon),
        property_type: d.parcel.property_type,
        living_area_sqft: d.building.living_area_sqft,
        lot_size_sqft: d.parcel.parcel_area_sqft,
        year_built: d.building.year_built,
        bedrooms: d.building.bedrooms,
        bathrooms: d.building.bathrooms,
        condition: d.building.condition,
        quality: d.building.quality,
        garage_spaces: d.building.garage_spaces,
        has_basement: d.building.basement_sqft > 0,
        has_pool: d.building.has_pool,
      });
    }
  }

  return (
    <div className="min-h-screen flex flex-col">
      {/* Header */}
      <header className="border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 px-6 py-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Building2 className="w-7 h-7 text-indigo-600" />
          <div>
            <h1 className="text-xl font-bold tracking-tight">US Property Intelligence</h1>
            <p className="text-xs text-slate-500">Jurisdiction-Aware Valuation & Market Intelligence (50 States + DC)</p>
          </div>
        </div>
        <nav className="flex items-center gap-2 flex-wrap">
          {[
            ["explore", "Explore & Search"],
            ["predict", "House Price Prediction"],
            ["valuation", "Valuation Report"],
            ["matrix", "Coverage Matrix"],
            ["methodology", "Methodology & Fairness"],
          ].map(([id, label]) => (
            <button
              key={id}
              onClick={() => setTab(id as any)}
              className={`px-3 py-1.5 rounded-lg text-sm font-medium transition ${
                tab === id
                  ? "bg-indigo-600 text-white"
                  : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
              }`}
            >
              {label}
            </button>
          ))}
          <button
            onClick={() => setDark(!dark)}
            className="p-2 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
            aria-label="Toggle theme"
          >
            {dark ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
          </button>
        </nav>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto p-6 space-y-6">
        {tab === "explore" && (
          <div className="space-y-6">
            {/* Unified Search Bar */}
            <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3 relative">
              <form
                onSubmit={e => { e.preventDefault(); setSearchLimit(10); runUnifiedSearch(searchQuery, searchCounty, 10); }}
                className="flex gap-2"
              >
                <div className="relative flex-1">
                  <Search className="w-4 h-4 absolute left-3.5 top-3 text-slate-400" />
                  <input
                    value={searchQuery}
                    onChange={e => setSearchQuery(e.target.value)}
                    onKeyDown={e => {
                      const flat = [...(acData.places || []), ...(acData.addresses || [])];
                      if (e.key === "Escape") { setAcOpen(false); }
                      else if (e.key === "ArrowDown") { e.preventDefault(); setAcIndex(i => Math.min(i + 1, flat.length - 1)); }
                      else if (e.key === "ArrowUp") { e.preventDefault(); setAcIndex(i => Math.max(i - 1, -1)); }
                      else if (e.key === "Enter" && acOpen && acIndex >= 0 && flat[acIndex]) {
                        e.preventDefault();
                        const item = flat[acIndex];
                        setAcOpen(false);
                        if (item.parcel_id) {
                          openPropertyProfile(item.parcel_id);
                        } else {
                          const st = coverage?.states?.find((s: any) => s.state_fips === item.state_fips);
                          if (st) selectState(st);
                        }
                      }
                    }}
                    placeholder="Search a state, city, ZIP or address (e.g. Seattle, 98101, 3566 Lakeview Ave)"
                    className="w-full pl-10 pr-9 py-2.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent text-sm"
                  />
                  {searchQuery && (
                    <button
                      type="button"
                      onClick={() => { setSearchQuery(""); setAcOpen(false); setHasSearched(false); setSearchResults({ places: [], addresses: [], total_addresses: 0 }); }}
                      className="absolute right-3 top-3 text-slate-400 hover:text-slate-600"
                      aria-label="Clear search"
                    >
                      <X className="w-4 h-4" />
                    </button>
                  )}

                  {/* Live Autocomplete Dropdown */}
                  {acOpen && (acData.places?.length > 0 || acData.addresses?.length > 0) && (
                    <div className="absolute z-30 left-0 right-0 mt-1 bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl shadow-lg overflow-hidden">
                      {acData.places?.length > 0 && (
                        <div>
                          <div className="px-3 py-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400 bg-slate-50 dark:bg-slate-800">Places</div>
                          {acData.places.map((pl: any, idx: number) => (
                            <button
                              key={`pl-${idx}`}
                              type="button"
                              onClick={() => {
                                setAcOpen(false);
                                setSearchQuery(pl.label);
                                if (pl.county_fips) {
                                  setSearchCounty(pl.county_fips);
                                  runUnifiedSearch("", pl.county_fips, 10);
                                }
                                const st = coverage?.states?.find((s: any) => s.state_fips === pl.state_fips);
                                if (st) selectState(st);
                              }}
                              className={`w-full text-left px-3 py-2 text-sm flex justify-between items-center hover:bg-slate-100 dark:hover:bg-slate-800 ${acIndex === idx ? "bg-indigo-50 dark:bg-indigo-950" : ""}`}
                            >
                              <span>{pl.label}</span>
                              <span className={`text-xs px-2 py-0.5 rounded border ${TIER_BADGE[pl.coverage_tier]?.cls}`}>Tier {pl.coverage_tier}</span>
                            </button>
                          ))}
                        </div>
                      )}
                      {acData.addresses?.length > 0 && (
                        <div>
                          <div className="px-3 py-1 text-[11px] font-semibold uppercase tracking-wider text-slate-400 bg-slate-50 dark:bg-slate-800">Addresses</div>
                          {acData.addresses.map((ad: any, idx: number) => {
                            const flatIdx = (acData.places?.length || 0) + idx;
                            return (
                              <button
                                key={ad.parcel_id}
                                type="button"
                                onClick={() => { setAcOpen(false); openPropertyProfile(ad.parcel_id); }}
                                className={`w-full text-left px-3 py-2 text-sm flex justify-between items-center hover:bg-slate-100 dark:hover:bg-slate-800 ${acIndex === flatIdx ? "bg-indigo-50 dark:bg-indigo-950" : ""}`}
                              >
                                <span>{ad.address}, {ad.city} {ad.zip_code}</span>
                                <span className="text-xs text-slate-500">{ad.bedrooms}bd • {ad.bathrooms}ba • {ad.living_area_sqft} sqft</span>
                              </button>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  )}
                </div>
                <button
                  type="submit"
                  className="px-5 py-2.5 rounded-lg bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700 flex items-center gap-1.5"
                >
                  <Search className="w-4 h-4" /> Search
                </button>
              </form>

              {/* Optional County Filter Chips & Quick-Start Examples */}
              <div className="flex flex-wrap items-center justify-between gap-3 text-xs">
                <div className="flex items-center gap-1.5 flex-wrap">
                  <span className="text-slate-500">Filter:</span>
                  {[["all", "All"], ["53033", "King WA"], ["48453", "Travis TX"], ["17031", "Cook IL"]].map(([fips, lbl]) => (
                    <button
                      key={fips}
                      type="button"
                      onClick={() => { setSearchCounty(fips); if (hasSearched) runUnifiedSearch(searchQuery, fips, searchLimit); }}
                      className={`px-2.5 py-1 rounded-full border transition ${searchCounty === fips ? "bg-indigo-600 text-white border-indigo-600" : "border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"}`}
                    >
                      {lbl}
                    </button>
                  ))}
                </div>
                <div className="flex items-center gap-1.5 flex-wrap">
                  <span className="text-slate-500">Try:</span>
                  {["Seattle", "Austin", "Chicago", "98101"].map(ex => (
                    <button
                      key={ex}
                      type="button"
                      onClick={() => { setSearchQuery(ex); setSearchLimit(10); runUnifiedSearch(ex, searchCounty, 10); }}
                      className="px-2.5 py-1 rounded-full bg-slate-100 dark:bg-slate-800 hover:bg-indigo-100 dark:hover:bg-indigo-950 text-slate-700 dark:text-slate-300"
                    >
                      {ex}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {/* Search Results */}
            {searchLoading && <div className="text-sm text-slate-500">Searching...</div>}
            {hasSearched && !searchLoading && searchResults.addresses?.length === 0 && searchResults.places?.length === 0 && (
              <div className="bg-amber-50 dark:bg-amber-950/30 border border-amber-300 rounded-xl p-4 text-sm text-amber-800 dark:text-amber-300">
                No match found for &ldquo;{searchQuery}&rdquo;. Try a city or ZIP code (e.g., Seattle, Austin, 98101).
              </div>
            )}

            {hasSearched && !searchLoading && searchResults.places?.length > 0 && searchResults.addresses?.length === 0 && (
              <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 space-y-2">
                <div className="text-xs font-semibold text-slate-500">Select a matching place to view homes (Synthetic sample data):</div>
                <div className="flex flex-wrap gap-2">
                  {searchResults.places.map((pl: any, idx: number) => (
                    <button
                      key={`disambig-${idx}`}
                      onClick={() => {
                        if (pl.county_fips) {
                          setSearchCounty(pl.county_fips);
                          runUnifiedSearch("", pl.county_fips, 10);
                        }
                        const st = coverage?.states?.find((s: any) => s.state_fips === pl.state_fips);
                        if (st) selectState(st);
                      }}
                      className="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 hover:border-indigo-500 text-xs font-medium flex items-center gap-2"
                    >
                      <span>{pl.label}</span>
                      <span className={`px-1.5 py-0.5 rounded border text-[10px] ${TIER_BADGE[pl.coverage_tier]?.cls}`}>
                        {pl.coverage_tier === 1 ? "Tier 1 (Sample)" : `Tier ${pl.coverage_tier}`}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {searchResults.addresses?.length > 0 && (
              <div className="space-y-3">
                <div className="flex justify-between items-center">
                  <h2 className="font-semibold text-sm">Homes in this area ({searchResults.total_addresses} matches)</h2>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {searchResults.addresses.map((p: any) => (
                    <div key={p.parcel_id} className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4 flex justify-between items-center gap-3">
                      <button onClick={() => openPropertyProfile(p.parcel_id)} className="text-left flex-1">
                        <div className="font-semibold text-sm">{p.address}</div>
                        <div className="text-xs text-slate-500">{p.city}, {p.zip_code}</div>
                        <div className="text-xs text-slate-600 dark:text-slate-400 mt-1">
                          {p.bedrooms} bd • {p.bathrooms} ba • {p.living_area_sqft} sqft
                        </div>
                      </button>
                      <button
                        onClick={() => loadPropertyAndValue(p.parcel_id)}
                        className="px-3 py-1.5 rounded-lg bg-indigo-600 text-white text-xs font-medium hover:bg-indigo-700 shrink-0"
                      >
                        Get Price Estimate
                      </button>
                    </div>
                  ))}
                </div>
                {searchResults.total_addresses > searchResults.addresses.length && (
                  <button
                    onClick={() => { const nl = searchLimit + 10; setSearchLimit(nl); runUnifiedSearch(searchQuery, searchCounty, nl); }}
                    className="px-4 py-2 rounded-lg border border-slate-300 dark:border-slate-700 text-xs font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
                  >
                    Show more
                  </button>
                )}
              </div>
            )}

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <div className="lg:col-span-3 space-y-6">
              {/* Property Profile Card if selected */}
              {selectedProp?.parcel && (
                <div className="bg-white dark:bg-slate-900 rounded-xl border border-indigo-300 dark:border-indigo-800 p-5 space-y-3">
                  <div className="flex justify-between items-start gap-4">
                    <div>
                      <span className="text-xs px-2 py-0.5 rounded bg-emerald-100 text-emerald-800 font-medium">Tier 1 Property Profile • Sample Data</span>
                      <h3 className="text-lg font-bold mt-1">{selectedProp.parcel.address}, {selectedProp.parcel.city} {selectedProp.parcel.zip_code}</h3>
                      <p className="text-xs text-slate-500">
                        Parcel ID: {selectedProp.parcel.parcel_id} • {selectedProp.parcel.property_type} • {selectedProp.building?.living_area_sqft} sqft • Built {selectedProp.building?.year_built}
                      </p>
                    </div>
                    <button
                      onClick={() => loadPropertyAndValue(selectedProp.parcel.parcel_id)}
                      className="px-4 py-2 rounded-lg bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700 shrink-0"
                    >
                      Get Valuation
                    </button>
                  </div>
                </div>
              )}

              {/* State Panel */}
              {selectedState && (
                <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-6 space-y-4">
                  <div className="flex justify-between items-start">
                    <div>
                      <h2 className="text-xl font-bold">{selectedState.name} ({selectedState.usps})</h2>
                      <p className="text-xs text-slate-500">
                        State FIPS: {selectedState.state_fips}
                        {selectedState.county_counts?.[1] > 0 && ` • Tier 2 state, contains ${selectedState.county_counts[1]} Tier 1 county`}
                      </p>
                    </div>
                    <span className={`text-xs px-2.5 py-1 rounded-full border font-medium ${TIER_BADGE[selectedState.coverage_tier]?.cls}`}>
                      {TIER_BADGE[selectedState.coverage_tier]?.label}
                    </span>
                  </div>

                  {hpiData?.series?.length > 0 && (
                    <div>
                      <h3 className="text-sm font-semibold mb-2 flex items-center gap-2">
                        <TrendingUp className="w-4 h-4 text-sky-600" /> FHFA House Price Index (Latest 6 Quarters)
                      </h3>
                      <div className="grid grid-cols-3 sm:grid-cols-6 gap-2">
                        {hpiData.series.slice(-6).map((pt: any) => (
                          <div key={pt.period} className="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800 text-center">
                            <div className="text-xs text-slate-500">{pt.period}</div>
                            <div className="font-bold text-sm">{pt.index_nsa}</div>
                            {pt.yoy_change_pct !== null && (
                              <div className="text-xs text-emerald-600">+{pt.yoy_change_pct}% YoY</div>
                            )}
                          </div>
                        ))}
                      </div>
                      <p className="text-xs text-slate-500 mt-2">
                        Source: FHFA House Price Index • Base period: 2020 Q1 • Data vintage: 2025 Q4 • Sample data
                      </p>
                    </div>
                  )}

                  <div className="flex flex-wrap items-center gap-3 pt-2 text-xs">
                    <a href="https://msc.fema.gov/portal/home" target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-indigo-600 hover:underline font-medium">
                      FEMA Flood Map Service Center <ExternalLink className="w-3 h-3" />
                    </a>
                    <span className="text-slate-500">
                      FEMA&apos;s portal may be unavailable in some regions or networks. If it doesn&apos;t load, try{" "}
                      <a href="https://www.fema.gov/flood-maps" target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:underline">
                        https://www.fema.gov/flood-maps
                      </a>
                    </span>
                    {jurisdiction && (
                      <span className="text-slate-600 dark:text-slate-300">
                        <strong>{jurisdiction.status_label || `State rule: ${jurisdiction.verification_status}`}</strong>
                      </span>
                    )}
                  </div>

                  {stateCounties.length > 0 && (
                    <div>
                      <h4 className="text-xs font-semibold text-slate-500 mb-2">Counties in {selectedState.name} ({stateCounties.length})</h4>
                      <div className="flex flex-wrap gap-1.5 max-h-32 overflow-y-auto">
                        {stateCounties.slice(0, 30).map((c: any) => (
                          <span key={c.county_fips} className={`text-xs px-2 py-0.5 rounded border ${TIER_BADGE[c.coverage_tier]?.cls}`}>
                            {c.name} (T{c.coverage_tier})
                          </span>
                        ))}
                        {stateCounties.length > 30 && <span className="text-xs text-slate-400">+{stateCounties.length - 30} more</span>}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* US Choropleth Grid Map (50 States + DC) */}
              {coverage && (
                <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4">
                  <div className="flex flex-wrap justify-between items-center gap-2">
                    <div>
                      <h2 className="font-bold">US Coverage & HPI Map (50 States + DC)</h2>
                      <p className="text-xs text-slate-500">Click any state to inspect HPI trends, counties, and jurisdiction rules.</p>
                    </div>
                    <div className="flex rounded-lg border border-slate-200 dark:border-slate-700 overflow-hidden text-xs">
                      <button
                        onClick={() => setMapColorMode("tier")}
                        className={`px-3 py-1.5 ${mapColorMode === "tier" ? "bg-indigo-600 text-white" : ""}`}
                      >
                        Coverage Tier
                      </button>
                      <button
                        onClick={() => setMapColorMode("hpi")}
                        className={`px-3 py-1.5 ${mapColorMode === "hpi" ? "bg-indigo-600 text-white" : ""}`}
                      >
                        HPI YoY %
                      </button>
                    </div>
                  </div>
                  <div className="grid grid-cols-6 sm:grid-cols-9 md:grid-cols-11 gap-1.5">
                    {coverage.states?.map((s: any) => {
                      const hasTier1 = (s.county_counts?.[1] || 0) > 0;
                      const yoy = s.latest_yoy_hpi ?? 0;
                      const bg =
                        mapColorMode === "tier"
                          ? hasTier1
                            ? "bg-emerald-500 text-white border-emerald-600"
                            : "bg-sky-100 dark:bg-sky-900/40 text-sky-900 dark:text-sky-200 border-sky-300 dark:border-sky-700"
                          : yoy >= 7
                          ? "bg-emerald-600 text-white"
                          : yoy >= 5
                          ? "bg-emerald-400 text-white"
                          : "bg-sky-200 text-sky-900";
                      return (
                        <button
                          key={s.state_fips}
                          onClick={() => selectState(s)}
                          title={`${s.name} | Tier ${s.coverage_tier} | YoY HPI: ${yoy}%`}
                          className={`p-1.5 rounded border text-center text-xs font-semibold hover:ring-2 hover:ring-indigo-500 transition ${bg}`}
                        >
                          <div>{s.usps}</div>
                          <div className="text-[10px] opacity-80">{mapColorMode === "tier" ? (hasTier1 ? "T1" : `T${s.coverage_tier}`) : `${yoy}%`}</div>
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
              </div>
            </div>
          </div>
        )}

        {tab === "predict" && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            {/* Left: Prediction Form */}
            <div className="lg:col-span-5 bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4">
              <div className="flex justify-between items-center">
                <h2 className="font-bold flex items-center gap-2">
                  <Calculator className="w-5 h-5 text-indigo-600" /> House Price Prediction
                </h2>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setPredForm(DEFAULT_PRED_FORM)}
                    className="text-xs px-2 py-1 rounded border hover:bg-slate-100 dark:hover:bg-slate-800 flex items-center gap-1"
                  >
                    <RotateCcw className="w-3 h-3" /> Reset
                  </button>
                </div>
              </div>

              {/* Load from existing parcel */}
              <div className="flex gap-2">
                <input
                  value={loadParcelId}
                  onChange={e => setLoadParcelId(e.target.value)}
                  placeholder="Parcel ID (e.g. 53033-00001)"
                  className="flex-1 px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent text-xs"
                />
                <button
                  type="button"
                  onClick={prefillFromParcel}
                  className="px-2.5 py-1.5 rounded-lg border border-indigo-300 text-indigo-600 text-xs font-medium hover:bg-indigo-50"
                >
                  Load Parcel
                </button>
              </div>

              <form
                onSubmit={e => { e.preventDefault(); runPrediction(); }}
                className="space-y-3 text-sm"
              >
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-xs text-slate-500 block mb-1">State (All 50 + DC)</label>
                    <select
                      value={predStateFips}
                      onChange={e => handlePredStateChange(e.target.value)}
                      className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent text-xs"
                    >
                      {(coverage?.states || []).map((s: any) => (
                        <option key={s.state_fips} value={s.state_fips}>{s.name} ({s.usps})</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="text-xs text-slate-500 block mb-1">Tier 1 County (Sample Data)</label>
                    <select
                      value={predForm.county_fips}
                      onChange={e => setPredForm({ ...predForm, county_fips: e.target.value })}
                      className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent text-xs"
                    >
                      {predCounties.map((c: any) => (
                        <option key={c.county_fips} value={c.county_fips}>{c.name} ({c.county_fips})</option>
                      ))}
                    </select>
                  </div>
                </div>
                <div>
                  <label className="text-xs text-slate-500 block mb-1">Property Type</label>
                  <select
                    value={predForm.property_type}
                    onChange={e => setPredForm({ ...predForm, property_type: e.target.value })}
                    className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent text-xs"
                  >
                    <option value="SFR">Single Family (SFR)</option>
                    <option value="Townhome">Townhome</option>
                    <option value="Condo">Condo</option>
                    <option value="Multi-Family">Multi-Family</option>
                  </select>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-xs text-slate-500 block mb-1">Living Area (sqft)</label>
                    <input type="number" value={predForm.living_area_sqft} onChange={e => setPredForm({ ...predForm, living_area_sqft: e.target.value })} className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent text-xs" />
                  </div>
                  <div>
                    <label className="text-xs text-slate-500 block mb-1">Lot Size (sqft)</label>
                    <input type="number" value={predForm.lot_size_sqft} onChange={e => setPredForm({ ...predForm, lot_size_sqft: e.target.value })} className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent text-xs" />
                  </div>
                </div>

                <div className="grid grid-cols-3 gap-2">
                  <div>
                    <label className="text-xs text-slate-500 block mb-1">Year Built</label>
                    <input type="number" value={predForm.year_built} onChange={e => setPredForm({ ...predForm, year_built: e.target.value })} className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent text-xs" />
                  </div>
                  <div>
                    <label className="text-xs text-slate-500 block mb-1">Beds</label>
                    <input type="number" value={predForm.bedrooms} onChange={e => setPredForm({ ...predForm, bedrooms: e.target.value })} className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent text-xs" />
                  </div>
                  <div>
                    <label className="text-xs text-slate-500 block mb-1">Baths</label>
                    <input type="number" step="0.5" value={predForm.bathrooms} onChange={e => setPredForm({ ...predForm, bathrooms: e.target.value })} className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent text-xs" />
                  </div>
                </div>

                <div className="grid grid-cols-3 gap-2">
                  <div>
                    <label className="text-xs text-slate-500 block mb-1">Condition</label>
                    <select value={predForm.condition} onChange={e => setPredForm({ ...predForm, condition: e.target.value })} className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent text-xs">
                      <option>Fair</option><option>Average</option><option>Good</option><option>Excellent</option>
                    </select>
                  </div>
                  <div>
                    <label className="text-xs text-slate-500 block mb-1">Quality</label>
                    <select value={predForm.quality} onChange={e => setPredForm({ ...predForm, quality: e.target.value })} className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent text-xs">
                      <option>Fair</option><option>Average</option><option>Good</option><option>Luxury</option>
                    </select>
                  </div>
                  <div>
                    <label className="text-xs text-slate-500 block mb-1">Garage</label>
                    <input type="number" value={predForm.garage_spaces} onChange={e => setPredForm({ ...predForm, garage_spaces: e.target.value })} className="w-full px-2 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent text-xs" />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-xs text-slate-500 block mb-1">Valuation Date</label>
                    <input type="date" min="2021-01-01" max="2026-12-31" value={predForm.valuation_date} onChange={e => setPredForm({ ...predForm, valuation_date: e.target.value })} className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent text-xs" />
                  </div>
                  <div className="flex items-center gap-4 pt-5 text-xs">
                    <label className="flex items-center gap-1"><input type="checkbox" checked={predForm.has_basement} onChange={e => setPredForm({ ...predForm, has_basement: e.target.checked })} /> Basement</label>
                    <label className="flex items-center gap-1"><input type="checkbox" checked={predForm.has_pool} onChange={e => setPredForm({ ...predForm, has_pool: e.target.checked })} /> Pool</label>
                  </div>
                </div>

                <button
                  type="submit"
                  disabled={predLoading}
                  className="w-full py-2.5 rounded-lg bg-indigo-600 text-white font-semibold hover:bg-indigo-700 disabled:opacity-60 flex items-center justify-center gap-2"
                >
                  {predLoading && <Loader2 className="w-4 h-4 animate-spin" />}
                  {predLoading ? "Predicting..." : "Predict Price"}
                </button>
              </form>
            </div>

            {/* Right: Prediction Result & What-If */}
            <div className="lg:col-span-7 space-y-6">
              {!predResult && (
                <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-8 text-center text-slate-500 text-sm">
                  Configure property attributes on the left and click <strong>Predict Price</strong> to run the Sales Comparison, Cost, and LightGBM engines.
                </div>
              )}

              {predResult?.status === "insufficient_data" && (
                <div className="bg-amber-50 dark:bg-amber-950/30 border border-amber-300 rounded-xl p-6 space-y-2">
                  <div className="font-bold text-amber-800 dark:text-amber-300 flex items-center gap-2">
                    <AlertTriangle className="w-5 h-5" /> {predResult.message}
                  </div>
                  <p className="text-xs text-slate-500">{predResult.disclaimer}</p>
                </div>
              )}

              {predResult?.status === "ok" && (
                <>
                  <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-6 space-y-4">
                    <div className="flex flex-wrap justify-between items-start gap-4">
                      <div>
                        <span className="text-xs px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800">Sample Data • {predResult.county_name}</span>
                        <div className="text-3xl font-extrabold text-indigo-600 mt-2">
                          ${predResult.predicted_market_value?.toLocaleString()}
                        </div>
                        <div className="text-xs text-slate-500">
                          90% Interval: ${predResult.lower_bound?.toLocaleString()} – ${predResult.upper_bound?.toLocaleString()}
                        </div>
                        {basePredValue && predResult.predicted_market_value !== basePredValue && (
                          <div className="text-xs font-medium text-emerald-600 mt-1">
                            What-if delta: {(predResult.predicted_market_value - basePredValue) >= 0 ? "+" : ""}
                            ${(predResult.predicted_market_value - basePredValue).toLocaleString()}
                          </div>
                        )}
                      </div>
                      <div className="text-right space-y-2">
                        <span className={`inline-block text-xs px-2.5 py-1 rounded-full font-semibold ${GRADE_BADGE[predResult.confidence_grade]}`}>
                          Confidence Grade {predResult.confidence_grade}
                        </span>
                        <div className="flex gap-2 justify-end">
                          <button onClick={() => window.print()} className="text-xs px-2.5 py-1 rounded border flex items-center gap-1 hover:bg-slate-100">
                            <Printer className="w-3 h-3" /> PDF
                          </button>
                          <button
                            onClick={() => setSavedPreds(prev => [...prev.slice(-2), { ...predResult, living_area: predForm.living_area_sqft, beds: predForm.bedrooms }])}
                            className="text-xs px-2.5 py-1 rounded border flex items-center gap-1 hover:bg-slate-100"
                          >
                            <PlusCircle className="w-3 h-3" /> Save to Compare
                          </button>
                        </div>
                      </div>
                    </div>

                    {/* Benchmarks */}
                    <div className="grid grid-cols-2 gap-3 text-xs bg-slate-50 dark:bg-slate-800 p-3 rounded-lg">
                      <div>Compare to local median: <strong>${predResult.local_median_benchmark?.toLocaleString() || "N/A"}</strong></div>
                      <div>Compare to comps baseline: <strong>${predResult.baseline_comp_estimate?.toLocaleString() || "N/A"}</strong></div>
                    </div>

                    {/* What-if Sliders */}
                    <div className="border-t border-slate-200 dark:border-slate-800 pt-4 space-y-2">
                      <div className="text-xs font-semibold">Live What-If Sliders</div>
                      <div className="grid grid-cols-2 gap-4 text-xs">
                        <div>
                          <label>Living Area: {predForm.living_area_sqft} sqft</label>
                          <input
                            type="range" min="800" max="5500" step="100"
                            value={predForm.living_area_sqft}
                            onChange={e => {
                              const nf = { ...predForm, living_area_sqft: Number(e.target.value) };
                              setPredForm(nf);
                              runPrediction(nf, true);
                            }}
                            className="w-full"
                          />
                        </div>
                        <div>
                          <label>Bedrooms: {predForm.bedrooms}</label>
                          <input
                            type="range" min="1" max="6" step="1"
                            value={predForm.bedrooms}
                            onChange={e => {
                              const nf = { ...predForm, bedrooms: Number(e.target.value) };
                              setPredForm(nf);
                              runPrediction(nf, true);
                            }}
                            className="w-full"
                          />
                        </div>
                      </div>
                    </div>

                    {/* Method Contributions & Drivers */}
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
                      <div>
                        <h4 className="text-xs font-semibold mb-2">Method Contributions</h4>
                        <div className="space-y-1.5 text-xs">
                          {predResult.methods?.map((m: any) => (
                            <div key={m.method} className="flex justify-between p-2 rounded bg-slate-50 dark:bg-slate-800">
                              <span>{m.method} ({Math.round(m.normalized_weight * 100)}%)</span>
                              <strong>${m.estimate?.toLocaleString()}</strong>
                            </div>
                          ))}
                        </div>
                      </div>
                      <div>
                        <h4 className="text-xs font-semibold mb-2">Top Drivers (Approx. Impact)</h4>
                        <div className="space-y-1.5 text-xs">
                          {predResult.drivers?.map((d: any) => (
                            <div key={d.feature} className="flex justify-between p-2 rounded bg-slate-50 dark:bg-slate-800">
                              <span>{d.feature}</span>
                              <strong className={d.approx_dollar_impact >= 0 ? "text-emerald-600" : "text-rose-600"}>
                                {d.approx_dollar_impact >= 0 ? "+" : ""}${d.approx_dollar_impact?.toLocaleString()}
                              </strong>
                            </div>
                          ))}
                        </div>
                      </div>
                    </div>

                    <div className="text-xs text-slate-500 pt-2 border-t border-slate-200 dark:border-slate-800 space-y-1">
                      <div><strong>Tax Note:</strong> {predResult.tax_note}</div>
                      <div><strong>Disclaimer:</strong> {predResult.disclaimer}</div>
                    </div>
                  </div>

                  {savedPreds.length > 0 && (
                    <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5">
                      <h4 className="text-sm font-bold mb-3">Saved Predictions Comparison ({savedPreds.length}/3)</h4>
                      <div className="grid grid-cols-3 gap-3 text-xs">
                        {savedPreds.map((sp, i) => (
                          <div key={i} className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800">
                            <div className="font-bold text-indigo-600">${sp.predicted_market_value?.toLocaleString()}</div>
                            <div>{sp.living_area} sqft • {sp.beds} bd</div>
                            <div>Grade {sp.confidence_grade}</div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        )}

        {tab === "valuation" && (
          <ValuationReport
            valuation={valuation}
            selectedProp={selectedProp}
            loading={loading}
            onWhatIf={async (overrides) => {
              if (!selectedProp?.parcel) return;
              const r = await fetch(`${API_BASE}/predictions`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  county_fips: selectedProp.parcel.county_fips,
                  city: selectedProp.parcel.city,
                  zip_code: selectedProp.parcel.zip_code,
                  property_type: selectedProp.parcel.property_type,
                  lot_size_sqft: selectedProp.parcel.parcel_area_sqft,
                  year_built: selectedProp.building?.year_built || 2005,
                  ...overrides,
                }),
              });
              if (r.ok) setValuation(await r.json());
            }}
          />
        )}

        {tab === "matrix" && coverage && (
          <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-6">
            <h2 className="text-lg font-bold mb-4">National Coverage Matrix (50 States + DC)</h2>
            <div className="overflow-x-auto max-h-[600px]">
              <table className="w-full text-sm text-left">
                <thead className="text-xs text-slate-500 border-b border-slate-200 dark:border-slate-800 sticky top-0 bg-white dark:bg-slate-900">
                  <tr><th className="py-2 pr-4">State</th><th className="py-2 pr-4">FIPS</th><th className="py-2 pr-4">Tier</th><th className="py-2 pr-4">Counties</th><th className="py-2">Tier 1</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {coverage.states?.map((s: any) => (
                    <tr key={s.state_fips}>
                      <td className="py-2 pr-4 font-medium">{s.name} ({s.usps})</td>
                      <td className="py-2 pr-4">{s.state_fips}</td>
                      <td className="py-2 pr-4">Tier {s.coverage_tier}</td>
                      <td className="py-2 pr-4">{s.county_counts?.total}</td>
                      <td className="py-2 font-semibold text-emerald-600">{s.county_counts?.[1] || 0}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === "methodology" && (
          <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-6 space-y-3 text-sm">
            <h2 className="text-lg font-bold">Methodology, Fairness & Legal Policy</h2>
            <p><strong>Three Approaches:</strong> Sales Comparison, Cost Approach (regional schedule + vacant-land sales), and Benchmark-First ML (LightGBM + Conformal 90% intervals).</p>
            <p><strong>Flood & Hazard Policy:</strong> Flood information is a link-out for context only; no flood-based price adjustment is applied. Users should confirm flood status on the official FEMA map for the exact address.</p>
            <p><strong>Disclaimer:</strong> Analytical estimate, not a certified appraisal, lender appraisal, tax determination or legal opinion.</p>
          </div>
        )}
      </main>
    </div>
  );
}
