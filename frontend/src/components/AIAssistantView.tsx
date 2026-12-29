import { useState } from "react";
import { AlertTriangle, CheckCircle2, ExternalLink, Loader2, Sparkles } from "lucide-react";
import { api } from "../api";
import type { AIResponse } from "../types";

interface AIAssistantViewProps {
  onInspectWork: (workId: string) => void;
}

export function AIAssistantView({ onInspectWork }: AIAssistantViewProps) {
  const [question, setQuestion] = useState("What are the key trends in mRNA lipid nanoparticle delivery since 2021?");
  const [mode, setMode] = useState<"qa" | "trends" | "gaps" | "topics">("qa");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<AIResponse | null>(null);

  const ask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    setLoading(true);
    setError("");
    try {
      const res = await api.askAI(question, mode);
      setResult(res);
    } catch (err: any) {
      setError(err.message || "AI request failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <form onSubmit={ask} className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap gap-2 mb-3">
          {(
            [
              ["qa", "Citation-Backed Q&A"],
              ["trends", "Trend Identification"],
              ["gaps", "Research Gap Exploration"],
              ["topics", "Topic Discovery"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setMode(id)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                mode === id
                  ? "bg-lri-600 text-white"
                  : "bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="flex flex-col gap-3 sm:flex-row">
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask a natural-language scholarly question (e.g. 'Find open access CRISPR papers from 2022 to 2025')..."
            className="flex-1 rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-800"
          />
          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-lri-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-lri-700 disabled:opacity-50"
          >
            {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
            Synthesize Evidence
          </button>
        </div>
      </form>

      {error && <div className="rounded-xl bg-rose-50 p-4 text-sm text-rose-700">{error}</div>}

      {result && (
        <div className="space-y-5">
          <div className="rounded-2xl border border-emerald-200 bg-emerald-50/50 p-5 dark:border-emerald-900/50 dark:bg-emerald-950/20">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-emerald-700 dark:text-emerald-400">
              <CheckCircle2 className="h-4 w-4" /> Verified Upstream Metadata &amp; Query Translation
            </div>
            <div className="mt-2 text-xs font-mono text-slate-600 dark:text-slate-300">
              Extracted terms: <strong>{result.parsed_query.extracted_search_terms}</strong> · Filters:{" "}
              {JSON.stringify(result.parsed_query.inferred_filters)}
            </div>
            <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-slate-700 dark:text-slate-200">
              {result.verified_metadata.verified_facts.map((f, i) => (
                <li key={i}>{f}</li>
              ))}
            </ul>
          </div>

          <div className="rounded-2xl border border-lri-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-lri-600 dark:text-blue-400">
                <Sparkles className="h-4 w-4" /> Generated Interpretation ({result.synthesis_engine})
              </div>
            </div>
            <p className="mt-3 text-sm leading-relaxed text-slate-800 dark:text-slate-200">{result.ai_interpretation}</p>
            <div className="mt-3 flex items-center gap-1.5 text-xs text-amber-700 dark:text-amber-300">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
              {result.epistemic_notice}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <h3 className="text-sm font-semibold">Traceable Cited Works ({result.cited_works.length})</h3>
            <div className="mt-3 space-y-2.5">
              {result.cited_works.map((w) => (
                <div
                  key={w.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 p-3 text-sm dark:border-slate-800"
                >
                  <div>
                    <button
                      type="button"
                      onClick={() => onInspectWork(w.id)}
                      className="text-left font-medium hover:text-lri-600 dark:hover:text-blue-400"
                    >
                      {w.title}
                    </button>
                    <div className="text-xs text-slate-500">
                      {w.id} · {w.year || "n.d."} · {w.source || "Unknown source"} · {w.cited_by_count.toLocaleString()} citations
                    </div>
                  </div>
                  {w.doi_url && (
                    <a href={w.doi_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs text-lri-600 hover:underline">
                      DOI <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
