import { useMemo } from "react";
import {
  Background,
  BackgroundVariant,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import type { ExecutionGraph, NodeTrace } from "../types";

interface CustomNodeData extends Record<string, unknown> {
  label: string;
  nodeType: string;
  status: "pending" | "running" | "success" | "failed" | "skipped" | "escalated";
  durationMs?: number;
  isEscalation?: boolean;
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
  return <span className={`inline-block h-2 w-2 rounded-full ${colorMap[status]}`} />;
}

function NeuroRouteNode({ data }: NodeProps<Node<CustomNodeData>>) {
  const isSkipped = data.status === "skipped";
  const borderClass =
    data.status === "running"
      ? "border-[#14B8A6]"
      : data.status === "failed"
        ? "border-[#EF4444]/70"
        : data.status === "success"
          ? "border-[#303742]"
          : "border-[#232830]";

  return (
    <div
      className={`w-[188px] rounded border ${borderClass} bg-[#111418] px-2.5 py-2 text-left transition-opacity ${
        isSkipped ? "opacity-45" : "opacity-100"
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
          <span className="font-mono text-[10px] text-[#14B8A6] shrink-0">
            {data.durationMs.toFixed(1)}ms
          </span>
        ) : isSkipped ? (
          <span className="font-mono text-[9px] uppercase text-[#636D7B] border border-[#232830] px-1 rounded shrink-0">
            skipped
          </span>
        ) : null}
      </div>
      <div className="mt-1 text-[11px] leading-snug font-medium text-[#E6EAF0]">{data.label}</div>
      <Handle type="source" position={Position.Right} className="!h-2 !w-2 !border-[#303742] !bg-[#161A20]" />
    </div>
  );
}

const nodeTypes = { neuroroute: NeuroRouteNode };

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
  heightClass = "h-[320px]",
}: ExecutionGraphViewProps) {
  const { nodes, edges } = useMemo(() => {
    if (!graph) return { nodes: [], edges: [] };

    const traceMap = new Map<string, NodeTrace>();
    for (const t of traces) traceMap.set(t.node_id, t);

    // Compute topological layers for clean left-to-right layout
    const incomingCount = new Map<string, number>();
    const adj = new Map<string, string[]>();
    for (const n of graph.nodes) {
      incomingCount.set(n.node_id, 0);
      adj.set(n.node_id, []);
    }
    for (const e of graph.edges) {
      adj.get(e.source)?.push(e.target);
      incomingCount.set(e.target, (incomingCount.get(e.target) ?? 0) + 1);
    }

    const layer = new Map<string, number>();
    const queue: string[] = [];
    for (const n of graph.nodes) {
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

    // Group nodes by layer & separate escalation branch cleanly onto row 1
    const byLayer = new Map<number, typeof graph.nodes>();
    for (const n of graph.nodes) {
      const l = layer.get(n.node_id) ?? 0;
      const list = byLayer.get(l) ?? [];
      list.push(n);
      byLayer.set(l, list);
    }

    const rfNodes: Node<CustomNodeData>[] = [];
    for (const [col, group] of byLayer.entries()) {
      group.forEach((n, rowIdx) => {
        const isEsc = Boolean(n.config?.is_escalation || n.config?.is_post_escalation);
        const trace = traceMap.get(n.node_id);
        let status: CustomNodeData["status"] = "pending";
        if (activeNodeIds.includes(n.node_id)) {
          status = "running";
        } else if (trace) {
          status = trace.status === "failed" ? "failed" : trace.status === "skipped" ? "skipped" : "success";
        } else if (skippedNodeIds.includes(n.node_id)) {
          status = "skipped";
        } else if (executedNodeIds.includes(n.node_id)) {
          status = "success";
        }

        const yOffset = isEsc ? 124 : rowIdx * 88;
        rfNodes.push({
          id: n.node_id,
          type: "neuroroute",
          position: { x: col * 224, y: yOffset },
          data: {
            label: n.label,
            nodeType: n.node_type,
            status,
            durationMs: trace?.duration_ms,
            isEscalation: isEsc,
          },
        });
      });
    }

    const rfEdges: Edge[] = graph.edges.map((e, idx) => {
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
          strokeWidth: targetActive ? 1.75 : 1.25,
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

    return { nodes: rfNodes, edges: rfEdges };
  }, [graph, traces, activeNodeIds, executedNodeIds, skippedNodeIds]);

  if (!graph) {
    return (
      <div
        className={`${heightClass} flex items-center justify-center rounded-md border border-[#232830] bg-[#0B0D10] text-[13px] text-[#636D7B]`}
      >
        Run a query to inspect the dynamically constructed execution graph.
      </div>
    );
  }

  return (
    <div className={`${heightClass} w-full rounded-md border border-[#232830] bg-[#0B0D10] overflow-hidden`}>
      <ReactFlow
        key={graph.graph_id}
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        fitView
        fitViewOptions={{ padding: 0.14 }}
        minZoom={0.2}
        maxZoom={1.5}
        proOptions={{ hideAttribution: true }}
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable={true}
      >
        <Background variant={BackgroundVariant.Dots} gap={16} size={1} color="#1C2129" />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}
