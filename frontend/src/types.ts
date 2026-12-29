export type SearchScope = "all" | "title" | "abstract" | "title_and_abstract" | "fulltext_indexed" | "doi";
export type EntityType = "authors" | "sources" | "institutions" | "topics" | "publishers" | "funders";

export interface AuthorRef {
  id?: string;
  display_name: string;
  orcid?: string;
  position?: string;
  institutions?: { id?: string; display_name?: string; country_code?: string; ror?: string }[];
}

export interface Work {
  id: string;
  openalex_url?: string;
  doi?: string | null;
  doi_url?: string | null;
  title: string;
  abstract: string;
  has_abstract: boolean;
  has_fulltext: boolean;
  search_scope: string;
  text_availability_label: string;
  publication_year?: number | null;
  publication_date?: string | null;
  type?: string | null;
  cited_by_count: number;
  referenced_works_count?: number;
  is_retracted?: boolean;
  is_oa: boolean;
  oa_status: string;
  oa_url?: string | null;
  landing_page_url?: string | null;
  source?: { id?: string; display_name?: string; issn_l?: string; type?: string } | null;
  primary_topic?: { id?: string; display_name?: string; field?: string; domain?: string } | null;
  keywords: string[];
  authors: AuthorRef[];
  counts_by_year?: { year: number; cited_by_count: number }[];
  referenced_works?: string[];
  related_works?: string[];
  snippet?: string;
  matched_terms?: string[];
  ranking_signals?: {
    hybrid_score: number;
    lexical_bm25: number;
    semantic_similarity: number;
    freshness: number;
    citation_context: number;
    exact_match_boost: number;
  };
  provenance?: {
    provider: string;
    provider_id?: string;
    retrieved_at?: string;
    alternate_ids?: Record<string, string>;
  };
}

export interface EntityItem {
  id: string;
  openalex_url?: string;
  entity_type: EntityType;
  display_name: string;
  works_count: number;
  cited_by_count: number;
  country_code?: string;
  country_codes?: string[];
  orcid?: string;
  ror?: string;
  issn_l?: string;
  type?: string;
  is_oa?: boolean;
  homepage_url?: string;
  description?: string;
  summary_stats?: { h_index?: number; i10_index?: number; "2yr_mean_citedness"?: number };
  counts_by_year?: { year: number; works_count: number; cited_by_count: number }[];
  last_known_institutions?: { id?: string; display_name?: string; country_code?: string }[];
  domain?: string | { display_name?: string };
  field?: string | { display_name?: string };
  subfield?: string | { display_name?: string };
  host_organization_name?: string;
}

export interface BibliometricsData {
  total_matching_works: number;
  sample_analyzed: number;
  annual_trends: { year: number; count: number }[];
  oa_stats: { status: string; count: number }[];
  country_output: { country_code: string; count: number }[];
  work_types: { type: string; count: number }[];
  citation_distribution: { bucket: string; count: number }[];
  top_authors: { name: string; id?: string; works: number; citations: number }[];
  top_institutions: { name: string; id?: string; country?: string; works: number; citations: number }[];
  top_sources: { name: string; id?: string; works: number; citations: number }[];
  keyword_cooccurrence: {
    nodes: { id: string; label: string; weight: number }[];
    edges: { source: string; target: string; weight: number }[];
  };
  collaboration_network: { edges: { source: string; target: string; weight: number }[] };
  limitations: string[];
}

export interface AIResponse {
  mode: string;
  synthesis_engine: string;
  parsed_query: {
    original_query: string;
    extracted_search_terms: string;
    inferred_filters: Record<string, unknown>;
  };
  verified_metadata: {
    total_matching_works: number;
    verified_facts: string[];
    top_topics: { topic: string; count: number }[];
  };
  ai_interpretation: string;
  epistemic_notice: string;
  cited_works: {
    id: string;
    title: string;
    year?: number;
    doi?: string;
    doi_url?: string;
    cited_by_count: number;
    source?: string;
    is_oa: boolean;
  }[];
}

export interface User {
  id: number;
  email: string;
  full_name: string;
  organization: string;
  role: string;
}

export interface PrismaCounts {
  identified: number;
  duplicates_removed: number;
  screened_title_abstract: number;
  excluded_title_abstract: number;
  full_text_assessed: number;
  included_final: number;
  conflicts_pending: number;
  disclaimer: string;
}

export interface ReviewRecord {
  id: number;
  external_id: string;
  doi?: string;
  title: string;
  abstract: string;
  authors: string[];
  publication_year?: number;
  source_name?: string;
  source_provider: string;
  is_duplicate: boolean;
  stage: string;
  final_decision: string;
  exclusion_reason: string;
  has_conflict: boolean;
  extraction: Record<string, string>;
}
