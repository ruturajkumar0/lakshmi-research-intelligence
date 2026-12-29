import { useMemo, useState } from "react";
import { BarChart3, Download, Info, Loader2 } from "lucide-react";
import { api } from "../api";
import type { BibliometricsData } from "../types";
import { EChartBox } from "./EChartBox";
import { Graph3D, type Graph3DEdge, type Graph3DNode } from "./Graph3D";

interface AnalyticsViewProps {
  dark: boolean;
}

export function AnalyticsView({ dark }: AnalyticsViewProps) {
  const [query, setQuery] = useState("CRISPR");
  const [yearFrom, setYearFrom] = useState("2018");
  const [yearTo, setYearTo] = useState("2025");
  const [data, setData] = useState<BibliometricsData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [networkMode, setNetworkMode] = useState<"keywords" | "authors">("keywords");

  const graph3d = useMemo(() => {
    if (!data) return { nodes: [] as Graph3DNode[], edges: [] as Graph3DEdge[] };
    if (networkMode === "keywords") {
      return {
        nodes: data.keyword_cooccurrence.nodes.map((n) => ({
          id: n.id,
          label: n.label,
          group: "keyword" as const,
          weight: n.weight * 10,
          meta: `${n.weight} occurrences`,
        })),
        edges: data.keyword_cooccurrence.edges,
      };
    }
    const authorNames = new Set<string>();
    data.collaboration_network.edges.forEach((e) => {
      authorNames.add(e.source);
      authorNames.add(e.target);
    });
    return {
      nodes: Array.from(authorNames).map((name) => ({
        id: name,
        label: name,
        group: "author" as const,
        weight: 20,
        meta: "Co-author in top-cited sample",
      })),
      edges: data.collaboration_network.edges,
    };
  }, [data, networkMode]);

  const runAnalysis = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await api.getBibliometrics(query, yearFrom, yearTo);
      setData(res);
    } catch (err: any) {
      setError(err.message || "Failed to compute bibliometrics");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex-1 min-w-[220px]">
            <label className="block text-xs font-medium text-slate-500">Research Topic / Query</label>
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="mt-1 w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
              placeholder="e.g. mRNA vaccine, CRISPR, immunotherapy"
            />
          </div>
          <div className="w-28">
            <label className="block text-xs font-medium text-slate-500">Year From</label>
            <input
              value={yearFrom}
              onChange={(e) => setYearFrom(e.target.value)}
              className="mt-1 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
          </div>
          <div className="w-28">
            <label className="block text-xs font-medium text-slate-500">Year To</label>
            <input
              value={yearTo}
              onChange={(e) => setYearTo(e.target.value)}
              className="mt-1 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
          </div>
          <button
            type="button"
            onClick={runAnalysis}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-xl bg-lri-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-lri-700 disabled:opacity-50"
          >
            {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <BarChart3 className="h-4 w-4" />}
            Run Bibliometrics
          </button>
          <a
            href={`/api/v1/analytics/export/vosviewer?q=${encodeURIComponent(query)}&year_from=${yearFrom}&year_to=${yearTo}`}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <Download className="h-4 w-4" />
            VOSviewer CSV
          </a>
        </div>
      </div>

      {error && <div className="rounded-xl bg-rose-50 p-4 text-sm text-rose-700">{error}</div>}

      {!data && !loading && (
        <div className="rounded-2xl border border-dashed border-slate-300 p-12 text-center text-sm text-slate-500 dark:border-slate-700">
          Enter a scholarly topic and click <strong>Run Bibliometrics</strong> to compute live scholarly publication trends, OA shares, country output, citation distributions, and keyword co-occurrence networks.
        </div>
      )}

      {data && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
              <div className="text-xs font-medium uppercase tracking-wider text-slate-500">Total Matching Works</div>
              <div className="mt-1 text-3xl font-bold text-slate-900 dark:text-white">
                {data.total_matching_works.toLocaleString()}
              </div>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
              <div className="text-xs font-medium uppercase tracking-wider text-slate-500">Top-Cited Sample Analyzed</div>
              <div className="mt-1 text-3xl font-bold text-lri-600">{data.sample_analyzed}</div>
            </div>
            <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
              <div className="text-xs font-medium uppercase tracking-wider text-slate-500">Keyword Network Edges</div>
              <div className="mt-1 text-3xl font-bold text-teal-600">{data.keyword_cooccurrence.edges.length}</div>
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
              <h3 className="mb-3 text-sm font-semibold">Annual Publication Output</h3>
              <EChartBox
                height={260}
                dark={dark}
                option={{
                  tooltip: { trigger: "axis" },
                  grid: { left: 55, right: 20, top: 15, bottom: 25 },
                  xAxis: { type: "category", data: data.annual_trends.map((d) => d.year) },
                  yAxis: { type: "value" },
                  series: [
                    {
                      type: "line",
                      smooth: true,
                      areaStyle: { opacity: 0.15 },
                      data: data.annual_trends.map((d) => d.count),
                      itemStyle: { color: "#1d63dc" },
                    },
                  ],
                }}
              />
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
              <h3 className="mb-3 text-sm font-semibold">Open Access Status Distribution</h3>
              <EChartBox
                height={260}
                dark={dark}
                option={{
                  tooltip: { trigger: "item" },
                  series: [
                    {
                      type: "pie",
                      radius: ["45%", "75%"],
                      data: data.oa_stats.map((s) => ({ name: s.status, value: s.count })),
                    },
                  ],
                }}
              />
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
              <h3 className="mb-3 text-sm font-semibold">Country-Wise Research Output (Top 15)</h3>
              <EChartBox
                height={280}
                dark={dark}
                option={{
                  tooltip: { trigger: "axis" },
                  grid: { left: 50, right: 20, top: 15, bottom: 25 },
                  xAxis: { type: "category", data: data.country_output.slice(0, 15).map((c) => c.country_code) },
                  yAxis: { type: "value" },
                  series: [
                    {
                      type: "bar",
                      data: data.country_output.slice(0, 15).map((c) => c.count),
                      itemStyle: { color: "#0d9488", borderRadius: [4, 4, 0, 0] },
                    },
                  ],
                }}
              />
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
              <h3 className="mb-3 text-sm font-semibold">Sample Citation Distribution</h3>
              <EChartBox
                height={280}
                dark={dark}
                option={{
                  tooltip: { trigger: "axis" },
                  grid: { left: 45, right: 20, top: 15, bottom: 25 },
                  xAxis: { type: "category", data: data.citation_distribution.map((b) => b.bucket) },
                  yAxis: { type: "value" },
                  series: [
                    {
                      type: "bar",
                      data: data.citation_distribution.map((b) => b.count),
                      itemStyle: { color: "#6366f1", borderRadius: [4, 4, 0, 0] },
                    },
                  ],
                }}
              />
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
              <h3 className="mb-3 text-sm font-semibold">Top Productive Authors (Sample)</h3>
              <ul className="space-y-2 text-xs">
                {data.top_authors.slice(0, 8).map((a) => (
                  <li key={a.name} className="flex justify-between border-b border-slate-100 pb-1.5 dark:border-slate-800">
                    <span className="font-medium truncate pr-2">{a.name}</span>
                    <span className="text-slate-500 shrink-0">{a.works}w · {a.citations.toLocaleString()}c</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
              <h3 className="mb-3 text-sm font-semibold">Top Institutions (Sample)</h3>
              <ul className="space-y-2 text-xs">
                {data.top_institutions.slice(0, 8).map((inst) => (
                  <li key={inst.name} className="flex justify-between border-b border-slate-100 pb-1.5 dark:border-slate-800">
                    <span className="font-medium truncate pr-2">{inst.name}</span>
                    <span className="text-slate-500 shrink-0">{inst.works}w · {inst.citations.toLocaleString()}c</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
              <h3 className="mb-3 text-sm font-semibold">Top Journals &amp; Sources (Sample)</h3>
              <ul className="space-y-2 text-xs">
                {data.top_sources.slice(0, 8).map((s) => (
                  <li key={s.name} className="flex justify-between border-b border-slate-100 pb-1.5 dark:border-slate-800">
                    <span className="font-medium truncate pr-2">{s.name}</span>
                    <span className="text-slate-500 shrink-0">{s.works}w · {s.citations.toLocaleString()}c</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-semibold">3D Scientific Knowledge &amp; Collaboration Graph</h3>
                <p className="text-xs text-slate-500">
                  Interactive 3D force-directed network of co-occurring keywords or co-authorship links from the analyzed corpus.
                </p>
              </div>
              <div className="flex gap-1.5">
                <button
                  type="button"
                  onClick={() => setNetworkMode("keywords")}
                  className={`rounded-lg px-3 py-1 text-xs font-medium ${
                    networkMode === "keywords" ? "bg-lri-600 text-white" : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                  }`}
                >
                  Keyword Co-occurrence
                </button>
                <button
                  type="button"
                  onClick={() => setNetworkMode("authors")}
                  className={`rounded-lg px-3 py-1 text-xs font-medium ${
                    networkMode === "authors" ? "bg-lri-600 text-white" : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                  }`}
                >
                  Author Collaboration
                </button>
              </div>
            </div>
            {graph3d.nodes.length > 0 ? (
              <Graph3D nodes={graph3d.nodes} edges={graph3d.edges} height={340} dark={dark} />
            ) : (
              <p className="text-xs text-slate-500 py-8 text-center">No network edges found in this sample.</p>
            )}
          </div>

          <div className="rounded-2xl border border-amber-200 bg-amber-50/70 p-4 text-xs text-amber-900 dark:border-amber-900/50 dark:bg-amber-950/30 dark:text-amber-200">
            <div className="flex items-center gap-1.5 font-semibold">
              <Info className="h-4 w-4" /> Methodological &amp; Bibliometric Limitations
            </div>
            <ul className="mt-1.5 list-disc space-y-1 pl-5">
              {data.limitations.map((lim, i) => (
                <li key={i}>{lim}</li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}
