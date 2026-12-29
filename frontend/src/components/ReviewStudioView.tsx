import { useEffect, useState } from "react";
import { Check, ClipboardList, Download, Loader2, Plus, X } from "lucide-react";
import { api } from "../api";
import type { PrismaCounts, ReviewRecord, User } from "../types";

interface ReviewStudioViewProps {
  user: User | null;
  onRequireAuth: () => void;
}

export function ReviewStudioView({ user, onRequireAuth }: ReviewStudioViewProps) {
  const [projects, setProjects] = useState<any[]>([]);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [projectDetail, setProjectDetail] = useState<{ project: any; prisma: PrismaCounts; records: ReviewRecord[] } | null>(null);
  const [title, setTitle] = useState("");
  const [question, setQuestion] = useState("");
  const [importQuery, setImportQuery] = useState("CAR-T solid tumors");
  const [stageFilter, setStageFilter] = useState<string>("all");
  const [loading, setLoading] = useState(false);

  const loadProjects = async () => {
    if (!user) return;
    const res = await api.listReviews();
    setProjects(res.results);
    if (res.results.length > 0 && !activeId) {
      setActiveId(res.results[0].id);
    }
  };

  useEffect(() => {
    loadProjects();
  }, [user]);

  useEffect(() => {
    if (!activeId || !user) return;
    api.getReview(activeId).then(setProjectDetail);
  }, [activeId, user]);

  if (!user) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center dark:border-slate-800 dark:bg-slate-900">
        <ClipboardList className="mx-auto h-10 w-10 text-lri-600" />
        <h3 className="mt-3 font-editorial text-xl font-semibold">Systematic Review Studio</h3>
        <p className="mt-1 text-sm text-slate-500">
          Sign in to manage PICO protocols, import multi-database searches, deduplicate DOIs, screen records, and track PRISMA 2020 counts.
        </p>
        <button
          type="button"
          onClick={onRequireAuth}
          className="mt-4 rounded-xl bg-lri-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-lri-700"
        >
          Sign In to Continue
        </button>
      </div>
    );
  }

  const createProject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !question.trim()) return;
    const res = await api.createReview({ title, research_question: question });
    setTitle("");
    setQuestion("");
    await loadProjects();
    setActiveId(res.id);
  };

  const runImport = async () => {
    if (!activeId) return;
    setLoading(true);
    try {
      await api.importReviewRecords(activeId, importQuery, ["openalex", "europepmc", "crossref"]);
      const updated = await api.getReview(activeId);
      setProjectDetail(updated);
    } finally {
      setLoading(false);
    }
  };

  const handleScreen = async (rec: ReviewRecord, decision: "include" | "exclude") => {
    const stage = rec.stage === "full_text" ? "full_text" : "title_abstract";
    await api.screenRecord(rec.id, stage, decision, decision === "exclude" ? "Did not meet criteria" : "");
    if (activeId) {
      const updated = await api.getReview(activeId);
      setProjectDetail(updated);
    }
  };

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-4 space-y-4">
          <form onSubmit={createProject} className="rounded-2xl border border-slate-200 bg-white p-4 space-y-3 dark:border-slate-800 dark:bg-slate-900">
            <h3 className="text-sm font-semibold">New Systematic Review</h3>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Review title..."
              className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
            <textarea
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="PICO research question..."
              rows={2}
              className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
            <button
              type="submit"
              className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-lri-600 py-2 text-xs font-medium text-white hover:bg-lri-700"
            >
              <Plus className="h-4 w-4" /> Create Review Protocol
            </button>
          </form>

          <div className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
            <h3 className="mb-2 text-sm font-semibold">Your Review Projects ({projects.length})</h3>
            <div className="space-y-2">
              {projects.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => setActiveId(p.id)}
                  className={`w-full rounded-xl border p-3 text-left text-xs transition ${
                    activeId === p.id
                      ? "border-lri-600 bg-lri-50/50 dark:bg-lri-900/20"
                      : "border-slate-200 dark:border-slate-800"
                  }`}
                >
                  <div className="font-semibold text-sm">{p.title}</div>
                  <div className="mt-1 text-slate-500">{p.record_count} records</div>
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="lg:col-span-8 space-y-5">
          {projectDetail ? (
            <>
              <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <h2 className="font-editorial text-xl font-semibold">{projectDetail.project.title}</h2>
                    <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{projectDetail.project.research_question}</p>
                  </div>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => api.downloadWithAuth(`/api/v1/reviews/projects/${projectDetail.project.id}/export/csv`, `lri_review_${projectDetail.project.id}.csv`)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                    >
                      <Download className="h-3.5 w-3.5" /> CSV
                    </button>
                    <button
                      type="button"
                      onClick={() => api.downloadWithAuth(`/api/v1/reviews/projects/${projectDetail.project.id}/export/ris`, `lri_review_${projectDetail.project.id}.ris`)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                    >
                      <Download className="h-3.5 w-3.5" /> RIS
                    </button>
                  </div>
                </div>

                <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-6 text-center">
                  {[
                    ["Identified", projectDetail.prisma.identified],
                    ["Duplicates", projectDetail.prisma.duplicates_removed],
                    ["Screened", projectDetail.prisma.screened_title_abstract],
                    ["Excluded", projectDetail.prisma.excluded_title_abstract],
                    ["Full-Text", projectDetail.prisma.full_text_assessed],
                    ["Included", projectDetail.prisma.included_final],
                  ].map(([lbl, val]) => (
                    <div key={String(lbl)} className="rounded-xl bg-slate-50 p-2.5 dark:bg-slate-800">
                      <div className="text-[11px] text-slate-500">{lbl}</div>
                      <div className="text-lg font-bold">{val}</div>
                    </div>
                  ))}
                </div>
                <p className="mt-2 text-[11px] text-slate-500">{projectDetail.prisma.disclaimer}</p>
              </div>

              <div className="flex gap-2 rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                <input
                  value={importQuery}
                  onChange={(e) => setImportQuery(e.target.value)}
                  placeholder="Multi-DB import query (LRI Core + Europe PMC + Crossref)..."
                  className="flex-1 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
                />
                <button
                  type="button"
                  onClick={runImport}
                  disabled={loading}
                  className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-lri-600 dark:bg-lri-600"
                >
                  {loading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                  Import &amp; Deduplicate
                </button>
              </div>

              <div className="flex flex-wrap gap-1.5 text-xs">
                {["all", "title_abstract", "full_text", "included", "excluded"].map((st) => (
                  <button
                    key={st}
                    type="button"
                    onClick={() => setStageFilter(st)}
                    className={`rounded-lg px-3 py-1 font-medium capitalize ${
                      stageFilter === st
                        ? "bg-lri-600 text-white"
                        : "bg-white border border-slate-200 text-slate-600 dark:bg-slate-900 dark:border-slate-800 dark:text-slate-300"
                    }`}
                  >
                    {st.replace("_", " ")}
                  </button>
                ))}
              </div>

              <div className="space-y-3">
                {projectDetail.records
                  .filter((r) => !r.is_duplicate && (stageFilter === "all" || r.stage === stageFilter))
                  .map((rec) => (
                    <div
                      key={rec.id}
                      className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                        <span className="rounded bg-slate-100 px-2 py-0.5 uppercase dark:bg-slate-800">
                          {rec.source_provider === "openalex" ? "LRI CORE" : rec.source_provider} · {rec.stage.replace("_", " ")} · {rec.final_decision}
                        </span>
                        {rec.doi && <span className="font-mono text-slate-500">{rec.doi}</span>}
                      </div>
                      <h4 className="mt-2 font-semibold text-sm">{rec.title}</h4>
                      {rec.abstract && <p className="mt-1 line-clamp-2 text-xs text-slate-600 dark:text-slate-400">{rec.abstract}</p>}
                      <div className="mt-3 flex gap-2">
                        <button
                          type="button"
                          onClick={() => handleScreen(rec, "include")}
                          className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1 text-xs font-medium text-white hover:bg-emerald-700"
                        >
                          <Check className="h-3.5 w-3.5" /> Include
                        </button>
                        <button
                          type="button"
                          onClick={() => handleScreen(rec, "exclude")}
                          className="inline-flex items-center gap-1 rounded-lg bg-rose-600 px-3 py-1 text-xs font-medium text-white hover:bg-rose-700"
                        >
                          <X className="h-3.5 w-3.5" /> Exclude
                        </button>
                      </div>
                    </div>
                  ))}
              </div>
            </>
          ) : (
            <div className="rounded-2xl border border-dashed border-slate-300 p-12 text-center text-sm text-slate-500 dark:border-slate-700">
              Create or select a review project to begin screening.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
