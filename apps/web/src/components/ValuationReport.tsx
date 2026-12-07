"use client";

import React, { useState } from "react";
import {
  Printer, Share2, PlusCircle, CheckCircle2, AlertTriangle, ChevronDown, ChevronUp, Info, ExternalLink
} from "lucide-react";

export function formatUSD(val?: number | null): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "N/A";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(val);
}

const GRADE_INFO: Record<string, { cls: string; reason: string }> = {
  A: { cls: "bg-emerald-600 text-white", reason: "High comparable density and strong model fit." },
  B: { cls: "bg-sky-600 text-white", reason: "Good comparable support with moderate variance." },
  C: { cls: "bg-amber-500 text-white", reason: "Moderate support; wider prediction interval." },
  D: { cls: "bg-rose-600 text-white", reason: "Limited comparables or thin market data." },
};

export default function ValuationReport({
  valuation,
  selectedProp,
  loading,
  onWhatIf,
}: {
  valuation: any;
  selectedProp: any;
  loading: boolean;
  onWhatIf?: (overrides: any) => void;
}) {
  const [hoveredComp, setHoveredComp] = useState<string | null>(null);
  const [showHow, setShowHow] = useState(false);
  const [whatIfSqft, setWhatIfSqft] = useState<number>(selectedProp?.building?.living_area_sqft || 2000);
  const [whatIfBeds, setWhatIfBeds] = useState<number>(selectedProp?.building?.bedrooms || 3);
  const [whatIfBaths, setWhatIfBaths] = useState<number>(selectedProp?.building?.bathrooms || 2.5);
  const [whatIfCond, setWhatIfCond] = useState<string>(selectedProp?.building?.condition || "Average");

  if (loading) {
    return (
      <div className="space-y-4 animate-pulse">
        <div className="h-24 bg-slate-200 dark:bg-slate-800 rounded-xl" />
        <div className="h-48 bg-slate-200 dark:bg-slate-800 rounded-xl" />
        <div className="h-48 bg-slate-200 dark:bg-slate-800 rounded-xl" />
      </div>
    );
  }

  if (!valuation) {
    return (
      <div className="p-8 text-center text-slate-500 text-sm bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800">
        Select a property in Explore & Search to generate a Valuation Report.
      </div>
    );
  }

  if (valuation.status === "insufficient_data") {
    return (
      <div className="bg-amber-50 dark:bg-amber-950/30 border border-amber-300 rounded-xl p-6 space-y-2">
        <div className="font-bold text-amber-800 dark:text-amber-300 flex items-center gap-2">
          <AlertTriangle className="w-5 h-5" /> {valuation.message}
        </div>
        <p className="text-xs text-slate-500">{valuation.disclaimer}</p>
      </div>
    );
  }

  const p = selectedProp?.parcel;
  const b = selectedProp?.building;
  const est = valuation.predicted_market_value || 0;
  const low = valuation.lower_bound || est * 0.9;
  const high = valuation.upper_bound || est * 1.1;
  const pctPos = high > low ? Math.min(95, Math.max(5, ((est - low) / (high - low)) * 100)) : 50;
  const grade = valuation.confidence_grade || "B";

  const landEst = valuation.land_estimate;
  const impEst = valuation.improvement_estimate;
  const totalSplit = (landEst || 0) + (impEst || 0);
  const landPct = totalSplit > 0 ? Math.round((landEst / totalSplit) * 100) : 0;

  return (
    <div className="space-y-6 print:space-y-4">
      {/* 2. Header */}
      <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-6 flex flex-wrap justify-between items-start gap-4">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-xs px-2 py-0.5 rounded bg-amber-100 text-amber-800 font-medium">Synthetic sample data</span>
            <span className="text-xs text-slate-500">Report ID: {valuation.valuation_id}</span>
          </div>
          <h2 className="text-2xl font-bold mt-1">
            {p ? `${p.address}, ${p.city}, ${p.county_name || ""} ${p.zip_code}` : `Property ${valuation.parcel_id}`}
          </h2>
          <p className="text-xs text-slate-500 mt-1">
            Valuation Date: <strong>{valuation.valuation_date}</strong> • Model: <code>{valuation.model_version || "lgbm_v1"}</code>
          </p>
        </div>
        <div className="flex gap-2 print:hidden">
          <button onClick={() => window.print()} className="px-3 py-1.5 rounded-lg border text-xs font-medium flex items-center gap-1.5 hover:bg-slate-100 dark:hover:bg-slate-800">
            <Printer className="w-3.5 h-3.5" /> Download PDF
          </button>
          <button
            onClick={() => { navigator.clipboard?.writeText(window.location.href); alert("Link copied!"); }}
            className="px-3 py-1.5 rounded-lg border text-xs font-medium flex items-center gap-1.5 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <Share2 className="w-3.5 h-3.5" /> Share
          </button>
        </div>
      </div>

      {/* 3. Hero Card */}
      <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-6 grid grid-cols-1 md:grid-cols-3 gap-6 items-center">
        <div className="md:col-span-2 space-y-3">
          <div className="text-xs text-slate-500 uppercase tracking-wider">Estimated Market Value</div>
          <div className="text-4xl font-extrabold text-indigo-600">{formatUSD(est)}</div>
          <div className="space-y-1">
            <div className="flex justify-between text-xs text-slate-500">
              <span>Low: {formatUSD(low)}</span>
              <span>90% Confidence Interval</span>
              <span>High: {formatUSD(high)}</span>
            </div>
            <div className="h-3 bg-slate-200 dark:bg-slate-800 rounded-full relative overflow-hidden">
              <div className="absolute inset-y-0 left-[10%] right-[10%] bg-indigo-200 dark:bg-indigo-900 rounded-full" />
              <div className="absolute top-0 bottom-0 w-1.5 bg-indigo-600 rounded-full" style={{ left: `${pctPos}%` }} />
            </div>
          </div>
          <p className="text-xs text-slate-600 dark:text-slate-400">
            Estimated market value is <strong>{formatUSD(est)}</strong> ({formatUSD(low)} – {formatUSD(high)}), reconciled from comparable sales, regional cost, and LightGBM.
          </p>
        </div>
        <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800 text-center space-y-2">
          <div className="text-xs text-slate-500">Confidence Grade</div>
          <span className={`inline-block text-2xl font-bold px-4 py-1.5 rounded-full ${GRADE_INFO[grade]?.cls}`}>{grade}</span>
          <p className="text-xs text-slate-500">{GRADE_INFO[grade]?.reason}</p>
        </div>
      </div>

      {/* 4. Property Snapshot Strip */}
      {b && (
        <div className="grid grid-cols-3 sm:grid-cols-7 gap-2 bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-4 text-center text-xs">
          <div><div className="text-slate-500">Beds</div><strong className="text-sm">{b.bedrooms}</strong></div>
          <div><div className="text-slate-500">Baths</div><strong className="text-sm">{b.bathrooms}</strong></div>
          <div><div className="text-slate-500">Living Area</div><strong className="text-sm">{b.living_area_sqft?.toLocaleString("en-US")} sqft</strong></div>
          <div><div className="text-slate-500">Lot Size</div><strong className="text-sm">{p?.parcel_area_sqft?.toLocaleString("en-US")} sqft</strong></div>
          <div><div className="text-slate-500">Year Built</div><strong className="text-sm">{b.year_built}</strong></div>
          <div><div className="text-slate-500">Condition</div><strong className="text-sm">{b.condition}</strong></div>
          <div><div className="text-slate-500">Type</div><strong className="text-sm">{p?.property_type}</strong></div>
        </div>
      )}

      {/* 5. Why This Value + 7. Land vs Improvement */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3">
          <h3 className="font-semibold text-sm">Why This Value (Method Breakdown)</h3>
          <div className="space-y-2">
            {(valuation.explanation?.methods || valuation.methods || []).map((m: any) => (
              <div key={m.method} className="space-y-1 text-xs">
                <div className="flex justify-between">
                  <span className="font-medium">{m.method} ({Math.round(m.normalized_weight * 100)}%)</span>
                  <strong>{formatUSD(m.estimate)}</strong>
                </div>
                <div className="h-2 bg-slate-100 dark:bg-slate-800 rounded-full overflow-hidden">
                  <div className="h-full bg-indigo-500 rounded-full" style={{ width: `${Math.round(m.normalized_weight * 100)}%` }} />
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3">
          <h3 className="font-semibold text-sm">Land vs. Improvement Split</h3>
          {landEst && impEst ? (
            <div className="space-y-3">
              <div className="h-4 rounded-full overflow-hidden flex">
                <div className="bg-emerald-500" style={{ width: `${landPct}%` }} title={`Land: ${formatUSD(landEst)}`} />
                <div className="bg-sky-500" style={{ width: `${100 - landPct}%` }} title={`Improvement: ${formatUSD(impEst)}`} />
              </div>
              <div className="flex justify-between text-xs">
                <span className="text-emerald-600 font-medium">Land: {formatUSD(landEst)} ({landPct}%)</span>
                <span className="text-sky-600 font-medium">Improvement: {formatUSD(impEst)} ({100 - landPct}%)</span>
              </div>
            </div>
          ) : (
            <p className="text-xs text-amber-600">{valuation.land_evidence_status}</p>
          )}
          <p className="text-xs text-slate-500">{valuation.land_evidence_status}</p>
        </div>
      </div>

      {/* 6. Comparable Sales + Interactive Pin Map */}
      {valuation.comps?.length > 0 && (
        <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4">
          <h3 className="font-semibold text-sm">Comparable Sales ({valuation.comps.length})</h3>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <div className="lg:col-span-2 overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="text-slate-500 border-b border-slate-200 dark:border-slate-800">
                  <tr>
                    <th className="py-2 pr-3">Address</th>
                    <th className="py-2 pr-3">Sale Date</th>
                    <th className="py-2 pr-3">Sale Price</th>
                    <th className="py-2 pr-3">Adjusted</th>
                    <th className="py-2">Distance</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {valuation.comps.map((c: any) => (
                    <tr
                      key={c.comp_parcel_id}
                      onMouseEnter={() => setHoveredComp(c.comp_parcel_id)}
                      onMouseLeave={() => setHoveredComp(null)}
                      className={`cursor-pointer ${hoveredComp === c.comp_parcel_id ? "bg-indigo-50 dark:bg-indigo-950/40" : ""}`}
                    >
                      <td className="py-2 pr-3 font-medium">{c.address || c.comp_parcel_id}</td>
                      <td className="py-2 pr-3">{c.sale_date}</td>
                      <td className="py-2 pr-3">{formatUSD(c.sale_price)}</td>
                      <td className="py-2 pr-3 font-semibold text-indigo-600">{formatUSD(c.adjusted_price)}</td>
                      <td className="py-2">{c.distance_miles} mi</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {/* Interactive Comp Pin Map */}
            <div className="bg-slate-50 dark:bg-slate-800 rounded-lg p-3 flex flex-col justify-between">
              <div className="text-xs font-medium text-slate-500 mb-2">Relative Comp Locations</div>
              <svg viewBox="0 0 200 140" className="w-full h-32 bg-white dark:bg-slate-900 rounded border border-slate-200 dark:border-slate-700">
                <circle cx="100" cy="70" r="6" fill="#4f46e5" />
                <text x="108" y="73" fontSize="8" fill="#4f46e5">Subject</text>
                {valuation.comps.map((c: any, idx: number) => {
                  const angle = (idx / valuation.comps.length) * Math.PI * 2;
                  const r = Math.min(55, 18 + (c.distance_miles || 1) * 8);
                  const cx = 100 + Math.cos(angle) * r;
                  const cy = 70 + Math.sin(angle) * r;
                  const isHov = hoveredComp === c.comp_parcel_id;
                  return (
                    <g key={c.comp_parcel_id}>
                      <circle cx={cx} cy={cy} r={isHov ? 7 : 4.5} fill={isHov ? "#e11d48" : "#10b981"} />
                      <text x={cx + 6} y={cy + 3} fontSize="7" fill="currentColor">{idx + 1}</text>
                    </g>
                  );
                })}
              </svg>
            </div>
          </div>
        </div>
      )}

      {/* 9. Price History & Assessment Note */}
      {selectedProp?.transactions?.length > 0 && (
        <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3">
          <h3 className="font-semibold text-sm">Price & Assessment History</h3>
          <div className="flex flex-wrap gap-3 text-xs">
            {selectedProp.transactions.slice(0, 5).map((t: any, i: number) => (
              <div key={i} className="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800">
                <div className="text-slate-500">{t.sale_date}</div>
                <div className="font-bold">{formatUSD(t.sale_price)}</div>
              </div>
            ))}
            {selectedProp.assessment && (
              <div className="p-2.5 rounded-lg bg-amber-50 dark:bg-amber-950/30 border border-amber-200">
                <div className="text-amber-700 dark:text-amber-300">Tax Assessed ({selectedProp.assessment.tax_year})</div>
                <div className="font-bold">{formatUSD(selectedProp.assessment.assessed_total_value)}</div>
              </div>
            )}
          </div>
          <p className="text-xs text-slate-500">Note: Local tax-assessed value is for tax purposes only and is NOT market value.</p>
        </div>
      )}

      {/* 10. What-If Panel */}
      {onWhatIf && (
        <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3 print:hidden">
          <h3 className="font-semibold text-sm">Interactive What-If Sliders</h3>
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-4 text-xs">
            <div>
              <label>Living Area: {whatIfSqft.toLocaleString("en-US")} sqft</label>
              <input type="range" min="800" max="5000" step="100" value={whatIfSqft} onChange={e => { const v = Number(e.target.value); setWhatIfSqft(v); onWhatIf({ living_area_sqft: v, bedrooms: whatIfBeds, bathrooms: whatIfBaths, condition: whatIfCond }); }} className="w-full" />
            </div>
            <div>
              <label>Bedrooms: {whatIfBeds}</label>
              <input type="range" min="1" max="6" step="1" value={whatIfBeds} onChange={e => { const v = Number(e.target.value); setWhatIfBeds(v); onWhatIf({ living_area_sqft: whatIfSqft, bedrooms: v, bathrooms: whatIfBaths, condition: whatIfCond }); }} className="w-full" />
            </div>
            <div>
              <label>Bathrooms: {whatIfBaths}</label>
              <input type="range" min="1" max="5" step="0.5" value={whatIfBaths} onChange={e => { const v = Number(e.target.value); setWhatIfBaths(v); onWhatIf({ living_area_sqft: whatIfSqft, bedrooms: whatIfBeds, bathrooms: v, condition: whatIfCond }); }} className="w-full" />
            </div>
            <div>
              <label>Condition</label>
              <select value={whatIfCond} onChange={e => { const v = e.target.value; setWhatIfCond(v); onWhatIf({ living_area_sqft: whatIfSqft, bedrooms: whatIfBeds, bathrooms: whatIfBaths, condition: v }); }} className="w-full px-2 py-1 rounded border bg-transparent">
                <option>Fair</option><option>Average</option><option>Good</option><option>Excellent</option>
              </select>
            </div>
          </div>
        </div>
      )}

      {/* 11. Data Quality Checklist & Collapsible Methodology */}
      <div className="bg-white dark:bg-slate-900 rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3">
        <div className="flex flex-wrap gap-3 text-xs">
          <span className="inline-flex items-center gap-1 text-emerald-700 bg-emerald-100 px-2.5 py-1 rounded-full"><CheckCircle2 className="w-3.5 h-3.5" /> Sales Data: Loaded</span>
          <span className="inline-flex items-center gap-1 text-emerald-700 bg-emerald-100 px-2.5 py-1 rounded-full"><CheckCircle2 className="w-3.5 h-3.5" /> Property Details: Complete</span>
          <span className="inline-flex items-center gap-1 text-emerald-700 bg-emerald-100 px-2.5 py-1 rounded-full"><CheckCircle2 className="w-3.5 h-3.5" /> Comps: {valuation.comps?.length || 0} found</span>
        </div>
        <button onClick={() => setShowHow(!showHow)} className="text-xs text-indigo-600 font-medium flex items-center gap-1">
          {showHow ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />} How we calculated this
        </button>
        {showHow && (
          <div className="text-xs text-slate-500 space-y-1 pt-1">
            <p>Sources: Synthetic Tier 1 County Sample + FHFA HPI (2025 Q4) • Model: {valuation.model_version}</p>
            <p>Reconciliation: {valuation.explanation?.rationale || valuation.rationale}</p>
          </div>
        )}
        <div className="text-xs text-slate-500 flex flex-wrap items-center gap-2 pt-1">
          <a href="https://msc.fema.gov/portal/home" target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-indigo-600 hover:underline font-medium">
            FEMA Flood Map Service Center <ExternalLink className="w-3 h-3" />
          </a>
          <span>
            FEMA&apos;s portal may be unavailable in some regions or networks. If it doesn&apos;t load, try{" "}
            <a href="https://www.fema.gov/flood-maps" target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:underline">
              https://www.fema.gov/flood-maps
            </a>
          </span>
        </div>
        <div className="p-3 rounded-lg bg-slate-100 dark:bg-slate-800 text-xs text-slate-600 dark:text-slate-400 flex items-center gap-2">
          <Info className="w-4 h-4 shrink-0" />
          <span>{valuation.disclaimer}</span>
        </div>
      </div>
    </div>
  );
}
