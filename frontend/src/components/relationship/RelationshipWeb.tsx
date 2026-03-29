import * as d3 from "d3";
import { useEffect, useMemo, useRef, useState } from "react";

import type { Houseguest, Relationship } from "../../types/simulation";
import { RelationshipDetail } from "./RelationshipDetail";

type OverlayMode = "personal_affinity" | "strategic_assessment" | "trust";

interface RelationshipWebProps {
  houseguests: Houseguest[];
  relationships: Relationship[];
}

interface GraphNode extends d3.SimulationNodeDatum {
  id: number;
  name: string;
  status: Houseguest["status"];
  degree: number;
}

interface GraphLink extends d3.SimulationLinkDatum<GraphNode> {
  source: number | GraphNode;
  target: number | GraphNode;
  value: number;
  relationship: Relationship;
}

interface PairAccumulator {
  seasonId: number;
  aId: number;
  bId: number;
  personalSum: number;
  strategicSum: number;
  trustSum: number;
  count: number;
}

const WIDTH = 980;
const HEIGHT = 620;
const SIGNIFICANT_THRESHOLD = 20;

function valueFromMode(relationship: Relationship, mode: OverlayMode): number {
  if (mode === "strategic_assessment") {
    return relationship.strategic_assessment;
  }
  if (mode === "trust") {
    return relationship.trust;
  }
  return relationship.personal_affinity;
}

function colorForValue(value: number): string {
  if (value >= 0) {
    const strength = Math.min(1, value / 100);
    return d3.interpolateRgb("#4f7cac", "#2ec4b6")(strength);
  }
  const strength = Math.min(1, Math.abs(value) / 100);
  return d3.interpolateRgb("#7d3f50", "#f25f5c")(strength);
}

function nodeStroke(status: Houseguest["status"]): string {
  if (status === "evicted") {
    return "#6f7789";
  }
  if (status === "jury") {
    return "#f25f5c";
  }
  return "#2ec4b6";
}

export function RelationshipWeb({ houseguests, relationships }: RelationshipWebProps) {
  const svgRef = useRef<SVGSVGElement | null>(null);
  const [mode, setMode] = useState<OverlayMode>("personal_affinity");
  const [selectedNodeId, setSelectedNodeId] = useState<number | null>(null);
  const [selectedRelationship, setSelectedRelationship] = useState<Relationship | null>(null);
  const houseguestNameById = useMemo(
    () => Object.fromEntries(houseguests.map((houseguest) => [houseguest.id, houseguest.name])),
    [houseguests],
  );

  const graph = useMemo(() => {
    const degreeById: Record<number, number> = {};
    for (const houseguest of houseguests) {
      degreeById[houseguest.id] = 0;
    }

    const pairAccumulator = new Map<string, PairAccumulator>();
    for (const relationship of relationships) {
      if (relationship.houseguest_a_id === relationship.houseguest_b_id) {
        continue;
      }
      const aId = Math.min(relationship.houseguest_a_id, relationship.houseguest_b_id);
      const bId = Math.max(relationship.houseguest_a_id, relationship.houseguest_b_id);
      const key = `${aId}-${bId}`;
      const current = pairAccumulator.get(key);
      if (current === undefined) {
        pairAccumulator.set(key, {
          seasonId: relationship.season_id,
          aId,
          bId,
          personalSum: relationship.personal_affinity,
          strategicSum: relationship.strategic_assessment,
          trustSum: relationship.trust,
          count: 1,
        });
        continue;
      }
      current.personalSum += relationship.personal_affinity;
      current.strategicSum += relationship.strategic_assessment;
      current.trustSum += relationship.trust;
      current.count += 1;
    }

    const links: GraphLink[] = [];
    for (const pair of pairAccumulator.values()) {
      const relationship: Relationship = {
        season_id: pair.seasonId,
        houseguest_a_id: pair.aId,
        houseguest_b_id: pair.bId,
        personal_affinity: pair.personalSum / pair.count,
        strategic_assessment: pair.strategicSum / pair.count,
        trust: pair.trustSum / pair.count,
      };
      const value = valueFromMode(relationship, mode);
      if (Math.abs(value) <= SIGNIFICANT_THRESHOLD) {
        continue;
      }
      links.push({
        source: pair.aId,
        target: pair.bId,
        value,
        relationship,
      });
      degreeById[pair.aId] += 1;
      degreeById[pair.bId] += 1;
    }

    const nodes: GraphNode[] = houseguests.map((houseguest) => ({
      id: houseguest.id,
      name: houseguest.name,
      status: houseguest.status,
      degree: degreeById[houseguest.id] ?? 0,
    }));
    return { nodes, links };
  }, [houseguests, relationships, mode]);

  useEffect(() => {
    if (svgRef.current === null) {
      return;
    }
    const svg = d3.select(svgRef.current);
    svg.selectAll("*").remove();

    const root = svg.append("g");
    const linkLayer = root.append("g");
    const nodeLayer = root.append("g");
    const labelLayer = root.append("g");

    const simulation = d3
      .forceSimulation<GraphNode>(graph.nodes)
      .force(
        "link",
        d3
          .forceLink<GraphNode, GraphLink>(graph.links)
          .id((node) => node.id)
          .distance((link) => 90 - Math.min(40, Math.abs(link.value) * 0.3)),
      )
      .force("charge", d3.forceManyBody().strength(-240))
      .force("center", d3.forceCenter(WIDTH / 2, HEIGHT / 2))
      .force("collision", d3.forceCollide(22));

    const links = linkLayer
      .selectAll("line")
      .data(graph.links)
      .enter()
      .append("line")
      .attr("stroke", (link) => colorForValue(link.value))
      .attr("stroke-width", (link) => 1 + Math.min(6, Math.abs(link.value) / 18))
      .attr("stroke-opacity", 0.9)
      .style("cursor", "pointer")
      .on("click", (_, link) => {
        setSelectedRelationship(link.relationship);
      });

    const nodes = nodeLayer
      .selectAll("circle")
      .data(graph.nodes)
      .enter()
      .append("circle")
      .attr("r", (node) => 7 + Math.min(14, node.degree))
      .attr("fill", "#1f2534")
      .attr("stroke", (node) => nodeStroke(node.status))
      .attr("stroke-width", 2)
      .attr("opacity", (node) => (node.status === "evicted" ? 0.45 : 0.95))
      .style("cursor", "pointer")
      .on("click", (_, node) => {
        setSelectedNodeId((current) => (current === node.id ? null : node.id));
      });

    const labels = labelLayer
      .selectAll("text")
      .data(graph.nodes)
      .enter()
      .append("text")
      .text((node) => node.name)
      .attr("font-size", 10)
      .attr("fill", "#d5d9e3")
      .attr("text-anchor", "middle")
      .attr("pointer-events", "none");

    const drag = d3
      .drag<SVGCircleElement, GraphNode>()
      .on("start", (event, node) => {
        if (!event.active) {
          simulation.alphaTarget(0.3).restart();
        }
        node.fx = node.x;
        node.fy = node.y;
      })
      .on("drag", (event, node) => {
        node.fx = event.x;
        node.fy = event.y;
      })
      .on("end", (event, node) => {
        if (!event.active) {
          simulation.alphaTarget(0);
        }
        node.fx = null;
        node.fy = null;
      });
    nodes.call(drag);

    simulation.on("tick", () => {
      links
        .attr("x1", (link) => (link.source as GraphNode).x ?? 0)
        .attr("y1", (link) => (link.source as GraphNode).y ?? 0)
        .attr("x2", (link) => (link.target as GraphNode).x ?? 0)
        .attr("y2", (link) => (link.target as GraphNode).y ?? 0);
      nodes.attr("cx", (node) => node.x ?? 0).attr("cy", (node) => node.y ?? 0);
      labels.attr("x", (node) => node.x ?? 0).attr("y", (node) => (node.y ?? 0) - 14);
    });

    if (selectedNodeId !== null) {
      links.attr("opacity", (link) => {
        const sourceId = Number((link.source as GraphNode).id);
        const targetId = Number((link.target as GraphNode).id);
        return sourceId === selectedNodeId || targetId === selectedNodeId ? 0.95 : 0.12;
      });
      nodes.attr("opacity", (node) => (node.id === selectedNodeId ? 1 : 0.35));
      labels.attr("opacity", (node) => (node.id === selectedNodeId ? 1 : 0.3));
    }

    return () => {
      simulation.stop();
    };
  }, [graph, selectedNodeId]);

  return (
    <div className="relative space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="panel-subtle">Overlay</span>
        {(["personal_affinity", "strategic_assessment", "trust"] as OverlayMode[]).map((overlay) => (
          <button
            key={overlay}
            type="button"
            onClick={() => setMode(overlay)}
            className={`rounded-md px-3 py-1 text-xs font-semibold ${
              mode === overlay
                ? "border border-[var(--accent-gold)] text-[var(--accent-gold)]"
                : "border border-[var(--line)] text-[var(--text-muted)]"
            }`}
          >
            {overlay.replace("_", " ")}
          </button>
        ))}
      </div>
      <div className="overflow-hidden rounded-xl border border-[var(--line)] bg-[rgba(24,29,41,0.65)]">
        <svg ref={svgRef} viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="h-[560px] w-full" />
      </div>
      <RelationshipDetail
        relationship={selectedRelationship}
        houseguestNameById={houseguestNameById}
        onClose={() => setSelectedRelationship(null)}
      />
    </div>
  );
}
