import { useEffect, useState } from "react";
import { Bell, Bookmark, Clock, FolderPlus, Play, Trash2 } from "lucide-react";
import { api } from "../api";
import type { User } from "../types";

interface WorkspaceViewProps {
  user: User | null;
  onRequireAuth: () => void;
  onInspectWork: (workId: string) => void;
}

export function WorkspaceView({ user, onRequireAuth, onInspectWork }: WorkspaceViewProps) {
  const [collections, setCollections] = useState<any[]>([]);
  const [saved, setSaved] = useState<any[]>([]);
  const [history, setHistory] = useState<any[]>([]);
  const [alerts, setAlerts] = useState<any[]>([]);
  const [colName, setColName] = useState("");
  const [alertName, setAlertName] = useState("");
  const [alertQuery, setAlertQuery] = useState("");
  const [alertRunMsg, setAlertRunMsg] = useState("");

  const loadAll = async () => {
    if (!user) return;
    const [c, s, h, a] = await Promise.all([
      api.listCollections(),
      api.listSavedPapers(),
      api.getHistory(),
      api.listAlerts(),
    ]);
    setCollections(c.results);
    setSaved(s.results);
    setHistory(h.results);
    setAlerts(a.results);
  };

  useEffect(() => {
    loadAll();
  }, [user]);

  if (!user) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center dark:border-slate-800 dark:bg-slate-900">
        <Bookmark className="mx-auto h-10 w-10 text-lri-600" />
        <h3 className="mt-3 font-editorial text-xl font-semibold">Researcher Workspace</h3>
        <p className="mt-1 text-sm text-slate-500">
          Sign in to access saved papers, curated collections, search history, and research alerts.
        </p>
        <button
          type="button"
          onClick={onRequireAuth}
          className="mt-4 rounded-xl bg-lri-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-lri-700"
        >
          Sign In
        </button>
      </div>
    );
  }

  const createCol = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!colName.trim()) return;
    await api.createCollection(colName);
    setColName("");
    loadAll();
  };

  const createAlert = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!alertName.trim() || !alertQuery.trim()) return;
    await api.createAlert(alertName, alertQuery);
    setAlertName("");
    setAlertQuery("");
    loadAll();
  };

  const runAlert = async (id: number) => {
    const res = await api.runAlert(id);
    setAlertRunMsg(`Alert #${id} checked: ${res.total.toLocaleString()} matching works found.`);
    loadAll();
  };

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      <div className="lg:col-span-7 space-y-5">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h3 className="flex items-center gap-2 text-sm font-semibold">
            <Bookmark className="h-4 w-4 text-lri-600" /> Saved Papers ({saved.length})
          </h3>
          <div className="mt-3 space-y-2.5">
            {saved.length === 0 ? (
              <p className="text-xs text-slate-500">No saved papers yet. Save works from Discovery search.</p>
            ) : (
              saved.map((p) => (
                <div key={p.id} className="flex items-center justify-between gap-3 rounded-xl border border-slate-200 p-3 text-sm dark:border-slate-800">
                  <div>
                    <button
                      type="button"
                      onClick={() => onInspectWork(p.work_id)}
                      className="text-left font-medium hover:text-lri-600"
                    >
                      {p.title}
                    </button>
                    <div className="text-xs text-slate-500">
                      {p.publication_year || "n.d."} · {p.source_name || p.provider} · {p.cited_by_count} cit.
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={async () => {
                      await api.deleteSavedPaper(p.id);
                      loadAll();
                    }}
                    className="rounded p-1.5 text-slate-400 hover:text-rose-600"
                    aria-label="Remove saved paper"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h3 className="flex items-center gap-2 text-sm font-semibold">
            <Clock className="h-4 w-4 text-teal-600" /> Recent Search History
          </h3>
          <div className="mt-3 space-y-2 text-xs">
            {history.slice(0, 10).map((h) => (
              <div key={h.id} className="flex justify-between border-b border-slate-100 pb-1.5 dark:border-slate-800">
                <span className="font-medium">{h.query_text}</span>
                <span className="text-slate-500">
                  {h.search_scope} · {h.result_count.toLocaleString()} hits
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="lg:col-span-5 space-y-5">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h3 className="flex items-center gap-2 text-sm font-semibold">
            <FolderPlus className="h-4 w-4 text-lri-600" /> Collections
          </h3>
          <form onSubmit={createCol} className="mt-3 flex gap-2">
            <input
              value={colName}
              onChange={(e) => setColName(e.target.value)}
              placeholder="New collection name..."
              className="flex-1 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
            <button type="submit" className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white dark:bg-lri-600">
              Add
            </button>
          </form>
          <div className="mt-3 space-y-2 text-xs">
            {collections.map((c) => (
              <div key={c.id} className="flex justify-between rounded-lg bg-slate-50 px-3 py-2 dark:bg-slate-800">
                <span className="font-medium">{c.name}</span>
                <span className="text-slate-500">{c.paper_count} papers</span>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <h3 className="flex items-center gap-2 text-sm font-semibold">
            <Bell className="h-4 w-4 text-amber-600" /> Research Alerts
          </h3>
          <form onSubmit={createAlert} className="mt-3 space-y-2">
            <input
              value={alertName}
              onChange={(e) => setAlertName(e.target.value)}
              placeholder="Alert label..."
              className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
            <div className="flex gap-2">
              <input
                value={alertQuery}
                onChange={(e) => setAlertQuery(e.target.value)}
                placeholder="Query (e.g. GLP-1 agonists)..."
                className="flex-1 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
              />
              <button type="submit" className="rounded-lg bg-lri-600 px-3 py-1.5 text-xs font-medium text-white">
                Create
              </button>
            </div>
          </form>
          {alertRunMsg && <div className="mt-2 rounded bg-emerald-50 p-2 text-xs text-emerald-700">{alertRunMsg}</div>}
          <div className="mt-3 space-y-2 text-xs">
            {alerts.map((a) => (
              <div key={a.id} className="flex items-center justify-between rounded-lg border border-slate-200 p-2.5 dark:border-slate-800">
                <div>
                  <div className="font-semibold">{a.name}</div>
                  <div className="text-slate-500">
                    "{a.query_text}" · {a.last_result_count} hits
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => runAlert(a.id)}
                  className="inline-flex items-center gap-1 rounded bg-slate-100 px-2.5 py-1 font-medium hover:bg-lri-100 dark:bg-slate-800"
                >
                  <Play className="h-3 w-3" /> Check
                </button>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
