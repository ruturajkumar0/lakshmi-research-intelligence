import { Bookmark, ExternalLink, FileText, Network, Sparkles } from "lucide-react";
import type { Work } from "../types";

interface WorkCardProps {
  work: Work;
  onInspect: (workId: string) => void;
  onSave?: (work: Work) => void;
  onFindSimilar?: (work: Work) => void;
  saved?: boolean;
}

function HighlightedSnippet({ text, terms }: { text: string; terms?: string[] }) {
  if (!terms || terms.length === 0) return <>{text}</>;
  const escaped = terms.filter((t) => t.length >= 2).map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  if (escaped.length === 0) return <>{text}</>;
  const regex = new RegExp(`(${escaped.join("|")})`, "gi");
  const parts = text.split(regex);
  return (
    <>
      {parts.map((part, idx) =>
        idx % 2 === 1 ? (
          <mark key={idx} className="rounded bg-amber-200/70 px-0.5 text-slate-900 dark:bg-amber-500/30 dark:text-amber-200">
            {part}
          </mark>
        ) : (
          <span key={idx}>{part}</span>
        )
      )}
    </>
  );
}

export function WorkCard({ work, onInspect, onSave, onFindSimilar, saved }: WorkCardProps) {
  const authorLine =
    work.authors.length > 0
      ? work.authors
          .slice(0, 4)
          .map((a) => a.display_name)
          .join(", ") + (work.authors.length > 4 ? ` +${work.authors.length - 4}` : "")
      : "Authors unavailable";

  const retrievedDate = work.provenance?.retrieved_at ? work.provenance.retrieved_at.slice(0, 10) : null;
  const snippetText = work.snippet || work.abstract;

  return (
    <article className="group rounded-xl border border-slate-200 bg-white p-5 transition hover:border-lri-500/50 hover:shadow-md dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-300">
            {work.publication_year || "n.d."}
          </span>
          {work.type && (
            <span className="rounded-md bg-slate-100 px-2 py-0.5 capitalize text-slate-600 dark:bg-slate-800 dark:text-slate-400">
              {work.type.replace(/-/g, " ")}
            </span>
          )}
          <span
            className={`rounded-md px-2 py-0.5 font-medium ${
              work.is_oa
                ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300"
                : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400"
            }`}
          >
            {work.is_oa ? `Open Access (${work.oa_status})` : "Closed Access"}
          </span>
          <span
            className={`rounded-md px-2 py-0.5 font-medium ${
              work.has_fulltext
                ? "bg-lri-50 text-lri-700 dark:bg-lri-900/40 dark:text-lri-100"
                : "bg-amber-50 text-amber-700 dark:bg-amber-950/50 dark:text-amber-300"
            }`}
          >
            {work.text_availability_label}
          </span>
        </div>

        <div className="flex items-center gap-2 text-xs font-medium text-slate-600 dark:text-slate-400">
          <span
            className="rounded-full bg-slate-100 px-2.5 py-0.5 dark:bg-slate-800"
            title={retrievedDate ? `Retrieved ${retrievedDate}` : "Citation count"}
          >
            {work.cited_by_count.toLocaleString()} citations
            {retrievedDate ? ` · ${retrievedDate}` : ""}
          </span>
          {work.provenance?.provider && (
            <span className="uppercase tracking-wider text-[10px] text-slate-400">
              {work.provenance.provider === "openalex" ? "LRI CORE" : work.provenance.provider}
            </span>
          )}
        </div>
      </div>

      <h3 className="mt-2.5 font-editorial text-lg font-semibold leading-snug text-slate-900 dark:text-slate-100">
        <button
          type="button"
          onClick={() => onInspect(work.id)}
          className="text-left hover:text-lri-600 dark:hover:text-blue-400"
        >
          {work.title}
        </button>
      </h3>

      <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{authorLine}</p>

      {work.source?.display_name && (
        <p className="mt-0.5 text-xs font-medium text-teal-600 dark:text-teal-400">
          {work.source.display_name}
          {work.primary_topic?.display_name ? ` · ${work.primary_topic.display_name}` : ""}
        </p>
      )}

      {snippetText ? (
        <p className="mt-2.5 line-clamp-3 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
          <HighlightedSnippet text={snippetText} terms={work.matched_terms} />
        </p>
      ) : (
        <p className="mt-2 text-xs italic text-slate-400">No abstract indexed by upstream provider.</p>
      )}

      {work.ranking_signals && (
        <div className="mt-2.5 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
          <span className="font-mono">Rank {work.ranking_signals.hybrid_score.toFixed(2)}</span>
          <span>· Lexical {Math.round(work.ranking_signals.lexical_bm25 * 100)}%</span>
          <span>· Semantic {Math.round(work.ranking_signals.semantic_similarity * 100)}%</span>
          <span>· Freshness {Math.round(work.ranking_signals.freshness * 100)}%</span>
          {work.ranking_signals.exact_match_boost > 0 && (
            <span className="text-emerald-600 dark:text-emerald-400">· Exact Match Boost</span>
          )}
        </div>
      )}

      <div className="mt-3.5 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 dark:border-slate-800">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => onInspect(work.id)}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-lri-600 dark:bg-slate-800 dark:hover:bg-lri-600"
          >
            <Network className="h-3.5 w-3.5" />
            Dossier &amp; Graph
          </button>
          {onFindSimilar && (
            <button
              type="button"
              onClick={() => onFindSimilar(work)}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              <Sparkles className="h-3 w-3" /> Similar
            </button>
          )}
          {onSave && (
            <button
              type="button"
              onClick={() => onSave(work)}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                saved
                  ? "border-emerald-500 bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300"
                  : "border-slate-200 text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
              }`}
            >
              <Bookmark className="h-3.5 w-3.5" />
              {saved ? "Saved" : "Save"}
            </button>
          )}
        </div>

        <div className="flex items-center gap-3 text-xs">
          {work.doi_url && (
            <a
              href={work.doi_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 font-mono text-slate-500 hover:text-lri-600 dark:text-slate-400"
            >
              DOI <ExternalLink className="h-3 w-3" />
            </a>
          )}
          {work.is_oa && work.oa_url && (
            <a
              href={work.oa_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 font-medium text-emerald-600 hover:underline dark:text-emerald-400"
            >
              <FileText className="h-3.5 w-3.5" />
              Access OA
            </a>
          )}
        </div>
      </div>
    </article>
  );
}
