"use client";

import { useState } from "react";
import CitationGraph from "@/components/CitationGraph";
import { api, type AnswerResult, type GraphResult, type Paper, type SearchResult } from "@/lib/api";

const EXAMPLES = [
  "Does retrieval-augmented generation reduce hallucination?",
  "Vision transformers for plant disease detection",
  "Continuous glucose monitoring forecasting with deep learning",
];

function Badge({ preprint }: { preprint: boolean }) {
  return preprint ? (
    <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-800">Preprint</span>
  ) : (
    <span className="rounded-full bg-sky-100 px-2 py-0.5 text-[11px] font-medium text-sky-800">Published</span>
  );
}

function AnswerPanel({ a, onCite }: { a: AnswerResult; onCite: (n: number) => void }) {
  const s = a.summary;
  return (
    <section className="rounded-xl border border-neutral-200 bg-white p-5 shadow-sm">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-semibold">Answer</h2>
        <span className="text-xs text-neutral-500">
          {a.mode} · {a.seconds}s
        </span>
      </div>
      <p className="leading-7">
        {a.checks.map((c, i) => (
          <span
            key={i}
            className={
              c.status === "supported"
                ? "decoration-emerald-500/70"
                : c.status === "check this"
                  ? "bg-amber-50 decoration-amber-500 underline decoration-wavy underline-offset-4"
                  : "bg-neutral-100"
            }
            title={c.citations.map((x) => `[${x.paper}] similarity ${x.similarity ?? "–"}`).join("  ") || "no citation"}
          >
            {c.sentence.replace(/\s*\[[\d,\s]+\]\.?$/, "")}{" "}
            {c.citations.map((x) => (
              <button
                key={x.paper}
                onClick={() => onCite(x.paper)}
                className={`mx-0.5 rounded px-1 text-xs font-semibold ${x.supported ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"}`}
              >
                {x.paper}
              </button>
            ))}
            .{" "}
          </span>
        ))}
      </p>
      <div className="mt-4 rounded-lg bg-neutral-50 p-3 text-sm">
        <div className="font-medium">Citation check</div>
        <div className="mt-1 text-neutral-700">
          {s.supported} of {s.with_citation} cited sentences are backed by their paper.
          {s.with_citation - s.supported > 0 && " Sentences with a wavy line need a human check."}
        </div>
        <div className="mt-1 text-xs text-neutral-500">
          How it works: a small checking model reads each sentence next to every sentence of the abstract it cites and scores the best match (0 to 1). A score of {s.threshold} or more counts as supported. It is a flag for review, not proof.
        </div>
      </div>
      <div className="mt-3 text-xs text-neutral-500">Papers used: {a.papers.map((p, i) => `[${i + 1}] ${p.title}`).join(" · ")}</div>
    </section>
  );
}

function PaperCard({ p, n, onMap, active }: { p: Paper; n: number; onMap: () => void; active: boolean }) {
  return (
    <li id={`paper-${p.id}`} className={`rounded-xl border bg-white p-4 shadow-sm ${active ? "border-neutral-900" : "border-neutral-200"}`}>
      <div className="flex items-start justify-between gap-3">
        <a href={p.url} target="_blank" rel="noreferrer" className="font-medium leading-snug hover:underline">
          <span className="mr-1.5 text-neutral-400">{n}.</span>
          {p.title}
        </a>
        <Badge preprint={p.is_preprint} />
      </div>
      <div className="mt-1 text-xs text-neutral-500">
        {p.authors.slice(0, 3).join(", ")}
        {p.authors.length > 3 ? " et al." : ""} · {p.year ?? "n.d."} · from {p.source === "arxiv" ? "arXiv" : "OpenAlex"}
        {p.cited_by ? ` · cited ${p.cited_by.toLocaleString()}×` : ""}
        {p.score !== undefined ? ` · match ${p.score.toFixed(2)}` : ""}
      </div>
      <p className="mt-2 line-clamp-3 text-sm text-neutral-700">{p.abstract}</p>
      <button onClick={onMap} className="mt-3 rounded-md border border-neutral-300 px-3 py-1 text-xs font-medium hover:bg-neutral-100">
        Show citation map
      </button>
    </li>
  );
}

export default function Home() {
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState<"" | "search" | "answer" | "graph">("");
  const [err, setErr] = useState("");
  const [res, setRes] = useState<SearchResult | null>(null);
  const [ans, setAns] = useState<AnswerResult | null>(null);
  const [graph, setGraph] = useState<{ paper: Paper; g: GraphResult } | null>(null);

  async function run(query: string) {
    if (query.trim().length < 3) return;
    setQ(query);
    setErr("");
    setAns(null);
    setGraph(null);
    setBusy("search");
    try {
      const r = await api.search(query);
      setRes(r);
      setBusy("answer");
      setAns(await api.answer(query, r.results.map((p) => p.id)));
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy("");
    }
  }

  async function showMap(p: Paper) {
    setBusy("graph");
    setErr("");
    try {
      setGraph({ paper: p, g: await api.graph(p.id) });
      setTimeout(() => document.getElementById("graph")?.scrollIntoView({ behavior: "smooth" }), 50);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy("");
    }
  }

  function jumpTo(n: number) {
    const p = ans?.papers[n - 1];
    if (p) document.getElementById(`paper-${p.id}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  const preprints = res?.results.filter((p) => p.is_preprint).length ?? 0;

  return (
    <main className="mx-auto w-full max-w-4xl px-4 py-10">
      <header className="mb-6">
        <h1 className="text-2xl font-semibold tracking-tight">Paper Map</h1>
        <p className="mt-1 text-neutral-600">
          Search preprints <span className="text-neutral-400">(arXiv)</span> and published papers <span className="text-neutral-400">(OpenAlex)</span> together, get a short answer where every sentence cites a paper, and check whether each citation really supports it.
        </p>
      </header>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          run(q);
        }}
        className="flex gap-2"
      >
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Ask a research question…"
          className="flex-1 rounded-lg border border-neutral-300 bg-white px-4 py-2.5 outline-none focus:border-neutral-900"
          aria-label="Research question"
        />
        <button disabled={!!busy} className="rounded-lg bg-neutral-900 px-5 py-2.5 font-medium text-white disabled:opacity-50">
          {busy === "search" ? "Searching…" : busy === "answer" ? "Writing…" : "Search"}
        </button>
      </form>
      <div className="mt-3 flex flex-wrap gap-2">
        {EXAMPLES.map((e) => (
          <button key={e} onClick={() => run(e)} disabled={!!busy} className="rounded-full border border-neutral-300 bg-white px-3 py-1 text-xs text-neutral-700 hover:bg-neutral-100 disabled:opacity-50">
            {e}
          </button>
        ))}
      </div>

      {err && <div className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">{err}</div>}

      {res && (
        <div className="mt-6 text-sm text-neutral-600">
          Found {res.fetched.arxiv} on arXiv + {res.fetched.openalex} on OpenAlex ({res.fetched.new} new) in {res.seconds}s. Top {res.results.length} by meaning: {preprints} preprints, {res.results.length - preprints} published.
          {res.errors.length > 0 && <span className="text-amber-700"> Could not reach: {res.errors.join(", ")}.</span>}
        </div>
      )}

      <div className="mt-4 space-y-6">
        {busy === "answer" && <div className="h-32 animate-pulse rounded-xl bg-neutral-200/60" />}
        {ans && <AnswerPanel a={ans} onCite={jumpTo} />}

        {graph && (
          <section id="graph" className="rounded-xl border border-neutral-200 bg-white p-5 shadow-sm">
            <div className="mb-3 flex items-start justify-between gap-3">
              <h2 className="text-base font-semibold">Citation map: {graph.paper.title}</h2>
              <button onClick={() => setGraph(null)} className="text-sm text-neutral-500 hover:text-neutral-900" aria-label="Close map">
                ✕
              </button>
            </div>
            <CitationGraph graph={graph.g} />
          </section>
        )}

        {res && (
          <ol className="space-y-3">
            {res.results.map((p, i) => (
              <PaperCard key={p.id} p={p} n={i + 1} onMap={() => showMap(p)} active={graph?.paper.id === p.id} />
            ))}
          </ol>
        )}
      </div>

      <footer className="mt-12 text-xs text-neutral-500">
        Built with Next.js, FastAPI, Postgres + pgvector. Data: arXiv API and OpenAlex. <a className="underline" href="https://github.com/cosst6/answerthis">Source code</a>
      </footer>
    </main>
  );
}
