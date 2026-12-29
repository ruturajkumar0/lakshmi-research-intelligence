import { useEffect, useMemo, useState } from "react";
import { ExternalLink, Loader2, X } from "lucide-react";
import { api } from "../api";
import type { Work } from "../types";
import { EChartBox } from "./EChartBox";
import type { Graph3DEdge, Graph3DNode } from "./Graph3D";
import { KnowledgeGraphPanel } from "./KnowledgeGraphPanel";

interface WorkDossierModalProps {
  workId: string | null;
  dark: boolean;
  onClose: () => void;
  onSelectWork: (workId: string) => void;
}

export function WorkDossierModal({ workId, dark, onClose, onSelectWork }: WorkDossierModalProps) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [work, setWork] = useState<Work | null>(null);
  const [citing, setCiting] = useState<Work[]>([]);
  const [citingTotal, setCitingTotal] = useState(0);

  useEffect(() => {
    if (!workId) return;
    let active = true;
    setLoading(true);
    setError("");
    api
      .getWorkDetail(workId)
      .then((res) => {
        if (!active) return;
        setWork(res.work);
        setCiting(res.citing_works || []);
        setCitingTotal(res.citing_total || 0);
      })
      .catch((err) => active && setError(err.message))
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [workId]);

  const citationSeries = [...(work?.counts_by_year || [])].sort((a, b) => a.year - b.year);

  const graphData = useMemo(() => {
    if (!work) return { nodes: [] as Graph3DNode[], edges: [] as Graph3DEdge[] };
    const nodes: Graph3DNode[] = [
      {
        id: work.id,
        label: work.title,
        group: "target",
        weight: work.cited_by_count,
        meta: `${work.publication_year || "n.d."} · ${work.cited_by_count.toLocaleString()} citations`,
      },
    ];
    const edges: Graph3DEdge[] = [];
    const seen = new Set<string>([work.id]);
    for (const cw of citing.slice(0, 10)) {
      if (!seen.has(cw.id)) {
        seen.add(cw.id);
        nodes.push({
          id: cw.id,
          label: cw.title,
          group: "citing",
          weight: cw.cited_by_count,
          meta: `Citing (${cw.publication_year || "n.d."}) · ${cw.cited_by_count.toLocaleString()} cit.`,
        });
      }
      edges.push({ source: cw.id, target: work.id });
    }
    for (const refId of (work.referenced_works || []).slice(0, 8)) {
      if (!seen.has(refId)) {
        seen.add(refId);
        nodes.push({
          id: refId,
          label: `Referenced Work ${refId}`,
          group: "reference",
          weight: 10,
          meta: "Outgoing Reference (click to inspect)",
        });
      }
      edges.push({ source: work.id, target: refId });
    }
    return { nodes, edges };
  }, [work, citing]);

  if (!workId) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
    >
      <div className="max-h-[90vh] w-full max-w-4xl overflow-y-auto rounded-2xl border border-slate-200 bg-white p-6 shadow-2xl dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-start justify-between gap-4 border-b border-slate-200 pb-4 dark:border-slate-800">
          <div>
            <span className="text-xs font-semibold uppercase tracking-wider text-lri-600 dark:text-blue-400">
              Scholarly Work Dossier · {workId}
            </span>
            <h2 className="mt-1 font-editorial text-2xl font-semibold text-slate-900 dark:text-white">
              {work?.title || "Loading work..."}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close dossier"
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {loading && (
          <div className="flex items-center justify-center py-16 text-slate-500">
            <Loader2 className="mr-2 h-5 w-5 animate-spin" /> Fetching live scholarly record &amp; citation graph...
          </div>
        )}

        {error && <div className="mt-4 rounded-lg bg-rose-50 p-4 text-sm text-rose-700">{error}</div>}

        {!loading && work && (
          <div className="mt-5 space-y-6">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
                <div className="text-xs text-slate-500">Year</div>
                <div className="mt-0.5 text-lg font-semibold">{work.publication_year || "N/A"}</div>
              </div>
              <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
                <div className="text-xs text-slate-500">Citations</div>
                <div className="mt-0.5 text-lg font-semibold">{work.cited_by_count.toLocaleString()}</div>
              </div>
              <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
                <div className="text-xs text-slate-500">References</div>
                <div className="mt-0.5 text-lg font-semibold">{work.referenced_works_count ?? 0}</div>
              </div>
              <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
                <div className="text-xs text-slate-500">Text Availability</div>
                <div className="mt-0.5 text-sm font-semibold text-lri-600 dark:text-blue-400">
                  {work.text_availability_label}
                </div>
              </div>
            </div>

            <div>
              <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-500">Abstract</h3>
              <p className="mt-2 rounded-xl bg-slate-50 p-4 text-sm leading-relaxed text-slate-700 dark:bg-slate-800/60 dark:text-slate-300">
                {work.abstract || "No abstract was provided by the upstream provider for this record."}
              </p>
            </div>

            {citationSeries.length > 0 && (
              <div>
                <h3 className="mb-2 text-sm font-semibold uppercase tracking-wider text-slate-500">
                  Annual Citation Trajectory
                </h3>
                <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-800">
                  <EChartBox
                    height={210}
                    dark={dark}
                    option={{
                      tooltip: { trigger: "axis" },
                      grid: { left: 45, right: 20, top: 15, bottom: 25 },
                      xAxis: { type: "category", data: citationSeries.map((c) => c.year) },
                      yAxis: { type: "value" },
                      series: [
                        {
                          type: "bar",
                          data: citationSeries.map((c) => c.cited_by_count),
                          itemStyle: { color: "#1d63dc", borderRadius: [4, 4, 0, 0] },
                        },
                      ],
                    }}
                  />
                </div>
              </div>
            )}

            {graphData.nodes.length > 1 && (
              <div>
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-500">
                    Citation Knowledge Graph (2D Default · Optional 3D)
                  </h3>
                  <div className="flex items-center gap-3 text-[11px] text-slate-500">
                    <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-lri-600" /> Target</span>
                    <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-teal-600" /> Citing</span>
                    <span className="inline-flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full bg-amber-500" /> Referenced</span>
                  </div>
                </div>
                <KnowledgeGraphPanel
                  nodes={graphData.nodes}
                  edges={graphData.edges}
                  height={280}
                  dark={dark}
                  onExpandNode={(id) => {
                    if (id !== work.id && id.startsWith("W")) onSelectWork(id);
                  }}
                  onInspectNode={(id) => {
                    if (id !== work.id && id.startsWith("W")) onSelectWork(id);
                  }}
                />
              </div>
            )}

            <div>
              <h3 className="text-sm font-semibold uppercase tracking-wider text-slate-500">
                Top Citing Works ({citingTotal.toLocaleString()} total)
              </h3>
              <div className="mt-2 space-y-2">
                {citing.length === 0 ? (
                  <p className="text-xs text-slate-500">No citing works retrieved.</p>
                ) : (
                  citing.slice(0, 6).map((cw) => (
                    <div
                      key={cw.id}
                      className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 px-3 py-2 text-sm dark:border-slate-800"
                    >
                      <button
                        type="button"
                        onClick={() => onSelectWork(cw.id)}
                        className="text-left font-medium hover:text-lri-600 dark:hover:text-blue-400"
                      >
                        {cw.title}
                      </button>
                      <span className="shrink-0 text-xs text-slate-500">
                        {cw.publication_year} · {cw.cited_by_count} cit.
                      </span>
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3 border-t border-slate-200 pt-4 text-xs dark:border-slate-800">
              {work.doi_url && (
                <a href={work.doi_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-lri-600 hover:underline">
                  DOI: {work.doi} <ExternalLink className="h-3 w-3" />
                </a>
              )}
              {work.oa_url && (
                <a href={work.oa_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-emerald-600 hover:underline">
                  Open Access URL <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
