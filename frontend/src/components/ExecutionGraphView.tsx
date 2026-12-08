import { useEffect, useMemo, useState } from "react";
import {
  Background,
  BackgroundVariant,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import { Eye, EyeOff, Maximize2, Minimize2, X } from "lucide-react";
import type { ExecutionGraph, GraphNode, NodeTrace } from "../types";

interface CustomNodeData extends Record<string, unknown> {
  label: string;
  nodeType: string;
  tierLabel?: string;
  status: "pending" | "running" | "success" | "failed" | "skipped" | "escalated";
  durationMs?: number;
  isEscalation?: boolean;
  isSelected?: boolean;
}

function StatusDot({ status }: { status: CustomNodeData["status"] }) {
  const colorMap: Record<CustomNodeData["status"], string> = {
    pending: "bg-[#636D7B]",
    running: "bg-[#14B8A6] animate-pulse",
    success: "bg-[#22C55E]",
    failed: "bg-[#EF4444]",
    skipped: "bg-[#636D7B]",
    escalated: "bg-[#F59E0B]",
  };
  return <span className={`inline-block h-2 w-2 rounded-full shrink-0 ${colorMap[status]}`} />;
}

function NeuroRouteNode({ data }: NodeProps<Node<CustomNodeData>>) {
  const isSkipped = data.status === "skipped";
  const borderClass = data.isSelected
    ? "border-[#14B8A6] ring-1 ring-[#14B8A6]/40"
    : data.status === "running"
      ? "border-[#14B8A6]"
      : data.status === "failed"
        ? "border-[#EF4444]/80"
        : data.status === "success"
          ? "border-[#303742]"
          : "border-[#232830]";

  return (
    <div
      className={`w-[224px] rounded border ${borderClass} bg-[#111418] px-3 py-2.5 text-left transition-colors ${
        isSkipped ? "opacity-50" : "opacity-100"
      }`}
    >
      <Handle type="target" position={Position.Left} className="!h-2 !w-2 !border-[#303742] !bg-[#161A20]" />
      <div className="flex items-center justify-between gap-1.5">
        <div className="flex items-center gap-1.5 min-w-0">
          <StatusDot status={data.status} />
          <span className="font-mono text-[10px] uppercase tracking-wider text-[#9AA4B2] truncate">
            {data.nodeType}
          </span>
        </div>
        {data.durationMs !== undefined ? (
          <span className="font-mono text-[11px] font-medium text-[#14B8A6] shrink-0">
            {data.durationMs.toFixed(1)}ms
          </span>
        ) : isSkipped ? (
          <span className="font-mono text-[9px] uppercase text-[#636D7B] border border-[#232830] px-1 rounded shrink-0">
            skipped
          </span>
        ) : null}
      </div>
      <div className="mt-1.5 text-[12px] leading-snug font-medium text-[#E6EAF0]">{data.label}</div>
      {data.tierLabel && (
        <div className="mt-1.5 flex items-center justify-between">
          <span className="font-mono text-[10px] uppercase px-1.5 py-0.5 rounded border border-[#232830] bg-[#161A20] text-[#9AA4B2]">
            {data.tierLabel}
          </span>
          {data.isEscalation && (
            <span className="font-mono text-[9px] uppercase text-[#F59E0B]">escalation</span>
          )}
        </div>
      )}
      <Handle type="source" position={Position.Right} className="!h-2 !w-2 !border-[#303742] !bg-[#161A20]" />
    </div>
  );
}

const nodeTypes = { neuroroute: NeuroRouteNode };

function FitController({
  graphId,
  focusIds,
  showSkipped,
  isFullscreen,
}: {
  graphId: string;
  focusIds: string[];
  showSkipped: boolean;
  isFullscreen: boolean;
}) {
  const { fitView } = useReactFlow();
  const focusKey = focusIds.join(",");

  useEffect(() => {
    const timer = window.setTimeout(() => {
      if (focusIds.length > 0 && !showSkipped) {
        fitView({
          nodes: focusIds.map((id) => ({ id })),
          padding: 0.18,
          duration: 180,
        });
      } else {
        fitView({ padding: 0.14, duration: 180 });
      }
    }, 30);
    return () => window.clearTimeout(timer);
  }, [fitView, graphId, focusKey, showSkipped, isFullscreen]);

  return null;
}

interface ExecutionGraphViewProps {
  graph: ExecutionGraph | null;
  traces: NodeTrace[];
  activeNodeIds?: string[];
  executedNodeIds?: string[];
  skippedNodeIds?: string[];
  heightClass?: string;
}

export function ExecutionGraphView({
  graph,
  traces,
  activeNodeIds = [],
  executedNodeIds = [],
  skippedNodeIds = [],
  heightClass = "h-[360px]",
}: ExecutionGraphViewProps) {
  const [showSkipped, setShowSkipped] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  useEffect(() => {
    setSelectedNodeId(null);
  }, [graph?.graph_id]);

  const skippedCount = skippedNodeIds.length;

  const { nodes, edges, focusIds, nodeMap, traceMap } = useMemo(() => {
    const empty = {
      nodes: [] as Node<CustomNodeData>[],
      edges: [] as Edge[],
      focusIds: [] as string[],
      nodeMap: new Map<string, GraphNode>(),
      traceMap: new Map<string, NodeTrace>(),
    };
    if (!graph) return empty;

    const nMap = new Map<string, GraphNode>();
    for (const n of graph.nodes) nMap.set(n.node_id, n);

    const tMap = new Map<string, NodeTrace>();
    for (const t of traces) tMap.set(t.node_id, t);

    const skippedSet = new Set(skippedNodeIds);
    const visibleNodes = showSkipped
      ? graph.nodes
      : graph.nodes.filter((n) => !skippedSet.has(n.node_id) || activeNodeIds.includes(n.node_id));

    const visibleSet = new Set(visibleNodes.map((n) => n.node_id));
    const visibleEdges = graph.edges.filter(
      (e) => visibleSet.has(e.source) && visibleSet.has(e.target),
    );

    // Topological layers on visible graph
    const incomingCount = new Map<string, number>();
    const adj = new Map<string, string[]>();
    for (const n of visibleNodes) {
      incomingCount.set(n.node_id, 0);
      adj.set(n.node_id, []);
    }
    for (const e of visibleEdges) {
      adj.get(e.source)?.push(e.target);
      incomingCount.set(e.target, (incomingCount.get(e.target) ?? 0) + 1);
    }

    const layer = new Map<string, number>();
    const queue: string[] = [];
    for (const n of visibleNodes) {
      if ((incomingCount.get(n.node_id) ?? 0) === 0) {
        layer.set(n.node_id, 0);
        queue.push(n.node_id);
      }
    }

    while (queue.length > 0) {
      const curr = queue.shift()!;
      const currLayer = layer.get(curr) ?? 0;
      for (const nxt of adj.get(curr) ?? []) {
        const nextLayer = Math.max(layer.get(nxt) ?? 0, currLayer + 1);
        layer.set(nxt, nextLayer);
        incomingCount.set(nxt, (incomingCount.get(nxt) ?? 1) - 1);
        if ((incomingCount.get(nxt) ?? 0) <= 0) {
          queue.push(nxt);
        }
      }
    }

    const byLayer = new Map<number, GraphNode[]>();
    for (const n of visibleNodes) {
      const l = layer.get(n.node_id) ?? 0;
      const list = byLayer.get(l) ?? [];
      list.push(n);
      byLayer.set(l, list);
    }

    const rfNodes: Node<CustomNodeData>[] = [];
    for (const [col, group] of byLayer.entries()) {
      group.forEach((n, rowIdx) => {
        const isEsc = Boolean(n.config?.is_escalation || n.config?.is_post_escalation);
        const trace = tMap.get(n.node_id);
        let status: CustomNodeData["status"] = "pending";
        if (activeNodeIds.includes(n.node_id)) {
          status = "running";
        } else if (trace) {
          status =
            trace.status === "failed" ? "failed" : trace.status === "skipped" ? "skipped" : "success";
        } else if (skippedNodeIds.includes(n.node_id)) {
          status = "skipped";
        } else if (executedNodeIds.includes(n.node_id)) {
          status = "success";
        }

        const configTier = typeof n.config?.tier === "string" ? n.config.tier : undefined;
        const tierLabel = configTier
          ? `tier: ${configTier}`
          : n.node_type === "retrieval"
            ? "vector: faiss/numpy"
            : n.node_type === "calculator"
              ? "tool: ast"
              : undefined;

        const yOffset = isEsc && showSkipped ? 140 : rowIdx * 108;
        rfNodes.push({
          id: n.node_id,
          type: "neuroroute",
          position: { x: col * 268, y: yOffset },
          data: {
            label: n.label,
            nodeType: n.node_type,
            tierLabel,
            status,
            durationMs: trace?.duration_ms,
            isEscalation: isEsc,
            isSelected: selectedNodeId === n.node_id,
          },
        });
      });
    }

    const rfEdges: Edge[] = visibleEdges.map((e, idx) => {
      const isCond = e.condition !== "always";
      const targetActive = executedNodeIds.includes(e.target) || activeNodeIds.includes(e.target);
      return {
        id: `e-${idx}-${e.source}-${e.target}`,
        source: e.source,
        target: e.target,
        label: isCond ? e.condition : undefined,
        labelStyle: { fill: "#F59E0B", fontSize: 10, fontFamily: "JetBrains Mono, monospace" },
        labelBgStyle: { fill: "#0B0D10", fillOpacity: 0.9 },
        style: {
          stroke: isCond ? "#F59E0B" : targetActive ? "#14B8A6" : "#303742",
          strokeWidth: targetActive ? 2 : 1.35,
          strokeDasharray: isCond ? "4 4" : undefined,
        },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          width: 14,
          height: 14,
          color: isCond ? "#F59E0B" : targetActive ? "#14B8A6" : "#303742",
        },
      };
    });

    const execFocus =
      executedNodeIds.length > 0
        ? executedNodeIds.filter((id) => visibleSet.has(id))
        : visibleNodes.map((n) => n.node_id);

    return {
      nodes: rfNodes,
      edges: rfEdges,
      focusIds: execFocus,
      nodeMap: nMap,
      traceMap: tMap,
    };
  }, [graph, traces, activeNodeIds, executedNodeIds, skippedNodeIds, showSkipped, selectedNodeId]);

  if (!graph) {
    return (
      <div
        className={`${heightClass} flex items-center justify-center rounded-md border border-[#232830] bg-[#0B0D10] text-[13px] text-[#9AA4B2]`}
      >
        Run a query or select a preset to inspect the dynamically constructed execution graph.
      </div>
    );
  }

  const selectedNode = selectedNodeId ? nodeMap.get(selectedNodeId) : undefined;
  const selectedTrace = selectedNodeId ? traceMap.get(selectedNodeId) : undefined;

  const canvasBlock = (
    <div
      className={`${
        isFullscreen ? "fixed inset-4 z-50 flex flex-col bg-[#111418] border border-[#303742] rounded-md p-3" : "space-y-2"
      }`}
    >
      {/* Graph Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 font-mono text-[11px] text-[#9AA4B2]">
          <span>{nodes.length} visible node{nodes.length === 1 ? "" : "s"}</span>
          {skippedCount > 0 && !showSkipped && (
            <span className="text-[#636D7B]">({skippedCount} skipped hidden)</span>
          )}
          <span className="text-[#636D7B]">· Click any node for trace details</span>
        </div>
        <div className="flex items-center gap-1.5">
          {skippedCount > 0 && (
            <button
              type="button"
              onClick={() => setShowSkipped((prev) => !prev)}
              className={`flex items-center gap-1.5 px-2 py-1 rounded border text-[11px] font-mono transition-colors cursor-pointer ${
                showSkipped
                  ? "border-[#14B8A6]/50 bg-[#14B8A6]/10 text-[#14B8A6]"
                  : "border-[#232830] bg-[#161A20] text-[#9AA4B2] hover:text-[#E6EAF0]"
              }`}
            >
              {showSkipped ? <EyeOff className="h-3 w-3" /> : <Eye className="h-3 w-3" />}
              {showSkipped ? "Hide Skipped" : `Show Skipped (${skippedCount})`}
            </button>
          )}
          <button
            type="button"
            onClick={() => setIsFullscreen((prev) => !prev)}
            className="flex items-center gap-1 px-2 py-1 rounded border border-[#232830] bg-[#161A20] hover:border-[#303742] text-[11px] font-mono text-[#9AA4B2] hover:text-[#E6EAF0] cursor-pointer"
            title={isFullscreen ? "Exit fullscreen" : "Expand graph"}
          >
            {isFullscreen ? <Minimize2 className="h-3 w-3" /> : <Maximize2 className="h-3 w-3" />}
            {isFullscreen ? "Collapse" : "Expand"}
          </button>
        </div>
      </div>

      {/* React Flow Canvas */}
      <div
        className={`${
          isFullscreen ? "flex-1 min-h-0" : heightClass
        } w-full rounded-md border border-[#232830] bg-[#0B0D10] overflow-hidden`}
      >
        <ReactFlowProvider>
          <ReactFlow
            key={`${graph.graph_id}-${showSkipped ? "all" : "exec"}`}
            nodes={nodes}
            edges={edges}
            nodeTypes={nodeTypes}
            onNodeClick={(_ev, node) =>
              setSelectedNodeId((prev) => (prev === node.id ? null : node.id))
            }
            fitView
            fitViewOptions={{ padding: 0.16 }}
            minZoom={0.25}
            maxZoom={1.75}
            proOptions={{ hideAttribution: true }}
            nodesDraggable={false}
            nodesConnectable={false}
            elementsSelectable={true}
          >
            <FitController
              graphId={graph.graph_id}
              focusIds={focusIds}
              showSkipped={showSkipped}
              isFullscreen={isFullscreen}
            />
            <Background variant={BackgroundVariant.Dots} gap={16} size={1} color="#1C2129" />
            <Controls showInteractive={false} />
          </ReactFlow>
        </ReactFlowProvider>
      </div>

      {/* Selected Node Inspector Drawer */}
      {selectedNode && (
        <div className="rounded border border-[#303742] bg-[#0B0D10] p-3 space-y-1.5 text-[12px]">
          <div className="flex items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2 font-mono">
              <span className="text-[#14B8A6] font-semibold">{selectedNode.node_id}</span>
              <span className="text-[#9AA4B2]">{selectedNode.node_type}</span>
              {selectedTrace && (
                <span
                  className={`text-[10px] uppercase px-1.5 py-0.5 rounded border ${
                    selectedTrace.status === "failed"
                      ? "border-[#EF4444]/40 text-[#EF4444]"
                      : selectedTrace.status === "skipped"
                        ? "border-[#303742] text-[#636D7B]"
                        : "border-[#22C55E]/40 text-[#22C55E]"
                  }`}
                >
                  {selectedTrace.status} · {selectedTrace.duration_ms.toFixed(2)}ms
                </span>
              )}
              {typeof selectedTrace?.metadata?.model_id === "string" && (
                <span className="text-[11px] text-[#E6EAF0]">
                  model={selectedTrace.metadata.model_id}
                </span>
              )}
              {typeof selectedTrace?.metadata?.provider === "string" && (
                <span className="text-[11px] text-[#9AA4B2]">
                  provider={selectedTrace.metadata.provider}
                </span>
              )}
            </div>
            <button
              type="button"
              onClick={() => setSelectedNodeId(null)}
              aria-label="Close node details"
              className="text-[#636D7B] hover:text-[#E6EAF0] cursor-pointer"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
          {selectedTrace ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2 font-mono text-[11px] text-[#9AA4B2]">
              <div className="break-words">
                <span className="text-[#636D7B]">IN: </span>
                {selectedTrace.input_summary || "—"}
              </div>
              <div className="break-words">
                <span className="text-[#636D7B]">OUT: </span>
                {selectedTrace.output_summary || "—"}
              </div>
              {selectedTrace.error && (
                <div className="md:col-span-2 text-[#EF4444]">ERR: {selectedTrace.error}</div>
              )}
            </div>
          ) : (
            <div className="font-mono text-[11px] text-[#636D7B]">
              Node not executed in this run (skipped or pending).
            </div>
          )}
        </div>
      )}
    </div>
  );

  return (
    <>
      {isFullscreen && (
        <div
          className="fixed inset-0 z-40 bg-black/75"
          onClick={() => setIsFullscreen(false)}
          aria-hidden="true"
        />
      )}
      {canvasBlock}
    </>
  );
}
