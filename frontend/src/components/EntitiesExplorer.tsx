import { useEffect, useState } from "react";
import { Building2, BookOpen, Compass, Coins, Landmark, Loader2, Search, Users } from "lucide-react";
import { api } from "../api";
import type { EntityItem, EntityType, Work } from "../types";
import { EChartBox } from "./EChartBox";

const ENTITY_TABS: { id: EntityType; label: string; icon: any }[] = [
  { id: "authors", label: "Authors", icon: Users },
  { id: "sources", label: "Journals & Sources", icon: BookOpen },
  { id: "institutions", label: "Institutions", icon: Landmark },
  { id: "topics", label: "Topics", icon: Compass },
  { id: "publishers", label: "Publishers", icon: Building2 },
  { id: "funders", label: "Funders", icon: Coins },
];

interface EntitiesExplorerProps {
  dark: boolean;
  onInspectWork: (workId: string) => void;
}

export function EntitiesExplorer({ dark, onInspectWork }: EntitiesExplorerProps) {
  const [entityType, setEntityType] = useState<EntityType>("authors");
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<EntityItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState<{ entity: EntityItem; top_works: Work[] } | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const loadEntities = async (type: EntityType, q: string) => {
    setLoading(true);
    try {
      const res = await api.searchEntities(type, q);
      setItems(res.results);
      setTotal(res.total);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setSelected(null);
    loadEntities(entityType, query);
  }, [entityType]);

  const inspectEntity = async (id: string) => {
    setDetailLoading(true);
    try {
      const res = await api.getEntityDetail(entityType, id);
      setSelected({ entity: res.entity, top_works: res.top_works });
    } finally {
      setDetailLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap gap-2">
        {ENTITY_TABS.map((t) => {
          const Icon = t.icon;
          const active = entityType === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setEntityType(t.id)}
              className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-medium transition ${
                active
                  ? "bg-lri-600 text-white shadow-sm"
                  : "border border-slate-200 bg-white text-slate-700 hover:bg-slate-50 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300"
              }`}
            >
              <Icon className="h-4 w-4" />
              {t.label}
            </button>
          );
        })}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          loadEntities(entityType, query);
        }}
        className="flex gap-2"
      >
        <div className="relative flex-1">
          <Search className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={`Search ${entityType} (e.g. Doudna, Nature, MIT, CRISPR, NIH)...`}
            className="w-full rounded-xl border border-slate-200 bg-white py-2.5 pl-10 pr-4 text-sm dark:border-slate-800 dark:bg-slate-900"
          />
        </div>
        <button
          type="submit"
          className="rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-medium text-white hover:bg-lri-600 dark:bg-lri-600"
        >
          Search
        </button>
      </form>

      <div className="grid gap-6 lg:grid-cols-12">
        <div className={selected ? "lg:col-span-6 space-y-3" : "lg:col-span-12 grid gap-3 sm:grid-cols-2 lg:grid-cols-3"}>
          {loading ? (
            <div className="col-span-full flex items-center justify-center py-12 text-slate-500">
              <Loader2 className="mr-2 h-5 w-5 animate-spin" /> Loading {entityType}...
            </div>
          ) : (
            items.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => inspectEntity(item.id)}
                className={`w-full rounded-xl border p-4 text-left transition hover:border-lri-500 ${
                  selected?.entity.id === item.id
                    ? "border-lri-600 bg-lri-50/40 dark:bg-lri-900/20"
                    : "border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="font-semibold text-slate-900 dark:text-white">{item.display_name}</div>
                  {item.country_code && (
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs font-mono dark:bg-slate-800">
                      {item.country_code}
                    </span>
                  )}
                </div>
                <div className="mt-2 flex flex-wrap gap-3 text-xs text-slate-500 dark:text-slate-400">
                  <span>{item.works_count.toLocaleString()} works</span>
                  <span>{item.cited_by_count.toLocaleString()} citations</span>
                  {item.summary_stats?.h_index !== undefined && <span>h-index: {item.summary_stats.h_index}</span>}
                </div>
              </button>
            ))
          )}
        </div>

        {(selected || detailLoading) && (
          <div className="lg:col-span-6 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            {detailLoading ? (
              <div className="flex items-center justify-center py-12 text-slate-500">
                <Loader2 className="mr-2 h-5 w-5 animate-spin" /> Loading entity dossier...
              </div>
            ) : (
              selected && (
                <div className="space-y-4">
                  <div className="flex items-start justify-between">
                    <div>
                      <span className="text-xs font-mono text-lri-600">{selected.entity.id}</span>
                      <h3 className="font-editorial text-xl font-semibold">{selected.entity.display_name}</h3>
                    </div>
                    <button
                      type="button"
                      onClick={() => setSelected(null)}
                      className="text-xs text-slate-500 hover:text-slate-900 dark:hover:text-white"
                    >
                      Close
                    </button>
                  </div>

                  <div className="grid grid-cols-3 gap-2 text-center">
                    <div className="rounded-lg bg-slate-50 p-2.5 dark:bg-slate-800">
                      <div className="text-xs text-slate-500">Works</div>
                      <div className="font-semibold">{selected.entity.works_count.toLocaleString()}</div>
                    </div>
                    <div className="rounded-lg bg-slate-50 p-2.5 dark:bg-slate-800">
                      <div className="text-xs text-slate-500">Citations</div>
                      <div className="font-semibold">{selected.entity.cited_by_count.toLocaleString()}</div>
                    </div>
                    <div className="rounded-lg bg-slate-50 p-2.5 dark:bg-slate-800">
                      <div className="text-xs text-slate-500">h-index</div>
                      <div className="font-semibold">{selected.entity.summary_stats?.h_index ?? "—"}</div>
                    </div>
                  </div>

                  {selected.entity.counts_by_year && selected.entity.counts_by_year.length > 0 && (
                    <EChartBox
                      height={180}
                      dark={dark}
                      option={{
                        tooltip: { trigger: "axis" },
                        grid: { left: 40, right: 15, top: 15, bottom: 25 },
                        xAxis: {
                          type: "category",
                          data: [...selected.entity.counts_by_year].reverse().map((c) => c.year),
                        },
                        yAxis: { type: "value" },
                        series: [
                          {
                            name: "Works",
                            type: "bar",
                            data: [...selected.entity.counts_by_year].reverse().map((c) => c.works_count),
                            itemStyle: { color: "#0d9488" },
                          },
                        ],
                      }}
                    />
                  )}

                  <div>
                    <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">Top Cited Works</h4>
                    <div className="mt-2 space-y-2">
                      {selected.top_works.slice(0, 5).map((w) => (
                        <button
                          key={w.id}
                          type="button"
                          onClick={() => onInspectWork(w.id)}
                          className="block w-full rounded-lg border border-slate-200 p-2.5 text-left text-xs hover:border-lri-500 dark:border-slate-800"
                        >
                          <div className="font-medium text-slate-900 dark:text-slate-100">{w.title}</div>
                          <div className="mt-0.5 text-slate-500">
                            {w.publication_year} · {w.cited_by_count.toLocaleString()} citations
                          </div>
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              )
            )}
          </div>
        )}
      </div>

      <div className="text-xs text-slate-500">Total matching {entityType}: {total.toLocaleString()}</div>
    </div>
  );
}
