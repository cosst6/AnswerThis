// In production the page and the API share one address, so the base is "".
// In development set NEXT_PUBLIC_API_BASE=http://localhost:8000
const BASE = process.env.NEXT_PUBLIC_API_BASE ?? "";

export type Paper = {
  id: string;
  source: "arxiv" | "openalex";
  title: string;
  abstract: string;
  authors: string[];
  year: number | null;
  url: string;
  doi: string;
  is_preprint: boolean;
  cited_by: number;
  score?: number;
};

export type SearchResult = {
  query: string;
  results: Paper[];
  fetched: { arxiv: number; openalex: number; new: number };
  errors: string[];
  library: { papers: number; preprints: number };
  seconds: number;
};

export type CitationCheck = { paper: number; similarity: number | null; supported: boolean; note?: string };
export type SentenceCheck = { sentence: string; citations: CitationCheck[]; status: "supported" | "check this" | "no citation" };

export type AnswerResult = {
  query: string;
  answer: string;
  mode: string;
  papers: Paper[];
  checks: SentenceCheck[];
  summary: { sentences: number; with_citation: number; supported: number; threshold: number };
  seconds: number;
};

export type GraphNode = { id: string; title: string; year: number | null; url: string; is_preprint: boolean; cited_by: number; role: "center" | "reference" | "citing" };
export type GraphResult = { center: string; found_in_openalex: boolean; nodes: GraphNode[]; edges: { source: string; target: string }[] };

async function call<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(BASE + path, {
    method: body ? "POST" : "GET",
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const j = await res.json();
      if (typeof j.detail === "string") msg = j.detail;
    } catch {}
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  search: (query: string) => call<SearchResult>("/api/search", { query, k: 12 }),
  answer: (query: string, ids: string[]) => call<AnswerResult>("/api/answer", { query, ids, k: 6 }),
  graph: (id: string) => call<GraphResult>("/api/graph/" + encodeURIComponent(id)),
};
