import { useMemo, useState } from "react";
import { Download, Expand, Search } from "lucide-react";
import { EChartBox } from "./EChartBox";
import { Graph3D, type Graph3DEdge, type Graph3DNode } from "./Graph3D";

interface KnowledgeGraphPanelProps {
  nodes: Graph3DNode[];
  edges: Graph3DEdge[];
  dark?: boolean;
  height?: number;
  onExpandNode?: (nodeId: string) => void;
  onInspectNode?: (nodeId: string) => void;
}

const GROUP_HEX: Record<Graph3DNode["group"], string> = {
  target: "#1d63dc",
  citing: "#0d9488",
  reference: "#f59e0b",
  author: "#6366f1",
  keyword: "#10b981",
};

export function KnowledgeGraphPanel({
  nodes,
  edges,
  dark = false,
  height = 300,
  onExpandNode,
  onInspectNode,
}: KnowledgeGraphPanelProps) {
  const [mode, setMode] = useState<"2d" | "3d">("2d");
  const [filterText, setFilterText] = useState("");
  const [groupFilter, setGroupFilter] = useState<string>("all");
  const [selectedNode, setSelectedNode] = useState<Graph3DNode | null>(null);

  const filtered = useMemo(() => {
    const ft = filterText.trim().toLowerCase();
    const fNodes = nodes.filter((n) => {
      const matchGroup = groupFilter === "all" || n.group === groupFilter || n.group === "target";
      const matchText = !ft || n.label.toLowerCase().includes(ft) || n.id.toLowerCase().includes(ft);
      return matchGroup && matchText;
    });
    const idSet = new Set(fNodes.map((n) => n.id));
    const fEdges = edges.filter((e) => idSet.has(e.source) && idSet.has(e.target));
    return { nodes: fNodes, edges: fEdges };
  }, [nodes, edges, filterText, groupFilter]);

  const exportGraphJson = () => {
    const blob = new Blob([JSON.stringify(filtered, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "lri_knowledge_graph.json";
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
            <input
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
              placeholder="Search within graph..."
              className="rounded-lg border border-slate-200 bg-slate-50 py-1 pl-8 pr-2.5 text-xs dark:border-slate-700 dark:bg-slate-800"
            />
          </div>
          <select
            value={groupFilter}
            onChange={(e) => setGroupFilter(e.target.value)}
            className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-800"
          >
            <option value="all">All Nodes ({nodes.length})</option>
            <option value="citing">Citing Works</option>
            <option value="reference">Referenced Works</option>
          </select>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setMode("2d")}
            className={`rounded-lg px-2.5 py-1 text-xs font-medium ${
              mode === "2d" ? "bg-lri-600 text-white" : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
            }`}
          >
            2D Graph
          </button>
          <button
            type="button"
            onClick={() => setMode("3d")}
            className={`rounded-lg px-2.5 py-1 text-xs font-medium ${
              mode === "3d" ? "bg-lri-600 text-white" : "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
            }`}
          >
            3D Explore
          </button>
          <button
            type="button"
            onClick={exportGraphJson}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium dark:border-slate-700"
          >
            <Download className="h-3 w-3" /> JSON
          </button>
        </div>
      </div>

      {mode === "2d" ? (
        <div className="rounded-xl border border-slate-200 dark:border-slate-800">
          <EChartBox
            height={height}
            dark={dark}
            option={{
              tooltip: {
                formatter: (p: any) =>
                  p.dataType === "node"
                    ? `<strong>${p.data.name}</strong><br/>${p.data.meta || ""}`
                    : `${p.data.source} → ${p.data.target}`,
              },
              series: [
                {
                  type: "graph",
                  layout: "force",
                  roam: true,
                  draggable: true,
                  force: { repulsion: 160, edgeLength: 75 },
                  data: filtered.nodes.map((n) => ({
                    id: n.id,
                    name: n.label.length > 42 ? n.label.slice(0, 42) + "…" : n.label,
                    meta: n.meta,
                    symbolSize: n.group === "target" ? 26 : Math.min(22, Math.max(11, Math.log10((n.weight || 1) + 10) * 7)),
                    itemStyle: { color: GROUP_HEX[n.group] || "#1d63dc" },
                    label: { show: n.group === "target", fontSize: 10 },
                  })),
                  links: filtered.edges.map((e) => ({ source: e.source, target: e.target })),
                  lineStyle: { opacity: 0.5, curveness: 0.12 },
                },
              ],
            }}
          />
        </div>
      ) : (
        <Graph3D
          nodes={filtered.nodes}
          edges={filtered.edges}
          height={height}
          dark={dark}
          onNodeClick={(n) => setSelectedNode(n)}
        />
      )}

      {selectedNode && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs dark:border-slate-800 dark:bg-slate-800/60">
          <div>
            <div className="font-semibold text-slate-900 dark:text-white">{selectedNode.label}</div>
            <div className="text-slate-500">{selectedNode.id} · {selectedNode.meta}</div>
          </div>
          <div className="flex gap-2">
            {onExpandNode && selectedNode.id.startsWith("W") && (
              <button
                type="button"
                onClick={() => onExpandNode(selectedNode.id)}
                className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-2.5 py-1 text-white dark:bg-lri-600"
              >
                <Expand className="h-3 w-3" /> Inspect / Expand
              </button>
            )}
            {onInspectNode && selectedNode.id.startsWith("W") && (
              <button
                type="button"
                onClick={() => onInspectNode(selectedNode.id)}
                className="rounded-lg border border-slate-300 px-2.5 py-1 dark:border-slate-700"
              >
                Open Dossier
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
