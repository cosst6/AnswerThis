"use client";

import { forceCenter, forceCollide, forceLink, forceManyBody, forceSimulation, type SimulationNodeDatum } from "d3-force";
import { useMemo, useState } from "react";
import type { GraphResult, GraphNode } from "@/lib/api";

type N = GraphNode & SimulationNodeDatum;
const W = 760;
const H = 420;

const COLOR: Record<GraphNode["role"], string> = {
  center: "#1c1c1a",
  reference: "#2a6fdb",
  citing: "#1d8a5b",
};

// Lay the graph out once (300 steps of a physics simulation), then draw it as SVG.
function layout(g: GraphResult): { nodes: N[]; links: { s: N; t: N }[] } {
  const nodes: N[] = g.nodes.map((n) => ({ ...n }));
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const links = g.edges
    .map((e) => ({ source: byId.get(e.source)!, target: byId.get(e.target)! }))
    .filter((l) => l.source && l.target);
  const center = byId.get(g.center);
  if (center) {
    center.fx = W / 2;
    center.fy = H / 2;
  }
  const sim = forceSimulation(nodes)
    .force("link", forceLink(links).distance(150))
    .force("charge", forceManyBody().strength(-260))
    .force("center", forceCenter(W / 2, H / 2))
    .force("collide", forceCollide(22))
    .stop();
  for (let i = 0; i < 300; i++) sim.tick();
  nodes.forEach((n) => {
    n.x = Math.max(24, Math.min(W - 24, n.x ?? 0));
    n.y = Math.max(24, Math.min(H - 24, n.y ?? 0));
  });
  return { nodes, links: links.map((l) => ({ s: l.source as N, t: l.target as N })) };
}

function radius(n: GraphNode) {
  return n.role === "center" ? 16 : 6 + Math.min(10, Math.log10(1 + n.cited_by) * 3);
}

export default function CitationGraph({ graph }: { graph: GraphResult }) {
  const { nodes, links } = useMemo(() => layout(graph), [graph]);
  const [hover, setHover] = useState<N | null>(null);
  const refs = graph.nodes.filter((n) => n.role === "reference").length;
  const citing = graph.nodes.filter((n) => n.role === "citing").length;

  if (graph.nodes.length <= 1) {
    return <p className="text-sm text-neutral-600">No citation links found for this paper yet (very new papers often have none).</p>;
  }

  return (
    <div>
      <div className="mb-2 flex flex-wrap gap-4 text-xs text-neutral-600">
        <span className="flex items-center gap-1.5"><i className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: COLOR.reference }} /> This paper cites ({refs})</span>
        <span className="flex items-center gap-1.5"><i className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: COLOR.citing }} /> Cites this paper ({citing})</span>
        <span>Bigger dot = cited more often. Click a dot to open the paper.</span>
      </div>
      <div className="relative overflow-hidden rounded-lg border border-neutral-200 bg-white">
        <svg viewBox={`0 0 ${W} ${H}`} className="block h-auto w-full" role="img" aria-label="Citation map">
          {links.map((l, i) => (
            <line key={i} x1={l.s.x} y1={l.s.y} x2={l.t.x} y2={l.t.y} stroke="#d4d4d0" strokeWidth={1.5} />
          ))}
          {nodes.map((n) => (
            <a key={n.id} href={n.url} target="_blank" rel="noreferrer">
              <circle
                cx={n.x}
                cy={n.y}
                r={radius(n) + 4}
                fill="transparent"
                onMouseEnter={() => setHover(n)}
                onMouseLeave={() => setHover(null)}
              />
              <circle cx={n.x} cy={n.y} r={radius(n)} fill={COLOR[n.role]} stroke="#fff" strokeWidth={2} pointerEvents="none" />
            </a>
          ))}
        </svg>
        {hover && (
          <div
            className="pointer-events-none absolute max-w-xs rounded-md bg-neutral-900 px-3 py-2 text-xs text-white shadow-lg"
            style={{ left: `${((hover.x ?? 0) / W) * 100}%`, top: `${((hover.y ?? 0) / H) * 100}%`, transform: "translate(-50%, -115%)" }}
          >
            <div className="font-medium">{hover.title}</div>
            <div className="mt-0.5 text-neutral-300">
              {hover.year ?? "n.d."} · cited {hover.cited_by.toLocaleString()} times{hover.is_preprint ? " · preprint" : ""}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
