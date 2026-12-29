import { useEffect, useRef, useState } from "react";
import {
  BarChart3,
  Bookmark,
  ClipboardList,
  Compass,
  Database,
  Download,
  ExternalLink,
  Filter,
  Globe2,
  History,
  Loader2,
  LogIn,
  LogOut,
  Moon,
  Search,
  Sparkles,
  Sun,
  TrendingUp,
  X,
} from "lucide-react";
import { api, getToken, setToken } from "./api";
import { AnalyticsView } from "./components/AnalyticsView";
import { EntitiesExplorer } from "./components/EntitiesExplorer";
import { ReviewStudioView } from "./components/ReviewStudioView";
import { WorkCard } from "./components/WorkCard";
import { WorkDossierModal } from "./components/WorkDossierModal";
import { WorkspaceView } from "./components/WorkspaceView";
import type { AIResponse, EntityItem, EntityType, SearchScope, User, Work } from "./types";

type TabId = "discovery" | "entities" | "federated" | "analytics" | "reviews" | "workspace";
type SearchCategory = "papers" | "authors" | "sources" | "institutions" | "topics";

export default function App() {
  const initialParams = new URLSearchParams(window.location.search);

  const [dark, setDark] = useState(() => localStorage.getItem("lri_theme") === "dark");
  const [tab, setTab] = useState<TabId>("discovery");
  const [user, setUser] = useState<User | null>(null);
  const [authModal, setAuthModal] = useState(false);
  const [authMode, setAuthMode] = useState<"login" | "register" | "forgot" | "reset">("login");
  const [email, setEmail] = useState("researcher@lakshmibiosciences.com");
  const [password, setPassword] = useState("lri2026!");
  const [fullName, setFullName] = useState("");
  const [organization, setOrganization] = useState("Lakshmi Biosciences");
  const [resetCode, setResetCode] = useState("");
  const [authNotice, setAuthNotice] = useState("");
  const [authError, setAuthError] = useState("");

  // Google-level Discovery state (synced with URL)
  const [query, setQuery] = useState(initialParams.get("q") ?? "CRISPR");
  const [category, setCategory] = useState<SearchCategory>((initialParams.get("cat") as SearchCategory) || "papers");
  const [scope, setScope] = useState<SearchScope>((initialParams.get("scope") as SearchScope) || "all");
  const [sort, setSort] = useState(initialParams.get("sort") || "hybrid");
  const [page, setPage] = useState(1);
  const [showFilters, setShowFilters] = useState(false);
  const [yearFrom, setYearFrom] = useState(initialParams.get("year_from") || "");
  const [yearTo, setYearTo] = useState(initialParams.get("year_to") || "");
  const [isOa, setIsOa] = useState(initialParams.get("is_oa") || "");
  const [hasFulltext, setHasFulltext] = useState(initialParams.get("has_fulltext") || "");
  const [workType, setWorkType] = useState(initialParams.get("work_type") || "");
  const [countryCode, setCountryCode] = useState(initialParams.get("country") || "");
  const [language, setLanguage] = useState(initialParams.get("lang") || "");
  const [minCitations, setMinCitations] = useState(initialParams.get("min_cit") || "");

  const [works, setWorks] = useState<Work[]>([]);
  const [entityResults, setEntityResults] = useState<EntityItem[]>([]);
  const [totalWorks, setTotalWorks] = useState(0);
  const [latencyMs, setLatencyMs] = useState<number | undefined>();
  const [didYouMean, setDidYouMean] = useState<string | null>(null);
  const [synonyms, setSynonyms] = useState<string[]>([]);
  const [relatedQueries, setRelatedQueries] = useState<string[]>([]);
  const [loadingWorks, setLoadingWorks] = useState(false);
  const [worksError, setWorksError] = useState("");
  const [savedIds, setSavedIds] = useState<Set<string>>(new Set());

  // Autocomplete + empty-query suggestions + keyboard nav
  const [suggestions, setSuggestions] = useState<{ id: string; display_name: string; entity_type: string; hint?: string }[]>([]);
  const [emptySuggestions, setEmptySuggestions] = useState<{ recent_queries: string[]; trending_topics: string[] }>({
    recent_queries: [],
    trending_topics: [],
  });
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [activeSugIdx, setActiveSugIdx] = useState(-1);

  // Optional Opt-In Evidence Overview
  const [overview, setOverview] = useState<AIResponse | null>(null);
  const [overviewLoading, setOverviewLoading] = useState(false);

  // Federated state
  const [fedQuery, setFedQuery] = useState("lipid nanoparticles mRNA");
  const [fedProviders, setFedProviders] = useState<string[]>(["openalex", "europepmc", "crossref", "pubmed", "datacite"]);
  const [fedData, setFedData] = useState<any>(null);
  const [fedLoading, setFedLoading] = useState(false);

  // Dossier modal
  const [inspectWorkId, setInspectWorkId] = useState<string | null>(null);

  const searchAbortRef = useRef<AbortController | null>(null);
  const acAbortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("lri_theme", dark ? "dark" : "light");
  }, [dark]);

  useEffect(() => {
    if (getToken()) {
      api
        .me()
        .then((u) => {
          setUser(u);
          return api.listSavedPapers();
        })
        .then((res) => setSavedIds(new Set(res.results.map((p: any) => p.work_id))))
        .catch(() => setToken(null));
    }
    api.getSuggestions().then(setEmptySuggestions).catch(() => {});
  }, []);

  const syncUrl = (qVal: string, catVal: SearchCategory) => {
    const sp = new URLSearchParams();
    if (qVal) sp.set("q", qVal);
    if (catVal !== "papers") sp.set("cat", catVal);
    if (scope !== "all") sp.set("scope", scope);
    if (sort !== "hybrid") sp.set("sort", sort);
    if (yearFrom) sp.set("year_from", yearFrom);
    if (yearTo) sp.set("year_to", yearTo);
    if (isOa) sp.set("is_oa", isOa);
    if (hasFulltext) sp.set("has_fulltext", hasFulltext);
    if (workType) sp.set("work_type", workType);
    if (countryCode) sp.set("country", countryCode);
    if (language) sp.set("lang", language);
    if (minCitations) sp.set("min_cit", minCitations);
    const qs = sp.toString();
    window.history.replaceState(null, "", qs ? `?${qs}` : window.location.pathname);
  };

  const runSearch = async (targetPage = 1, overrideQuery?: string, overrideCat?: SearchCategory) => {
    const activeQ = overrideQuery !== undefined ? overrideQuery : query;
    const activeCat = overrideCat !== undefined ? overrideCat : category;

    searchAbortRef.current?.abort();
    const controller = new AbortController();
    searchAbortRef.current = controller;

    setShowSuggestions(false);
    setActiveSugIdx(-1);
    setLoadingWorks(true);
    setWorksError("");
    setOverview(null);
    syncUrl(activeQ, activeCat);

    try {
      if (activeCat === "papers") {
        const res = await api.searchWorks(
          {
            q: activeQ,
            scope,
            sort,
            page: targetPage,
            per_page: 15,
            year_from: yearFrom,
            year_to: yearTo,
            is_oa: isOa,
            has_fulltext: hasFulltext,
            work_type: workType,
            country_code: countryCode,
            language,
            min_citations: minCitations,
          },
          controller.signal
        );
        setWorks(res.results);
        setTotalWorks(res.total);
        setPage(res.page);
        setLatencyMs(res.latency_ms);
        setDidYouMean(res.did_you_mean || null);
        setSynonyms(res.expanded_synonyms || []);
        setRelatedQueries(res.related_queries || []);
      } else {
        const res = await api.searchEntities(activeCat as EntityType, activeQ, targetPage);
        setEntityResults(res.results);
        setTotalWorks(res.total);
        setPage(res.page);
        setDidYouMean(null);
        setSynonyms([]);
        setRelatedQueries([]);
      }
    } catch (err: any) {
      if (err.name !== "AbortError") {
        setWorksError(err.message || "Search failed");
      }
    } finally {
      setLoadingWorks(false);
    }
  };

  useEffect(() => {
    runSearch(1);
  }, []);

  useEffect(() => {
    const q = query.trim();
    if (q.length < 2) {
      setSuggestions([]);
      return;
    }
    const timer = setTimeout(() => {
      acAbortRef.current?.abort();
      const ctrl = new AbortController();
      acAbortRef.current = ctrl;
      api
        .autocomplete(q, ctrl.signal)
        .then((res) => {
          setSuggestions(res.results || []);
          setActiveSugIdx(-1);
        })
        .catch(() => {});
    }, 220);
    return () => clearTimeout(timer);
  }, [query]);

  const handleSearchKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    const listLen = query.trim().length >= 2 ? suggestions.length : emptySuggestions.trending_topics.length;
    if (e.key === "ArrowDown" && listLen > 0) {
      e.preventDefault();
      setShowSuggestions(true);
      setActiveSugIdx((prev) => (prev + 1) % listLen);
    } else if (e.key === "ArrowUp" && listLen > 0) {
      e.preventDefault();
      setActiveSugIdx((prev) => (prev <= 0 ? listLen - 1 : prev - 1));
    } else if (e.key === "Escape") {
      setShowSuggestions(false);
    } else if (e.key === "Enter" && showSuggestions && activeSugIdx >= 0) {
      e.preventDefault();
      if (query.trim().length >= 2 && suggestions[activeSugIdx]) {
        const s = suggestions[activeSugIdx];
        if (s.entity_type === "work" && s.id.startsWith("W")) {
          setInspectWorkId(s.id);
          setShowSuggestions(false);
        } else {
          setQuery(s.display_name);
          runSearch(1, s.display_name);
        }
      } else if (emptySuggestions.trending_topics[activeSugIdx]) {
        const t = emptySuggestions.trending_topics[activeSugIdx];
        setQuery(t);
        runSearch(1, t);
      }
    }
  };

  const generateOverview = async () => {
    if (!query.trim()) return;
    setOverviewLoading(true);
    try {
      const res = await api.askAI(query, "qa");
      setOverview(res);
    } finally {
      setOverviewLoading(false);
    }
  };

  const handleSaveWork = async (work: Work) => {
    if (!user) {
      setAuthModal(true);
      return;
    }
    await api.savePaper(work);
    setSavedIds((prev) => new Set(prev).add(work.id));
  };

  const handleAuthSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError("");
    setAuthNotice("");
    try {
      if (authMode === "login") {
        const res = await api.login(email, password);
        setToken(res.access_token);
        setUser(res.user);
        setAuthModal(false);
      } else if (authMode === "register") {
        const res = await api.register(email, fullName, password, organization);
        setToken(res.access_token);
        setUser(res.user);
        setAuthModal(false);
      } else if (authMode === "forgot") {
        const res = await api.forgotPassword(email);
        setAuthNotice(res.dev_reset_code ? `${res.message} (Dev code: ${res.dev_reset_code})` : res.message);
        if (res.dev_reset_code) setResetCode(res.dev_reset_code);
        setAuthMode("reset");
      } else if (authMode === "reset") {
        const res = await api.resetPassword(email, resetCode, password);
        setAuthNotice(res.message);
        setAuthMode("login");
      }
    } catch (err: any) {
      setAuthError(err.message);
    }
  };

  const runFederated = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!fedQuery.trim() || fedProviders.length === 0) return;
    setFedLoading(true);
    try {
      const res = await api.federatedSearch(fedQuery, fedProviders);
      setFedData(res);
    } finally {
      setFedLoading(false);
    }
  };

  const activeFilterChips: { label: string; clear: () => void }[] = [
    ...(yearFrom ? [{ label: `From ${yearFrom}`, clear: () => setYearFrom("") }] : []),
    ...(yearTo ? [{ label: `To ${yearTo}`, clear: () => setYearTo("") }] : []),
    ...(isOa ? [{ label: isOa === "true" ? "Open Access" : "Closed Access", clear: () => setIsOa("") }] : []),
    ...(hasFulltext ? [{ label: "Full-Text Indexed", clear: () => setHasFulltext("") }] : []),
    ...(workType ? [{ label: `Type: ${workType}`, clear: () => setWorkType("") }] : []),
    ...(countryCode ? [{ label: `Country: ${countryCode.toUpperCase()}`, clear: () => setCountryCode("") }] : []),
    ...(language ? [{ label: `Lang: ${language.toUpperCase()}`, clear: () => setLanguage("") }] : []),
    ...(minCitations ? [{ label: `Citations ≥ ${minCitations}`, clear: () => setMinCitations("") }] : []),
  ];

  const navItems: { id: TabId; label: string; icon: any }[] = [
    { id: "discovery", label: "Search", icon: Search },
    { id: "entities", label: "Explore Entities", icon: Compass },
    { id: "federated", label: "Multi-Provider", icon: Globe2 },
    { id: "analytics", label: "Analytics", icon: BarChart3 },
    { id: "reviews", label: "Review Studio", icon: ClipboardList },
    { id: "workspace", label: "Workspace", icon: Bookmark },
  ];

  const categoryTabs: { id: SearchCategory; label: string }[] = [
    { id: "papers", label: "Papers" },
    { id: "authors", label: "Authors" },
    { id: "sources", label: "Journals" },
    { id: "institutions", label: "Institutions" },
    { id: "topics", label: "Topics" },
  ];

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/95 backdrop-blur-md dark:border-slate-800 dark:bg-slate-950/95">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-lri-600 text-white font-bold shadow-sm">
              L
            </div>
            <div>
              <div className="font-editorial text-lg font-semibold leading-tight tracking-tight">
                Lakshmi Research Intelligence
              </div>
              <div className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
                By Lakshmi Biosciences · Global Scholarly Search
              </div>
            </div>
          </div>

          <nav className="hidden lg:flex items-center gap-1" aria-label="Primary navigation">
            {navItems.map((n) => {
              const Icon = n.icon;
              const active = tab === n.id;
              return (
                <button
                  key={n.id}
                  type="button"
                  onClick={() => setTab(n.id)}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                    active
                      ? "bg-lri-50 text-lri-700 dark:bg-lri-900/40 dark:text-blue-300"
                      : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {n.label}
                </button>
              );
            })}
          </nav>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setDark((d) => !d)}
              aria-label="Toggle theme"
              className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-100 dark:border-slate-800 dark:text-slate-300 dark:hover:bg-slate-800"
            >
              {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            {user ? (
              <div className="flex items-center gap-2">
                <span className="hidden sm:inline text-xs font-medium text-slate-600 dark:text-slate-300">
                  {user.full_name}
                </span>
                <button
                  type="button"
                  onClick={async () => {
                    try {
                      await api.logout();
                    } catch {
                      // ignore
                    }
                    setToken(null);
                    setUser(null);
                    setSavedIds(new Set());
                  }}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium hover:bg-slate-100 dark:border-slate-800"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  Sign out
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => {
                  setAuthMode("login");
                  setAuthError("");
                  setAuthNotice("");
                  setAuthModal(true);
                }}
                className="inline-flex items-center gap-1.5 rounded-lg bg-lri-600 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-lri-700"
              >
                <LogIn className="h-3.5 w-3.5" />
                Sign In
              </button>
            )}
          </div>
        </div>

        <div className="flex gap-1 overflow-x-auto border-t border-slate-100 px-4 py-2 lg:hidden dark:border-slate-800">
          {navItems.map((n) => {
            const Icon = n.icon;
            return (
              <button
                key={n.id}
                type="button"
                onClick={() => setTab(n.id)}
                className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${
                  tab === n.id
                    ? "bg-lri-600 text-white"
                    : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {n.label}
              </button>
            );
          })}
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        {tab === "discovery" && (
          <div className="space-y-5">
            {/* Google-Level Search Header */}
            <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <div className="max-w-3xl">
                <h1 className="font-editorial text-2xl sm:text-3xl font-semibold tracking-tight text-slate-900 dark:text-white">
                  Hybrid Scholarly Search Across 301M+ Research Works
                </h1>
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  Supports field operators (<code className="font-mono">title:</code>, <code className="font-mono">doi:</code>, <code className="font-mono">year:2022-2025</code>), exact phrases, biomedical synonyms, and hybrid lexical+semantic ranking.
                </p>
              </div>

              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  runSearch(1);
                }}
                className="mt-4 flex flex-col gap-2 sm:flex-row"
              >
                <div className="relative flex-1">
                  <Search className="absolute left-3.5 top-3 h-4 w-4 text-slate-400" />
                  <input
                    value={query}
                    onFocus={() => setShowSuggestions(true)}
                    onBlur={() => setTimeout(() => setShowSuggestions(false), 180)}
                    onKeyDown={handleSearchKeyDown}
                    onChange={(e) => {
                      setQuery(e.target.value);
                      setShowSuggestions(true);
                    }}
                    placeholder='Search papers, DOIs, authors, or ask a question (e.g. "lipid nanoparticle" year:2022-2025)...'
                    className="w-full rounded-xl border border-slate-200 bg-slate-50 py-2.5 pl-10 pr-8 text-sm dark:border-slate-700 dark:bg-slate-800"
                  />
                  {query && (
                    <button
                      type="button"
                      onClick={() => {
                        setQuery("");
                        setSuggestions([]);
                      }}
                      aria-label="Clear search"
                      className="absolute right-2.5 top-2.5 rounded p-0.5 text-slate-400 hover:text-slate-700"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  )}

                  {showSuggestions && query.trim().length >= 2 && suggestions.length > 0 && (
                    <div className="absolute left-0 right-0 top-full z-30 mt-1 max-h-72 overflow-y-auto rounded-xl border border-slate-200 bg-white shadow-xl dark:border-slate-700 dark:bg-slate-900">
                      {suggestions.map((s, idx) => (
                        <button
                          key={`${s.entity_type}-${s.id}`}
                          type="button"
                          onMouseDown={() => {
                            if (s.entity_type === "work" && s.id.startsWith("W")) {
                              setInspectWorkId(s.id);
                            } else {
                              setQuery(s.display_name);
                              runSearch(1, s.display_name);
                            }
                            setShowSuggestions(false);
                          }}
                          className={`flex w-full items-center justify-between gap-2 px-3.5 py-2 text-left text-xs ${
                            idx === activeSugIdx ? "bg-lri-50 dark:bg-slate-800" : "hover:bg-slate-50 dark:hover:bg-slate-800"
                          }`}
                        >
                          <div className="truncate">
                            <span className="font-medium text-slate-900 dark:text-slate-100">{s.display_name}</span>
                            {s.hint && <span className="ml-2 text-slate-400">{s.hint}</span>}
                          </div>
                          <span className="shrink-0 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] uppercase text-slate-500 dark:bg-slate-800">
                            {s.entity_type}
                          </span>
                        </button>
                      ))}
                    </div>
                  )}

                  {showSuggestions && query.trim().length < 2 && (emptySuggestions.recent_queries.length > 0 || emptySuggestions.trending_topics.length > 0) && (
                    <div className="absolute left-0 right-0 top-full z-30 mt-1 rounded-xl border border-slate-200 bg-white p-3 shadow-xl dark:border-slate-700 dark:bg-slate-900">
                      {emptySuggestions.recent_queries.length > 0 && (
                        <div className="mb-2">
                          <div className="mb-1 flex items-center gap-1 text-[11px] font-semibold text-slate-400">
                            <History className="h-3 w-3" /> Recent Searches
                          </div>
                          <div className="flex flex-wrap gap-1.5">
                            {emptySuggestions.recent_queries.map((rq) => (
                              <button
                                key={rq}
                                type="button"
                                onMouseDown={() => {
                                  setQuery(rq);
                                  runSearch(1, rq);
                                }}
                                className="rounded-lg bg-slate-100 px-2.5 py-1 text-xs hover:bg-lri-50 dark:bg-slate-800"
                              >
                                {rq}
                              </button>
                            ))}
                          </div>
                        </div>
                      )}
                      {emptySuggestions.trending_topics.length > 0 && (
                        <div>
                          <div className="mb-1 flex items-center gap-1 text-[11px] font-semibold text-slate-400">
                            <TrendingUp className="h-3 w-3" /> High-Impact Topics
                          </div>
                          <div className="flex flex-wrap gap-1.5">
                            {emptySuggestions.trending_topics.map((tt, idx) => (
                              <button
                                key={tt}
                                type="button"
                                onMouseDown={() => {
                                  setQuery(tt);
                                  runSearch(1, tt);
                                }}
                                className={`rounded-lg px-2.5 py-1 text-xs ${
                                  idx === activeSugIdx ? "bg-lri-600 text-white" : "bg-lri-50 text-lri-700 dark:bg-slate-800 dark:text-blue-300"
                                }`}
                              >
                                {tt}
                              </button>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>

                {category === "papers" && (
                  <select
                    value={scope}
                    onChange={(e) => setScope(e.target.value as SearchScope)}
                    aria-label="Search scope"
                    className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-800"
                  >
                    <option value="all">All Fields (LRI Graph)</option>
                    <option value="title">Title Only</option>
                    <option value="abstract">Abstract Only</option>
                    <option value="title_and_abstract">Title + Abstract</option>
                    <option value="fulltext_indexed">Full-Text Indexed</option>
                    <option value="doi">Exact DOI</option>
                  </select>
                )}

                <button
                  type="submit"
                  className="rounded-xl bg-lri-600 px-6 py-2.5 text-sm font-medium text-white hover:bg-lri-700"
                >
                  Search
                </button>
              </form>

              {/* Google-like Category Tabs */}
              <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-2 dark:border-slate-800">
                <div className="flex flex-wrap gap-1.5">
                  {categoryTabs.map((ct) => (
                    <button
                      key={ct.id}
                      type="button"
                      onClick={() => {
                        setCategory(ct.id);
                        runSearch(1, query, ct.id);
                      }}
                      className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                        category === ct.id
                          ? "bg-slate-900 text-white dark:bg-lri-600"
                          : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                      }`}
                    >
                      {ct.label}
                    </button>
                  ))}
                </div>

                <div className="flex flex-wrap items-center gap-2 text-xs">
                  {category === "papers" && (
                    <>
                      <button
                        type="button"
                        onClick={() => setShowFilters((s) => !s)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 font-medium hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                      >
                        <Filter className="h-3.5 w-3.5" />
                        {showFilters ? "Hide Filters" : "Filters"}
                      </button>
                      <select
                        value={sort}
                        onChange={(e) => {
                          setSort(e.target.value);
                          setTimeout(() => runSearch(1), 0);
                        }}
                        className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                      >
                        <option value="hybrid">Sort: Hybrid Relevance</option>
                        <option value="cited_by_count:desc">Sort: Most Cited</option>
                        <option value="publication_date:desc">Sort: Newest</option>
                      </select>
                      <a
                        href={`/api/v1/discovery/works/export/csv?q=${encodeURIComponent(query)}&scope=${scope}&sort=${sort}${yearFrom ? `&year_from=${yearFrom}` : ""}${yearTo ? `&year_to=${yearTo}` : ""}${isOa ? `&is_oa=${isOa}` : ""}`}
                        className="inline-flex items-center gap-1 text-lri-600 hover:underline font-medium"
                      >
                        <Download className="h-3.5 w-3.5" /> CSV
                      </a>
                    </>
                  )}
                  <span className="text-slate-500">
                    {totalWorks.toLocaleString()} results{latencyMs ? ` (${latencyMs} ms)` : ""}
                  </span>
                </div>
              </div>

              {/* Removable Filter Chips */}
              {activeFilterChips.length > 0 && (
                <div className="mt-3 flex flex-wrap items-center gap-1.5">
                  {activeFilterChips.map((chip) => (
                    <span
                      key={chip.label}
                      className="inline-flex items-center gap-1 rounded-full bg-lri-50 px-2.5 py-1 text-xs font-medium text-lri-700 dark:bg-lri-900/40 dark:text-blue-300"
                    >
                      {chip.label}
                      <button
                        type="button"
                        onClick={() => {
                          chip.clear();
                          setTimeout(() => runSearch(1), 0);
                        }}
                        aria-label={`Remove ${chip.label}`}
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </span>
                  ))}
                </div>
              )}

              {/* Did you mean + Synonyms */}
              {(didYouMean || synonyms.length > 0) && (
                <div className="mt-3 flex flex-wrap items-center gap-3 text-xs">
                  {didYouMean && (
                    <div>
                      <span className="text-slate-500">Did you mean: </span>
                      <button
                        type="button"
                        onClick={() => {
                          setQuery(didYouMean);
                          runSearch(1, didYouMean);
                        }}
                        className="font-semibold italic text-lri-600 hover:underline"
                      >
                        {didYouMean}
                      </button>
                    </div>
                  )}
                  {synonyms.length > 0 && (
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-slate-500">Related terms:</span>
                      {synonyms.map((syn) => (
                        <button
                          key={syn}
                          type="button"
                          onClick={() => {
                            const nextQ = `${query} ${syn}`.trim();
                            setQuery(nextQ);
                            runSearch(1, nextQ);
                          }}
                          className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] hover:bg-lri-50 dark:bg-slate-800"
                        >
                          + {syn}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </section>

            {/* Collapsible Filter Sidebar + Results Grid */}
            <div className="grid gap-6 lg:grid-cols-12">
              {showFilters && category === "papers" && (
                <aside className="lg:col-span-3 space-y-3 rounded-2xl border border-slate-200 bg-white p-4 h-fit dark:border-slate-800 dark:bg-slate-900">
                  <div className="flex items-center justify-between">
                    <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500">Advanced Filters</h2>
                    <button
                      type="button"
                      onClick={() => {
                        setYearFrom("");
                        setYearTo("");
                        setIsOa("");
                        setHasFulltext("");
                        setWorkType("");
                        setCountryCode("");
                        setLanguage("");
                        setMinCitations("");
                      }}
                      className="text-[11px] text-lri-600 hover:underline"
                    >
                      Reset
                    </button>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      value={yearFrom}
                      onChange={(e) => setYearFrom(e.target.value)}
                      placeholder="Year from"
                      className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
                    />
                    <input
                      value={yearTo}
                      onChange={(e) => setYearTo(e.target.value)}
                      placeholder="Year to"
                      className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
                    />
                  </div>
                  <select
                    value={isOa}
                    onChange={(e) => setIsOa(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
                  >
                    <option value="">Access: Any</option>
                    <option value="true">Open Access Only</option>
                    <option value="false">Closed Access</option>
                  </select>
                  <select
                    value={hasFulltext}
                    onChange={(e) => setHasFulltext(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
                  >
                    <option value="">Full-Text: Any</option>
                    <option value="true">Full-Text Indexed Only</option>
                  </select>
                  <select
                    value={workType}
                    onChange={(e) => setWorkType(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
                  >
                    <option value="">Doc Type: Any</option>
                    <option value="article">Article</option>
                    <option value="review">Review</option>
                    <option value="preprint">Preprint</option>
                    <option value="book-chapter">Book Chapter</option>
                    <option value="dataset">Dataset</option>
                  </select>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      value={countryCode}
                      onChange={(e) => setCountryCode(e.target.value)}
                      placeholder="Country (US, IN)"
                      className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
                    />
                    <input
                      value={language}
                      onChange={(e) => setLanguage(e.target.value)}
                      placeholder="Lang (en, fr)"
                      className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
                    />
                  </div>
                  <input
                    value={minCitations}
                    onChange={(e) => setMinCitations(e.target.value)}
                    placeholder="Min citations (e.g. 25)"
                    className="w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-800"
                  />
                  <button
                    type="button"
                    onClick={() => runSearch(1)}
                    className="w-full rounded-xl bg-lri-600 py-2 text-xs font-medium text-white hover:bg-lri-700"
                  >
                    Apply Filters
                  </button>
                </aside>
              )}

              <div className={showFilters && category === "papers" ? "lg:col-span-9 space-y-4" : "lg:col-span-12 space-y-4"}>
                {/* Optional Opt-In Research Evidence Overview */}
                {category === "papers" && query.trim() && works.length > 0 && (
                  <div className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="text-xs font-medium text-slate-600 dark:text-slate-300">
                        Optional Evidence Synthesis over Top Retrieved Works
                      </div>
                      <button
                        type="button"
                        onClick={generateOverview}
                        disabled={overviewLoading}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-lri-50 px-3 py-1.5 text-xs font-medium text-lri-700 hover:bg-lri-100 dark:bg-lri-900/40 dark:text-blue-300"
                      >
                        {overviewLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
                        {overview ? "Refresh Overview" : "Synthesize Evidence Overview"}
                      </button>
                    </div>

                    {overview && (
                      <div className="mt-3 space-y-2 border-t border-slate-100 pt-3 text-sm dark:border-slate-800">
                        <p className="leading-relaxed text-slate-800 dark:text-slate-200">{overview.ai_interpretation}</p>
                        <div className="flex flex-wrap gap-2 text-xs">
                          {overview.cited_works.slice(0, 5).map((cw) => (
                            <button
                              key={cw.id}
                              type="button"
                              onClick={() => setInspectWorkId(cw.id)}
                              className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-1 text-slate-700 hover:bg-lri-50 dark:bg-slate-800 dark:text-slate-300"
                            >
                              [{cw.id}] {cw.year || "n.d."}
                              {cw.doi_url && <ExternalLink className="h-2.5 w-2.5" />}
                            </button>
                          ))}
                        </div>
                        <p className="text-[11px] text-amber-700 dark:text-amber-300">{overview.epistemic_notice}</p>
                      </div>
                    )}
                  </div>
                )}

                {worksError && <div className="rounded-xl bg-rose-50 p-4 text-sm text-rose-700">{worksError}</div>}

                {loadingWorks ? (
                  <div className="flex items-center justify-center py-16 text-slate-500">
                    <Loader2 className="mr-2 h-5 w-5 animate-spin" /> Running hybrid scholarly retrieval...
                  </div>
                ) : category === "papers" ? (
                  works.length === 0 ? (
                    <div className="rounded-2xl border border-dashed border-slate-300 p-12 text-center text-sm text-slate-500 dark:border-slate-700">
                      No works matched your query and filters.
                    </div>
                  ) : (
                    <div className="space-y-4">
                      {works.map((w) => (
                        <WorkCard
                          key={w.id}
                          work={w}
                          onInspect={(id) => setInspectWorkId(id)}
                          onFindSimilar={(item) => {
                            const simQ = item.primary_topic?.display_name || item.keywords?.[0] || item.title.split(" ").slice(0, 5).join(" ");
                            setQuery(simQ);
                            runSearch(1, simQ);
                          }}
                          onSave={handleSaveWork}
                          saved={savedIds.has(w.id)}
                        />
                      ))}

                      {relatedQueries.length > 0 && (
                        <div className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
                          <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">Related Research Queries</div>
                          <div className="mt-2 flex flex-wrap gap-2">
                            {relatedQueries.map((rq) => (
                              <button
                                key={rq}
                                type="button"
                                onClick={() => {
                                  setQuery(rq);
                                  runSearch(1, rq);
                                }}
                                className="rounded-xl border border-slate-200 px-3 py-1.5 text-xs font-medium hover:border-lri-500 hover:bg-lri-50/40 dark:border-slate-700 dark:hover:bg-slate-800"
                              >
                                {rq}
                              </button>
                            ))}
                          </div>
                        </div>
                      )}

                      <div className="flex items-center justify-between pt-2 text-sm">
                        <button
                          type="button"
                          disabled={page <= 1}
                          onClick={() => runSearch(page - 1)}
                          className="rounded-lg border border-slate-200 px-4 py-1.5 disabled:opacity-40 dark:border-slate-800"
                        >
                          Previous
                        </button>
                        <span className="text-xs text-slate-500">Page {page}</span>
                        <button
                          type="button"
                          disabled={works.length < 15}
                          onClick={() => runSearch(page + 1)}
                          className="rounded-lg border border-slate-200 px-4 py-1.5 disabled:opacity-40 dark:border-slate-800"
                        >
                          Next
                        </button>
                      </div>
                    </div>
                  )
                ) : (
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    {entityResults.map((ent) => (
                      <div
                        key={ent.id}
                        className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900"
                      >
                        <div className="font-semibold text-sm">{ent.display_name}</div>
                        <div className="mt-1 text-xs text-slate-500">
                          {ent.works_count.toLocaleString()} works · {ent.cited_by_count.toLocaleString()} citations
                        </div>
                        <button
                          type="button"
                          onClick={() => {
                            setCategory("papers");
                            setQuery(ent.display_name);
                            runSearch(1, ent.display_name, "papers");
                          }}
                          className="mt-3 text-xs font-medium text-lri-600 hover:underline"
                        >
                          Search works →
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {tab === "entities" && <EntitiesExplorer dark={dark} onInspectWork={(id) => setInspectWorkId(id)} />}

        {tab === "federated" && (
          <div className="space-y-6">
            <form onSubmit={runFederated} className="rounded-2xl border border-slate-200 bg-white p-5 space-y-4 dark:border-slate-800 dark:bg-slate-900">
              <div>
                <h2 className="font-editorial text-xl font-semibold">Federated Multi-Provider Search &amp; Deduplication</h2>
                <p className="text-xs text-slate-500">
                  Queries LRI Core Graph, Europe PMC, Crossref, PubMed (NCBI E-utilities), and DataCite simultaneously, preserving provenance and deduplicating DOIs.
                </p>
              </div>
              <div className="flex flex-wrap gap-3 text-xs">
                {["openalex", "europepmc", "crossref", "pubmed", "datacite"].map((p) => (
                  <label key={p} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 dark:border-slate-700">
                    <input
                      type="checkbox"
                      checked={fedProviders.includes(p)}
                      onChange={(e) =>
                        setFedProviders((prev) => (e.target.checked ? [...prev, p] : prev.filter((x) => x !== p)))
                      }
                    />
                    <span className="uppercase font-medium">{p === "openalex" ? "LRI CORE" : p}</span>
                  </label>
                ))}
              </div>
              <div className="flex gap-2">
                <input
                  value={fedQuery}
                  onChange={(e) => setFedQuery(e.target.value)}
                  className="flex-1 rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-sm dark:border-slate-700 dark:bg-slate-800"
                />
                <button
                  type="submit"
                  disabled={fedLoading}
                  className="inline-flex items-center gap-2 rounded-xl bg-lri-600 px-5 py-2.5 text-sm font-medium text-white"
                >
                  {fedLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Database className="h-4 w-4" />}
                  Federate
                </button>
              </div>
            </form>

            {fedData && (
              <div className="space-y-4">
                <div className="flex flex-wrap gap-3 text-xs">
                  <span className="rounded-lg bg-white px-3 py-2 border border-slate-200 dark:bg-slate-900 dark:border-slate-800">
                    Raw: <strong>{fedData.raw_count}</strong> · Deduplicated: <strong>{fedData.deduplicated_count}</strong> · Removed:{" "}
                    <strong>{fedData.duplicates_removed}</strong>
                  </span>
                  {Object.entries(fedData.provider_status || {}).map(([prov, st]: [string, any]) => (
                    <span
                      key={prov}
                      className={`rounded-lg px-3 py-2 border ${
                        st.status === "ok"
                          ? "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/30"
                          : "border-rose-200 bg-rose-50 text-rose-700"
                      }`}
                    >
                      {prov === "openalex" ? "LRI CORE" : prov.toUpperCase()}: {st.status === "ok" ? `${st.count} hits` : "error"}
                    </span>
                  ))}
                </div>
                <div className="space-y-3">
                  {(fedData.results || []).map((w: Work) => (
                    <WorkCard
                      key={w.id}
                      work={w}
                      onInspect={(id) => (id.startsWith("W") ? setInspectWorkId(id) : w.doi ? setInspectWorkId(w.doi) : null)}
                      onSave={handleSaveWork}
                      saved={savedIds.has(w.id)}
                    />
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {tab === "analytics" && <AnalyticsView dark={dark} />}
        {tab === "reviews" && <ReviewStudioView user={user} onRequireAuth={() => setAuthModal(true)} />}
        {tab === "workspace" && (
          <WorkspaceView user={user} onRequireAuth={() => setAuthModal(true)} onInspectWork={(id) => setInspectWorkId(id)} />
        )}
      </main>

      <WorkDossierModal
        workId={inspectWorkId}
        dark={dark}
        onClose={() => setInspectWorkId(null)}
        onSelectWork={(id) => setInspectWorkId(id)}
      />

      {authModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-sm">
          <form
            onSubmit={handleAuthSubmit}
            className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl space-y-4 dark:border-slate-800 dark:bg-slate-900"
          >
            <div className="flex items-center justify-between">
              <h2 className="font-editorial text-xl font-semibold">
                {authMode === "login"
                  ? "Sign in to LRI"
                  : authMode === "register"
                  ? "Create LRI Researcher Account"
                  : authMode === "forgot"
                  ? "Forgot Password"
                  : "Reset Password"}
              </h2>
              <button type="button" onClick={() => setAuthModal(false)} className="text-xs text-slate-500">
                Close
              </button>
            </div>
            {authError && <div className="rounded-lg bg-rose-50 p-2.5 text-xs text-rose-700">{authError}</div>}
            {authNotice && <div className="rounded-lg bg-emerald-50 p-2.5 text-xs text-emerald-700">{authNotice}</div>}
            {authMode === "register" && (
              <>
                <input
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Full name"
                  required
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
                />
                <input
                  value={organization}
                  onChange={(e) => setOrganization(e.target.value)}
                  placeholder="Organization"
                  className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
                />
              </>
            )}
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="Email"
              required
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
            />
            {authMode === "reset" && (
              <input
                value={resetCode}
                onChange={(e) => setResetCode(e.target.value)}
                placeholder="Reset code"
                required
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-sm font-mono dark:border-slate-700 dark:bg-slate-800"
              />
            )}
            {authMode !== "forgot" && (
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={authMode === "reset" ? "New strong password" : "Password"}
                required
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
              />
            )}
            {(authMode === "register" || authMode === "reset") && (
              <div className="grid grid-cols-2 gap-1 text-[11px] text-slate-500">
                <span className={password.length >= 8 ? "text-emerald-600" : ""}>✓ 8+ characters</span>
                <span className={/[A-Z]/.test(password) ? "text-emerald-600" : ""}>✓ Uppercase letter</span>
                <span className={/[a-z]/.test(password) ? "text-emerald-600" : ""}>✓ Lowercase letter</span>
                <span className={/\d/.test(password) && /[^A-Za-z0-9]/.test(password) ? "text-emerald-600" : ""}>
                  ✓ Digit &amp; symbol
                </span>
              </div>
            )}
            <button type="submit" className="w-full rounded-xl bg-lri-600 py-2.5 text-sm font-medium text-white hover:bg-lri-700">
              {authMode === "login"
                ? "Sign In"
                : authMode === "register"
                ? "Register"
                : authMode === "forgot"
                ? "Send Reset Code"
                : "Update Password"}
            </button>
            <div className="flex flex-wrap justify-between gap-2 text-xs text-slate-500">
              {authMode === "login" && (
                <>
                  <button type="button" onClick={() => setAuthMode("register")} className="text-lri-600 hover:underline">
                    Create account
                  </button>
                  <button type="button" onClick={() => setAuthMode("forgot")} className="text-lri-600 hover:underline">
                    Forgot password?
                  </button>
                </>
              )}
              {authMode !== "login" && (
                <button type="button" onClick={() => setAuthMode("login")} className="text-lri-600 hover:underline">
                  Back to Sign in
                </button>
              )}
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
