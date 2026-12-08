"""Subgraph, node-table, edge-table, and relationship-trace rendering."""

from __future__ import annotations

import html
import io
import json
import math
import re
import unicodedata
from typing import Any, Mapping, Sequence

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

DARK_PALETTE: dict[str, str] = {
    "bg": "#090A0D",
    "surface": "#12141B",
    "surface_alt": "#0E1016",
    "border": "#232734",
    "text": "#F5F6F8",
    "muted": "#9CA3AF",
    "accent": "#E10600",
    "emerald": "#34D399",
    "rose": "#FB7185",
    "amber": "#FBBF24",
    "cyan": "#38BDF8",
}

NODE_STYLE: dict[str, str] = {
    "Driver": "#C084FC",
    "Constructor": "#FBBF24",
    "Race": "#E10600",
    "Circuit": "#38BDF8",
    "Result": "#34D399",
    "Qualifying": "#818CF8",
    "PitStop": "#FB923C",
    "Season": "#9CA3AF",
    "Status": "#2DD4BF",
    "default": "#6B7280",
}

_BAND_ORDER: dict[str, int] = {
    "Race": 0,
    "Circuit": 0,
    "Season": 0,
    "Result": 1,
    "Qualifying": 1,
    "PitStop": 1,
    "Driver": 2,
    "Constructor": 3,
    "Status": 3,
}
_BAND_X_FRACTION: dict[int, float] = {
    0: 0.14,
    1: 0.42,
    2: 0.71,
    3: 0.90,
}


def _safe_script_json(payload: Any) -> str:
    raw = json.dumps(payload, ensure_ascii=False, default=str)
    return raw.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")


def _compact_gp_name(name: str) -> str:
    return re.sub(r"\s+Grand Prix$", " GP", name.strip(), flags=re.IGNORECASE)


def format_node_label(node: Mapping[str, Any]) -> tuple[str, str, str]:
    """Return (primary_label, short_name, subtitle) for one Neo4j evidence node."""
    labels = [str(lbl) for lbl in (node.get("labels") or ())]
    primary = labels[0] if labels else "Node"
    props = node.get("properties") if isinstance(node.get("properties"), Mapping) else {}

    if primary == "Driver":
        full = f"{props.get('forename', '')} {props.get('surname', '')}".strip()
        short = full or str(props.get("code") or props.get("driverRef") or props.get("driverId") or "Driver")
        code = props.get("code")
        sub = str(code) if code and str(code) != "\\N" else (
            f"#{props['driverId']}" if "driverId" in props else ""
        )
        return primary, short, sub

    if primary == "Constructor":
        short = str(props.get("constructor_name") or props.get("name") or props.get("constructorRef") or "Constructor")
        sub = f"#{props['constructorId']}" if "constructorId" in props else ""
        return primary, short, sub

    if primary == "Race":
        year = props.get("year")
        race_name = _compact_gp_name(str(props.get("name") or "Race"))
        short = f"{year} {race_name}".strip() if year is not None else race_name
        sub = str(props.get("date") or "")
        return primary, short, sub

    if primary == "Circuit":
        short = str(props.get("circuit_name") or props.get("name") or "Circuit")
        loc_parts = [str(p) for p in (props.get("circuit_loc"), props.get("circuit_country")) if p]
        sub = ", ".join(loc_parts)
        return primary, short, sub

    if primary == "Result":
        pos = props.get("positionOrder")
        short = f"P{pos}" if pos is not None else f"Result #{props.get('resultId', '')}".strip()
        sub_parts: list[str] = []
        if props.get("grid") is not None:
            sub_parts.append(f"G{props['grid']}")
        if props.get("points") is not None:
            try:
                pts = float(props["points"])
                sub_parts.append(f"{pts:g} pts")
            except (TypeError, ValueError):
                pass
        return primary, short, " • ".join(sub_parts)

    if primary == "Qualifying":
        pos = props.get("position")
        short = f"Q P{pos}" if pos is not None else f"Qual #{props.get('qualifyId', '')}".strip()
        best_q = next((props.get(k) for k in ("q3", "q2", "q1") if props.get(k) and str(props.get(k)) != "\\N"), None)
        return primary, short, str(best_q) if best_q else ""

    if primary == "PitStop":
        stop = props.get("stop")
        short = f"Stop #{stop}" if stop is not None else f"Pit #{props.get('eventId', '')}".strip()
        sub_parts = []
        if props.get("lap") is not None:
            sub_parts.append(f"Lap {props['lap']}")
        if props.get("duration") is not None:
            sub_parts.append(f"{props['duration']}s")
        return primary, short, " • ".join(sub_parts)

    if primary == "Status":
        return primary, str(props.get("status") or f"Status #{props.get('statusId', '')}"), ""

    if primary == "Season":
        return primary, str(props.get("year") or "Season"), ""

    fallback_name = str(props.get("name") or node.get("id") or primary)
    return primary, fallback_name, ""


def _compact_props_preview(props: Mapping[str, Any], max_items: int = 5) -> str:
    parts: list[str] = []
    for key, val in props.items():
        if val is None or val == "\\N":
            continue
        parts.append(f"{key}={val}")
        if len(parts) >= max_items:
            break
    return ", ".join(parts)


def _node_sort_key(node: Mapping[str, Any]) -> tuple[int, str]:
    props = node.get("properties") if isinstance(node.get("properties"), Mapping) else {}
    for key in ("positionOrder", "position", "stop", "lap", "year", "driverId", "resultId"):
        val = props.get(key)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return (int(val), str(node.get("id") or ""))
    return (999999, str(node.get("id") or ""))


def _dedupe_trace_elements(
    trace: Mapping[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    nodes_by_id: dict[str, dict[str, Any]] = {}
    for raw_node in trace.get("nodes") or ():
        if not isinstance(raw_node, Mapping):
            continue
        node_id = str(raw_node.get("id") or "")
        if not node_id or node_id in nodes_by_id:
            continue
        nodes_by_id[node_id] = dict(raw_node)

    edges_by_id: dict[str, dict[str, Any]] = {}
    for idx, raw_edge in enumerate(trace.get("edges") or ()):
        if not isinstance(raw_edge, Mapping):
            continue
        edge_id = str(raw_edge.get("id") or f"edge_{idx}")
        if edge_id in edges_by_id:
            continue
        edges_by_id[edge_id] = dict(raw_edge)
    return list(nodes_by_id.values()), list(edges_by_id.values())


def build_trace_tables(trace: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Build deduplicated node/edge tables and enriched directed relationship statements."""
    if trace is None:
        return None
    nodes, edges = _dedupe_trace_elements(trace)
    node_meta: dict[str, tuple[str, str, str]] = {}
    node_rows: list[dict[str, Any]] = []
    for node in nodes:
        node_id = str(node.get("id") or "")
        primary, short_name, subtitle = format_node_label(node)
        node_meta[node_id] = (primary, short_name, subtitle)
        props = node.get("properties") if isinstance(node.get("properties"), Mapping) else {}
        node_rows.append(
            {
                "id": node_id,
                "labels": ":".join(str(lbl) for lbl in (node.get("labels") or (primary,))),
                "display_name": f"{short_name} ({subtitle})" if subtitle else short_name,
                "details": _compact_props_preview(props),
            }
        )

    edge_rows: list[dict[str, Any]] = []
    statements: list[str] = []
    for edge in edges:
        edge_id = str(edge.get("id") or "")
        rel_type = str(edge.get("type") or "RELATED_TO")
        src_id = str(edge.get("source") or "")
        tgt_id = str(edge.get("target") or "")
        src_lbl, src_name, src_sub = node_meta.get(src_id, ("Node", src_id or "?", ""))
        tgt_lbl, tgt_name, tgt_sub = node_meta.get(tgt_id, ("Node", tgt_id or "?", ""))
        src_desc = f"{src_name} [{src_sub}]" if src_sub else src_name
        tgt_desc = f"{tgt_name} [{tgt_sub}]" if tgt_sub else tgt_name
        edge_rows.append(
            {
                "id": edge_id,
                "source_label": src_lbl,
                "source_name": src_desc,
                "relationship": rel_type,
                "target_label": tgt_lbl,
                "target_name": tgt_desc,
            }
        )
        statements.append(f"({src_lbl}: {src_desc}) -[:{rel_type}]-> ({tgt_lbl}: {tgt_desc})")

    return {
        "node_rows": node_rows,
        "edge_rows": edge_rows,
        "statements": statements,
        "raw_statements": list(trace.get("relationship_statements") or ()),
        "has_graph": bool(node_rows),
    }


def compute_graph_layout(
    nodes: Sequence[Mapping[str, Any]],
    edges: Sequence[Mapping[str, Any]],
    width: float = 960.0,
    height: float = 460.0,
) -> dict[str, tuple[float, float]]:
    """Compute a deterministic pure-Python semantic layered (or circular) layout."""
    del edges  # Layout respects semantic F1 bands with deterministic node sorting.
    node_list = [dict(n) for n in nodes if isinstance(n, Mapping) and n.get("id")]
    if not node_list:
        return {}
    if len(node_list) == 1:
        return {str(node_list[0]["id"]): (width / 2.0, height / 2.0)}

    bands: dict[int, list[dict[str, Any]]] = {0: [], 1: [], 2: [], 3: []}
    unmapped: list[dict[str, Any]] = []
    for node in node_list:
        primary, _, _ = format_node_label(node)
        band = _BAND_ORDER.get(primary)
        if band is None:
            unmapped.append(node)
        else:
            bands[band].append(node)

    # Fallback circular layout if nodes do not map to standard F1 entity roles.
    if unmapped or sum(1 for grp in bands.values() if grp) <= 1 and len(node_list) > 2:
        if unmapped:
            cx, cy = width / 2.0, height / 2.0
            rx, ry = width * 0.36, height * 0.34
            coords: dict[str, tuple[float, float]] = {}
            for idx, node in enumerate(node_list):
                angle = (2.0 * math.pi * idx) / len(node_list) - math.pi / 2.0
                coords[str(node["id"])] = (
                    cx + rx * math.cos(angle),
                    cy + ry * math.sin(angle),
                )
            return coords

    active_bands = [b for b, grp in bands.items() if grp]
    coords = {}
    margin_y = min(64.0, height * 0.13)
    usable_h = max(height * 0.25, height - 2.0 * margin_y)

    # Spread columns cleanly across active bands.
    x_positions: dict[int, float] = {}
    if len(active_bands) == 1:
        x_positions[active_bands[0]] = width / 2.0
    elif len(active_bands) == 2:
        x_positions[active_bands[0]] = width * 0.28
        x_positions[active_bands[1]] = width * 0.72
    else:
        for b in active_bands:
            x_positions[b] = width * _BAND_X_FRACTION[b]

    for band_idx in active_bands:
        grp = sorted(bands[band_idx], key=_node_sort_key)
        count = len(grp)
        x = x_positions[band_idx]
        if count == 1:
            coords[str(grp[0]["id"])] = (x, height / 2.0)
        else:
            step = usable_h / max(1, count - 1)
            jitter_mag = min(18.0, width * 0.018)
            for idx, node in enumerate(grp):
                # Subtle horizontal stagger on dense middle bands keeps edge labels legible.
                x_jitter = 0.0
                if count > 10 and band_idx == 1:
                    x_jitter = -jitter_mag if idx % 2 == 0 else jitter_mag
                coords[str(node["id"])] = (x + x_jitter, margin_y + idx * step)
    return coords


def _scaled_canvas_height(nodes: Sequence[Mapping[str, Any]], base_height: float) -> float:
    band_counts: dict[int, int] = {}
    for node in nodes:
        primary, _, _ = format_node_label(node)
        band = _BAND_ORDER.get(primary, 1)
        band_counts[band] = band_counts.get(band, 0) + 1
    max_col = max(band_counts.values(), default=1)
    if max_col <= 9:
        return base_height
    return max(base_height, max_col * 46.0 + 110.0)


def render_interactive_subgraph_html(
    trace: Mapping[str, Any] | None,
    *,
    height: int = 480,
) -> str | None:
    """Render a zero-CDN interactive inline SVG/JS subgraph viewer for Streamlit."""
    if trace is None:
        return None
    nodes, edges = _dedupe_trace_elements(trace)
    if not nodes:
        return None

    svg_width = 980.0
    svg_height = _scaled_canvas_height(nodes, float(height))
    positions = compute_graph_layout(nodes, edges, width=svg_width, height=svg_height)

    present_labels: list[str] = []
    node_payload: list[dict[str, Any]] = []
    for node in nodes:
        node_id = str(node["id"])
        primary, short_name, subtitle = format_node_label(node)
        if primary not in present_labels:
            present_labels.append(primary)
        x, y = positions.get(node_id, (svg_width / 2.0, svg_height / 2.0))
        color = NODE_STYLE.get(primary, NODE_STYLE["default"])
        props = dict(node.get("properties") or {}) if isinstance(node.get("properties"), Mapping) else {}
        node_payload.append(
            {
                "id": node_id,
                "label": primary,
                "labels": [str(lbl) for lbl in (node.get("labels") or (primary,))],
                "title": short_name,
                "subtitle": subtitle,
                "color": color,
                "x": round(x, 2),
                "y": round(y, 2),
                "properties": props,
            }
        )

    edge_payload: list[dict[str, Any]] = []
    for idx, edge in enumerate(edges):
        src = str(edge.get("source") or "")
        tgt = str(edge.get("target") or "")
        if src not in positions or tgt not in positions:
            continue
        edge_payload.append(
            {
                "id": str(edge.get("id") or f"e{idx}"),
                "source": src,
                "target": tgt,
                "type": str(edge.get("type") or "RELATED_TO"),
            }
        )

    legend_pills = "".join(
        f'<span class="legend-chip"><span class="legend-dot" style="background:{html.escape(NODE_STYLE.get(lbl, NODE_STYLE["default"]))};"></span>{html.escape(lbl)}</span>'
        for lbl in present_labels
    )

    graph_json = _safe_script_json(
        {
            "width": svg_width,
            "height": svg_height,
            "nodes": node_payload,
            "edges": edge_payload,
        }
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; }}
  html, body {{
    margin: 0;
    padding: 0;
    width: 100%;
    height: 100%;
    overflow: hidden;
    background: #0D0F18;
    color: #F4F6FB;
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  }}
  .canvas-shell {{
    position: relative;
    width: 100%;
    height: {int(height)}px;
    border: 2px solid #343D5E;
    border-radius: 0px;
    background-color: #0B0D12;
    background-image:
      radial-gradient(ellipse 75% 45% at 50% 0%, rgba(255, 255, 255, 0.045), transparent 72%);
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.06), 0 12px 30px rgba(0, 0, 0, 0.42);
    border-radius: 14px;
    overflow: hidden;
  }}
  .kerb-strip {{
    display: none;
  }}
  .toolbar {{
    position: absolute;
    top: 10px;
    left: 10px;
    right: 10px;
    z-index: 5;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    pointer-events: none;
  }}
  .legend, .controls {{
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    background: rgba(18, 20, 27, 0.80);
    backdrop-filter: blur(14px);
    -webkit-backdrop-filter: blur(14px);
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 10px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.05), 0 8px 20px rgba(0, 0, 0, 0.35);
    padding: 6px 10px;
    pointer-events: auto;
  }}
  .legend-chip {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 11px;
    font-weight: 600;
    color: #F5F6F8;
  }}
  .legend-dot {{
    width: 8px;
    height: 8px;
    border-radius: 999px;
    display: inline-block;
  }}
  .count-pill {{
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 11px;
    color: #9CA3AF;
    margin-right: 4px;
  }}
  .ctrl-btn {{
    background: rgba(255, 255, 255, 0.05);
    color: #F5F6F8;
    border: 1px solid rgba(255, 255, 255, 0.14);
    border-radius: 7px;
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 11px;
    font-weight: 600;
    padding: 4px 9px;
    cursor: pointer;
    transition: border-color 140ms ease, background-color 140ms ease, transform 100ms ease;
  }}
  .ctrl-btn:hover {{
    border-color: #38BDF8;
    background: rgba(56, 189, 248, 0.12);
    color: #FFFFFF;
  }}
  .ctrl-btn:active {{
    transform: scale(0.96);
  }}
  svg {{
    width: 100%;
    height: 100%;
    display: block;
    cursor: grab;
    user-select: none;
  }}
  svg.panning {{ cursor: grabbing; }}
  .node-group {{ cursor: pointer; }}
  .node-group.dimmed {{ opacity: 0.22; }}
  .edge-group.dimmed {{ opacity: 0.14; }}
  .tooltip {{
    position: absolute;
    display: none;
    z-index: 20;
    max-width: 280px;
    background: rgba(15, 17, 23, 0.92);
    backdrop-filter: blur(14px);
    border: 1px solid rgba(56, 189, 248, 0.45);
    border-radius: 10px;
    padding: 9px 11px;
    font-size: 11px;
    line-height: 1.45;
    pointer-events: none;
    box-shadow: 0 12px 28px rgba(0, 0, 0, 0.55);
  }}
  .inspector {{
    position: absolute;
    bottom: 10px;
    left: 10px;
    max-width: 520px;
    z-index: 6;
    background: rgba(18, 20, 27, 0.80);
    backdrop-filter: blur(14px);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 10px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.05), 0 8px 20px rgba(0, 0, 0, 0.35);
    padding: 7px 11px;
    font-size: 11px;
    color: #D1D5DB;
  }}
</style>
</head>
<body>
<div class="canvas-shell" id="shell">
  <div class="kerb-strip"></div>
  <div class="toolbar">
    <div class="legend">{legend_pills}</div>
    <div class="controls">
      <span class="count-pill">{len(node_payload)} NODES · {len(edge_payload)} EDGES</span>
      <button class="ctrl-btn" id="zoomIn" title="Zoom in">+</button>
      <button class="ctrl-btn" id="zoomOut" title="Zoom out">-</button>
      <button class="ctrl-btn" id="resetView" title="Reset view">RESET</button>
    </div>
  </div>
  <svg id="graphSvg" viewBox="0 0 {int(svg_width)} {int(min(svg_height, 560))}">
    <defs>
      <marker id="arrowHead" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto">
        <rect x="0" y="0" width="7" height="6" fill="#64748B"></rect>
      </marker>
      <marker id="arrowActive" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto">
        <rect x="0" y="0" width="7" height="6" fill="#00E5FF"></rect>
      </marker>
    </defs>
    <g id="viewport"></g>
  </svg>
  <div class="tooltip" id="tooltip"></div>
  <div class="inspector" id="inspector">Hover a node for Neo4j properties · Drag nodes or pan canvas · Click node to isolate paths</div>
</div>
<script>
(function() {{
  const DATA = {graph_json};
  const svg = document.getElementById("graphSvg");
  const viewport = document.getElementById("viewport");
  const tooltip = document.getElementById("tooltip");
  const inspector = document.getElementById("inspector");
  const NS = "http://www.w3.org/2000/svg";

  const nodesMap = new Map();
  DATA.nodes.forEach(n => nodesMap.set(n.id, Object.assign({{}}, n)));
  const edges = DATA.edges.map(e => Object.assign({{}}, e));

  let scale = Math.min(1.0, (svg.viewBox.baseVal.height || 480) / DATA.height);
  let tx = (DATA.width * (1 - scale)) / 2;
  let ty = 12;
  let focusedNodeId = null;
  let draggingNode = null;
  let panning = false;
  let panStart = {{x: 0, y: 0}};

  function applyTransform() {{
    viewport.setAttribute("transform", `translate(${{tx.toFixed(1)}}, ${{ty.toFixed(1)}}) scale(${{scale.toFixed(3)}})`);
  }}

  function svgPoint(clientX, clientY) {{
    const rect = svg.getBoundingClientRect();
    const vb = svg.viewBox.baseVal;
    const vx = ((clientX - rect.left) / rect.width) * vb.width;
    const vy = ((clientY - rect.top) / rect.height) * vb.height;
    return {{ x: (vx - tx) / scale, y: (vy - ty) / scale }};
  }}

  function makeEl(tag, attrs, parent) {{
    const el = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {{}})) {{
      el.setAttribute(k, String(v));
    }}
    if (parent) parent.appendChild(el);
    return el;
  }}

  const edgeEls = [];
  const edgeLayer = makeEl("g", {{id: "edgeLayer"}}, viewport);
  const nodeLayer = makeEl("g", {{id: "nodeLayer"}}, viewport);

  function edgePathGeometry(e) {{
    const s = nodesMap.get(e.source);
    const t = nodesMap.get(e.target);
    const dx = t.x - s.x;
    const dy = t.y - s.y;
    const dist = Math.hypot(dx, dy) || 1;
    const ux = dx / dist;
    const uy = dy / dist;
    const padS = 54;
    const padT = 58;
    const sx = s.x + ux * Math.min(padS, dist * 0.35);
    const sy = s.y + uy * Math.min(22, dist * 0.35);
    const ex = t.x - ux * Math.min(padT, dist * 0.35);
    const ey = t.y - uy * Math.min(22, dist * 0.35);
    const cx = (sx + ex) / 2 - uy * 14;
    const cy = (sy + ey) / 2 + ux * 14;
    return {{
      d: `M ${{sx.toFixed(1)}} ${{sy.toFixed(1)}} Q ${{cx.toFixed(1)}} ${{cy.toFixed(1)}} ${{ex.toFixed(1)}} ${{ey.toFixed(1)}}`,
      mx: (sx + 2 * cx + ex) / 4,
      my: (sy + 2 * cy + ey) / 4,
    }};
  }}

  edges.forEach((e, idx) => {{
    const g = makeEl("g", {{class: "edge-group"}}, edgeLayer);
    const path = makeEl("path", {{
      fill: "none",
      stroke: "#475569",
      "stroke-width": "1.6",
      "marker-end": "url(#arrowHead)",
    }}, g);
    const pillWidth = Math.max(54, e.type.length * 5.8 + 10);
    const pill = makeEl("rect", {{
      width: pillWidth,
      height: 16,
      rx: 6,
      fill: "#12141B",
      stroke: "#2A2F3D",
      "stroke-width": "1",
    }}, g);
    const label = makeEl("text", {{
      fill: "#9CA3AF",
      "font-size": "8.5",
      "font-family": "ui-monospace, Menlo, Consolas, monospace",
      "text-anchor": "middle",
      "dominant-baseline": "middle",
    }}, g);
    label.textContent = e.type;
    edgeEls.push({{edge: e, g, path, pill, label, pillWidth}});
  }});

  function updateEdgePositions() {{
    edgeEls.forEach(item => {{
      const geom = edgePathGeometry(item.edge);
      item.path.setAttribute("d", geom.d);
      item.pill.setAttribute("x", (geom.mx - item.pillWidth / 2).toFixed(1));
      item.pill.setAttribute("y", (geom.my - 8).toFixed(1));
      item.label.setAttribute("x", geom.mx.toFixed(1));
      item.label.setAttribute("y", (geom.my + 0.5).toFixed(1));
    }});
  }}

  const nodeEls = new Map();
  DATA.nodes.forEach(n => {{
    const g = makeEl("g", {{class: "node-group"}}, nodeLayer);
    const boxW = Math.min(188, Math.max(114, Math.max(n.title.length, n.subtitle.length) * 6.8 + 28));
    const boxH = n.subtitle ? 44 : 34;
    makeEl("rect", {{
      x: -boxW / 2, y: -boxH / 2, width: boxW, height: boxH, rx: 9,
      fill: "#12141B", stroke: n.color, "stroke-width": "1.35",
    }}, g);
    makeEl("rect", {{
      x: -boxW / 2 + 1, y: -boxH / 2 + 6, width: 3.5, height: boxH - 12, rx: 2,
      fill: n.color,
    }}, g);
    const tag = makeEl("text", {{
      x: -boxW / 2 + 13, y: -boxH / 2 + 11,
      fill: n.color, "font-size": "8.5", "font-weight": "700",
      "letter-spacing": "0.06em",
    }}, g);
    tag.textContent = n.label.toUpperCase();
    const title = makeEl("text", {{
      x: -boxW / 2 + 13, y: n.subtitle ? 3 : 6,
      fill: "#F4F6FB", "font-size": "11", "font-weight": "700",
    }}, g);
    title.textContent = n.title.length > 23 ? n.title.slice(0, 22) + "…" : n.title;
    if (n.subtitle) {{
      const sub = makeEl("text", {{
        x: -boxW / 2 + 13, y: 15,
        fill: "#9BA7C9", "font-size": "9.2",
        "font-family": "ui-monospace, Menlo, Consolas, monospace",
      }}, g);
      sub.textContent = n.subtitle.length > 26 ? n.subtitle.slice(0, 25) + "…" : n.subtitle;
    }}

    g.addEventListener("mouseenter", (evt) => showTooltip(evt, n));
    g.addEventListener("mousemove", (evt) => moveTooltip(evt));
    g.addEventListener("mouseleave", () => {{ tooltip.style.display = "none"; }});
    g.addEventListener("mousedown", (evt) => {{
      evt.stopPropagation();
      draggingNode = {{ id: n.id, moved: false, startX: evt.clientX, startY: evt.clientY }};
    }});
    g.addEventListener("click", (evt) => {{
      evt.stopPropagation();
      if (draggingNode && draggingNode.moved) return;
      focusedNodeId = (focusedNodeId === n.id) ? null : n.id;
      applyFocus();
    }});

    nodeEls.set(n.id, g);
  }});

  function updateNodeTransforms() {{
    nodesMap.forEach((n, id) => {{
      const g = nodeEls.get(id);
      if (g) g.setAttribute("transform", `translate(${{n.x.toFixed(1)}}, ${{n.y.toFixed(1)}})`);
    }});
  }}

  function showTooltip(evt, n) {{
    tooltip.replaceChildren();
    const header = document.createElement("div");
    header.style.fontWeight = "700";
    header.style.color = n.color;
    header.style.marginBottom = "4px";
    header.textContent = `${{n.label}}: ${{n.title}}`;
    tooltip.appendChild(header);
    const entries = Object.entries(n.properties || {{}}).slice(0, 8);
    if (!entries.length) {{
      const empty = document.createElement("div");
      empty.style.color = "#9CA3AF";
      empty.textContent = "No additional properties";
      tooltip.appendChild(empty);
    }} else {{
      entries.forEach(([k, v]) => {{
        const row = document.createElement("div");
        row.style.fontFamily = "ui-monospace, Menlo, Consolas, monospace";
        row.textContent = `${{k}}: ${{v}}`;
        tooltip.appendChild(row);
      }});
    }}
    tooltip.style.display = "block";
    moveTooltip(evt);
  }}

  function moveTooltip(evt) {{
    const shellRect = document.getElementById("shell").getBoundingClientRect();
    const left = Math.min(shellRect.width - 290, Math.max(10, evt.clientX - shellRect.left + 12));
    const top = Math.min(shellRect.height - 130, Math.max(46, evt.clientY - shellRect.top + 12));
    tooltip.style.left = left + "px";
    tooltip.style.top = top + "px";
  }}

  function applyFocus() {{
    if (!focusedNodeId) {{
      nodeEls.forEach(g => g.classList.remove("dimmed"));
      edgeEls.forEach(item => {{
        item.g.classList.remove("dimmed");
        item.path.setAttribute("stroke", "#475569");
        item.path.setAttribute("marker-end", "url(#arrowHead)");
      }});
      inspector.textContent = "Hover a node for Neo4j properties · Drag nodes or pan canvas · Click node to isolate paths";
      return;
    }}
    const connected = new Set([focusedNodeId]);
    const relNotes = [];
    edgeEls.forEach(item => {{
      const match = item.edge.source === focusedNodeId || item.edge.target === focusedNodeId;
      if (match) {{
        connected.add(item.edge.source);
        connected.add(item.edge.target);
        item.g.classList.remove("dimmed");
        item.path.setAttribute("stroke", "#38BDF8");
        item.path.setAttribute("marker-end", "url(#arrowActive)");
        const s = nodesMap.get(item.edge.source);
        const t = nodesMap.get(item.edge.target);
        relNotes.push(`${{s.title}} -[:${{item.edge.type}}]-> ${{t.title}}`);
      }} else {{
        item.g.classList.add("dimmed");
        item.path.setAttribute("stroke", "#475569");
        item.path.setAttribute("marker-end", "url(#arrowHead)");
      }}
    }});
    nodeEls.forEach((g, id) => {{
      if (connected.has(id)) g.classList.remove("dimmed");
      else g.classList.add("dimmed");
    }});
    const fn = nodesMap.get(focusedNodeId);
    inspector.textContent = `${{fn.label}}: ${{fn.title}} · ` + (relNotes.slice(0, 3).join(" | ") || "Isolated node");
  }}

  svg.addEventListener("mousedown", (evt) => {{
    if (draggingNode) return;
    panning = true;
    panStart = {{ x: evt.clientX, y: evt.clientY, tx, ty }};
    svg.classList.add("panning");
  }});

  window.addEventListener("mousemove", (evt) => {{
    if (draggingNode) {{
      if (Math.hypot(evt.clientX - draggingNode.startX, evt.clientY - draggingNode.startY) > 3) {{
        draggingNode.moved = true;
      }}
      const pt = svgPoint(evt.clientX, evt.clientY);
      const n = nodesMap.get(draggingNode.id);
      if (n) {{
        n.x = pt.x;
        n.y = pt.y;
        updateNodeTransforms();
        updateEdgePositions();
      }}
      return;
    }}
    if (panning) {{
      const rect = svg.getBoundingClientRect();
      const vb = svg.viewBox.baseVal;
      tx = panStart.tx + ((evt.clientX - panStart.x) / rect.width) * vb.width;
      ty = panStart.ty + ((evt.clientY - panStart.y) / rect.height) * vb.height;
      applyTransform();
    }}
  }});

  window.addEventListener("mouseup", () => {{
    draggingNode = null;
    panning = false;
    svg.classList.remove("panning");
  }});

  svg.addEventListener("click", () => {{
    if (focusedNodeId) {{
      focusedNodeId = null;
      applyFocus();
    }}
  }});

  svg.addEventListener("wheel", (evt) => {{
    evt.preventDefault();
    const factor = evt.deltaY < 0 ? 1.1 : 0.9;
    scale = Math.min(2.4, Math.max(0.42, scale * factor));
    applyTransform();
  }}, {{ passive: false }});

  document.getElementById("zoomIn").addEventListener("click", () => {{
    scale = Math.min(2.4, scale * 1.15);
    applyTransform();
  }});
  document.getElementById("zoomOut").addEventListener("click", () => {{
    scale = Math.max(0.42, scale * 0.85);
    applyTransform();
  }});
  document.getElementById("resetView").addEventListener("click", () => {{
    DATA.nodes.forEach(orig => {{
      const n = nodesMap.get(orig.id);
      if (n) {{ n.x = orig.x; n.y = orig.y; }}
    }});
    scale = Math.min(1.0, (svg.viewBox.baseVal.height || 480) / DATA.height);
    tx = (DATA.width * (1 - scale)) / 2;
    ty = 12;
    focusedNodeId = null;
    updateNodeTransforms();
    updateEdgePositions();
    applyFocus();
    applyTransform();
  }});

  updateNodeTransforms();
  updateEdgePositions();
  applyTransform();
}})();
</script>
</body>
</html>"""


def render_subgraph_matplotlib(
    trace: Mapping[str, Any] | None,
    *,
    figsize: tuple[float, float] = (10.5, 5.4),
    dark: bool = True,
) -> Figure | None:
    """Render a deterministic Matplotlib figure of the retrieval trace subgraph."""
    if trace is None:
        return None
    nodes, edges = _dedupe_trace_elements(trace)
    if not nodes:
        return None

    bg = DARK_PALETTE["bg"] if dark else "#FFFFFF"
    card_bg = DARK_PALETTE["surface"] if dark else "#F8FAFC"
    fg = DARK_PALETTE["text"] if dark else "#0F172A"
    muted = DARK_PALETTE["muted"] if dark else "#475569"
    edge_col = "#64748B" if dark else "#94A3B8"

    canvas_w = 100.0
    base_h = 56.0
    band_counts: dict[int, int] = {}
    for node in nodes:
        primary, _, _ = format_node_label(node)
        b = _BAND_ORDER.get(primary, 1)
        band_counts[b] = band_counts.get(b, 0) + 1
    max_col = max(band_counts.values(), default=1)
    canvas_h = base_h if max_col <= 6 else max(base_h, max_col * 8.0 + 14.0)
    fig_h = figsize[1] if max_col <= 6 else max(figsize[1], min(11.5, max_col * 0.62 + 1.5))

    fig = Figure(figsize=(figsize[0], fig_h), dpi=150, facecolor=bg)
    ax = fig.add_subplot(111)
    ax.set_facecolor(bg)
    ax.axis("off")

    positions = compute_graph_layout(nodes, edges, width=canvas_w, height=canvas_h)

    for edge in edges:
        src = str(edge.get("source") or "")
        tgt = str(edge.get("target") or "")
        if src not in positions or tgt not in positions:
            continue
        x1, y1 = positions[src]
        x2, y2 = positions[tgt]
        arrow = FancyArrowPatch(
            (x1, y1),
            (x2, y2),
            connectionstyle="arc3,rad=0.06",
            arrowstyle="-|>,head_length=5,head_width=3",
            linewidth=1.1,
            color=edge_col,
            alpha=0.82,
            shrinkA=18,
            shrinkB=18,
            zorder=1,
        )
        ax.add_patch(arrow)
        mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        ax.text(
            mx,
            my,
            str(edge.get("type") or ""),
            fontsize=6.5,
            family="monospace",
            color=muted,
            ha="center",
            va="center",
            bbox={"boxstyle": "square,pad=0.18", "facecolor": bg, "edgecolor": "none", "alpha": 0.9},
            zorder=2,
        )

    min_x, max_x = canvas_w, 0.0
    min_y, max_y = canvas_h, 0.0
    present_labels: list[str] = []
    for node in nodes:
        node_id = str(node["id"])
        primary, short_name, subtitle = format_node_label(node)
        if primary not in present_labels:
            present_labels.append(primary)
        color = NODE_STYLE.get(primary, NODE_STYLE["default"])
        x, y = positions.get(node_id, (canvas_w / 2.0, canvas_h / 2.0))
        label_text = f"{primary.upper()}\n{short_name[:22]}"
        if subtitle:
            label_text += f"\n{subtitle[:24]}"
        box_w = min(19.5, max(12.0, max(len(short_name[:22]), len(subtitle[:24])) * 0.68 + 3.6))
        box_h = 5.4 if subtitle else 4.2
        min_x = min(min_x, x - box_w / 2.0 - 1.0)
        max_x = max(max_x, x + box_w / 2.0 + 1.0)
        min_y = min(min_y, y - box_h / 2.0 - 1.0)
        max_y = max(max_y, y + box_h / 2.0 + 1.0)
        patch = FancyBboxPatch(
            (x - box_w / 2.0, y - box_h / 2.0),
            box_w,
            box_h,
            boxstyle="round,pad=0.35,rounding_size=0.9",
            facecolor=card_bg,
            edgecolor=color,
            linewidth=1.35,
            zorder=3,
        )
        ax.add_patch(patch)
        ax.text(
            x,
            y,
            label_text,
            fontsize=6.8,
            family="monospace",
            color=fg,
            ha="center",
            va="center",
            linespacing=1.22,
            zorder=4,
        )

    ax.set_xlim(min(0.0, min_x), max(canvas_w, max_x))
    ax.set_ylim(min(0.0, min_y), max(canvas_h, max_y))
    ax.invert_yaxis()

    template_name = str(trace.get("template_name") or "Neo4j Evidence Subgraph")
    legend_text = "  |  ".join(present_labels)
    ax.set_title(
        f"KNOWLEDGE GRAPH EVIDENCE · {template_name.upper()}",
        fontsize=10.0,
        family="monospace",
        fontweight="bold",
        color=fg,
        loc="left",
        pad=10,
    )
    fig.text(
        0.02,
        0.015,
        f"Nodes: {len(nodes)} · Edges: {len(edges)} · Types: {legend_text}",
        fontsize=7.5,
        family="monospace",
        color=muted,
    )
    fig.subplots_adjust(left=0.02, right=0.98, top=0.90, bottom=0.06)
    return fig


def figure_to_png_bytes(fig: Figure, dpi: int = 160) -> bytes:
    """Render an object-oriented Matplotlib Figure cleanly into PNG bytes."""
    FigureCanvasAgg(fig)
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=dpi, facecolor=fig.get_facecolor())
    return buffer.getvalue()


def render_shap_chart_matplotlib(
    shap_payload: Mapping[str, Any],
    feature_labels: Mapping[str, str] | None = None,
    *,
    top_n: int = 12,
    dark: bool = True,
) -> Figure:
    """Render a diverging horizontal bar chart of local SHAP log-odds contributions."""
    bg = DARK_PALETTE["bg"] if dark else "#FFFFFF"
    panel = DARK_PALETTE["surface"] if dark else "#F8FAFC"
    fg = DARK_PALETTE["text"] if dark else "#0F172A"
    muted = DARK_PALETTE["muted"] if dark else "#475569"
    grid_col = DARK_PALETTE["border"] if dark else "#E2E8F0"

    contributions = list(shap_payload.get("feature_contributions") or ())
    ranked = sorted(
        contributions,
        key=lambda item: abs(float(item.get("shap_value", 0.0))),
        reverse=True,
    )[: max(1, int(top_n))]
    ranked = list(reversed(ranked))

    labels_map = dict(feature_labels or {})
    y_labels: list[str] = []
    values: list[float] = []
    colors: list[str] = []
    for item in ranked:
        feat = str(item.get("feature") or "")
        human = labels_map.get(feat, feat.replace("_", " ").title())
        fval = float(item.get("feature_value", 0.0))
        fval_str = f"{int(fval)}" if fval.is_integer() else f"{fval:.2f}"
        y_labels.append(f"{human}  [{fval_str}]")
        sval = float(item.get("shap_value", 0.0))
        values.append(sval)
        colors.append(DARK_PALETTE["emerald"] if sval >= 0 else DARK_PALETTE["rose"])

    fig = Figure(figsize=(8.6, max(4.2, 0.42 * len(ranked) + 1.6)), dpi=150, facecolor=bg)
    ax = fig.add_subplot(111)
    ax.set_facecolor(panel)

    y_pos = list(range(len(ranked)))
    ax.barh(y_pos, values, color=colors, height=0.62, edgecolor=bg, linewidth=1.2, zorder=3)
    ax.axvline(0.0, color=muted, linestyle="--", linewidth=1.0, zorder=2)
    ax.grid(axis="x", color=grid_col, linestyle=":", linewidth=0.8, zorder=1)

    max_abs = max((abs(v) for v in values), default=0.5)
    pad = max(0.08, max_abs * 0.24)
    ax.set_xlim(-max_abs - pad, max_abs + pad)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(y_labels, fontsize=8.3, family="monospace", color=fg)
    ax.tick_params(axis="x", colors=muted, labelsize=8.0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_color(grid_col)
        ax.spines[spine].set_linewidth(1.0)

    offset = max(0.015, max_abs * 0.03)
    for idx, sval in enumerate(values):
        ha = "left" if sval >= 0 else "right"
        x_txt = sval + offset if sval >= 0 else sval - offset
        ax.text(
            x_txt,
            idx,
            f"{sval:+.3f}",
            va="center",
            ha=ha,
            fontsize=7.8,
            family="monospace",
            color=fg,
            zorder=4,
        )

    base_val = float(shap_payload.get("base_value", 0.0))
    raw_score = float(shap_payload.get("raw_score", 0.0))
    prob = float(shap_payload.get("model_probability", 0.0)) * 100.0
    fig.text(
        0.5,
        0.975,
        "LOCAL SHAP CONTRIBUTIONS (LOG-ODDS)",
        fontsize=10.2,
        family="monospace",
        fontweight="bold",
        color=fg,
        ha="center",
    )
    fig.text(
        0.5,
        0.949,
        f"Model reliance (associative, not causal) · Base: {base_val:+.3f} -> Raw: {raw_score:+.3f} -> P: {prob:.1f}%",
        fontsize=7.8,
        family="monospace",
        color=muted,
        ha="center",
    )
    ax.set_xlabel("SHAP contribution to podium log-odds (green raises, rose lowers)", fontsize=8.0, family="monospace", color=muted)
    fig.tight_layout(rect=(0.02, 0.02, 0.98, 0.91))
    return fig


def render_probability_gauge_html(
    probability: float,
    threshold: float,
    predicted_label: str,
    *,
    actual_outcome: Mapping[str, Any] | None = None,
    model_name: str = "LightGBM",
) -> str:
    """Render a Spatial Swiss probability gauge pinned at the model decision threshold."""
    prob_clamped = max(0.0, min(1.0, float(probability)))
    thresh_clamped = max(0.0, min(1.0, float(threshold)))
    prob_pct = prob_clamped * 100.0
    thresh_pct = thresh_clamped * 100.0
    is_podium = prob_clamped >= thresh_clamped

    badge_bg = "rgba(52, 211, 153, 0.12)" if is_podium else "rgba(255, 255, 255, 0.05)"
    badge_fg = "#6EE7B7" if is_podium else "#D1D5DB"
    badge_border = "rgba(52, 211, 153, 0.42)" if is_podium else "rgba(255, 255, 255, 0.14)"
    fill_grad = (
        "linear-gradient(90deg, #10B981, #34D399)"
        if is_podium
        else "linear-gradient(90deg, #0284C7, #38BDF8)"
    )

    icon_html = (
        '<div aria-hidden="true" style="display:inline-flex;align-items:center;justify-content:center;'
        'width:42px;height:42px;border-radius:10px;background:rgba(52,211,153,0.12);'
        'border:1px solid rgba(52,211,153,0.38);color:#34D399;'
        'font-family:\'JetBrains Mono\',monospace;font-size:13px;font-weight:700;flex-shrink:0;">P1</div>'
        if is_podium
        else '<div aria-hidden="true" style="display:inline-flex;align-items:center;justify-content:center;'
        'width:42px;height:42px;border-radius:10px;background:rgba(255,255,255,0.04);'
        'border:1px solid rgba(255,255,255,0.12);color:#9CA3AF;'
        'font-family:\'JetBrains Mono\',monospace;font-size:11px;font-weight:700;flex-shrink:0;">OUT</div>'
    )

    actual_html = ""
    if actual_outcome is not None:
        pos = actual_outcome.get("position_order")
        pts = actual_outcome.get("points")
        actual_podium = bool(actual_outcome.get("is_podium"))
        matched = actual_podium == is_podium
        match_color = "#34D399" if matched else "#FB7185"
        match_label = "MATCH &#10003;" if matched else "MISS &#10007;"
        pts_text = f"{float(pts):g} pts" if pts is not None else ""
        actual_html = (
            f'<div style="margin-top:10px;padding-top:10px;border-top:1px solid rgba(255,255,255,0.08);font-size:12px;color:#9CA3AF;">'
            f'Post-race actual (excluded from model &amp; LLM): '
            f'<span style="color:#F5F6F8;font-family:\'JetBrains Mono\',ui-monospace,monospace;">'
            f'Actual P{html.escape(str(pos))} · {html.escape(pts_text)} · '
            f'{"Podium" if actual_podium else "Non-Podium"}</span> '
            f'<span style="color:{match_color};font-weight:700;font-family:\'JetBrains Mono\',ui-monospace,monospace;margin-left:6px;">{match_label}</span>'
            f"</div>"
        )

    return f"""
<div style="background:rgba(18,20,27,0.78);backdrop-filter:blur(18px) saturate(140%);border:1px solid rgba(255,255,255,0.09);border-radius:14px;box-shadow:inset 0 1px 0 rgba(255,255,255,0.06),0 12px 30px rgba(0,0,0,0.38);padding:18px 20px;margin-bottom:14px;">
  <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
    <div style="display:flex;align-items:center;gap:14px;">
      {icon_html}
      <div>
        <div style="font-size:11px;letter-spacing:0.06em;text-transform:uppercase;color:#9CA3AF;font-weight:600;font-family:'JetBrains Mono',ui-monospace,monospace;">
          {html.escape(model_name)} PRE-RACE PODIUM PROBABILITY
        </div>
        <div style="font-size:32px;font-weight:700;color:#F5F6F8;font-family:'Space Grotesk',Inter,sans-serif;font-variant-numeric:tabular-nums;letter-spacing:-0.03em;margin-top:1px;">
          {prob_pct:.1f}%
        </div>
      </div>
    </div>
    <div style="text-align:right;">
      <span style="display:inline-block;padding:5px 14px;border-radius:999px;background:{badge_bg};color:{badge_fg};border:1px solid {badge_border};font-size:11.5px;font-weight:600;font-family:'JetBrains Mono',ui-monospace,monospace;letter-spacing:0.04em;">
        {html.escape(predicted_label.upper())}
      </span>
    </div>
  </div>
  <div style="position:relative;margin-top:16px;height:12px;border-radius:999px;background:rgba(255,255,255,0.07);border:1px solid rgba(255,255,255,0.08);">
    <div style="width:{prob_pct:.2f}%;height:100%;border-radius:999px;background:{fill_grad};"></div>
    <div title="Threshold {thresh_pct:.1f}%" style="position:absolute;left:{thresh_pct:.2f}%;top:-6px;bottom:-6px;width:2px;transform:translateX(-50%);background:#E10600;box-shadow:0 0 10px rgba(225,6,0,0.9);border-radius:999px;"></div>
  </div>
  <div style="position:relative;height:30px;font-size:10.5px;color:#9CA3AF;font-family:'JetBrains Mono',ui-monospace,monospace;margin-top:6px;">
    <span style="position:absolute;left:0;top:2px;">0%</span>
    <span style="position:absolute;left:{thresh_pct:.2f}%;top:0;transform:translateX(-50%);display:flex;flex-direction:column;align-items:center;line-height:1.2;white-space:nowrap;color:#FCA5A5;font-weight:600;">
      <span>&#9650;</span>
      <span>THRESHOLD {thresh_pct:.1f}% (&tau; = {thresh_clamped:.2f})</span>
    </span>
    <span style="position:absolute;right:0;top:2px;">100%</span>
  </div>
  {actual_html}
</div>
"""


def format_non_causal_shap_summary(
    prediction_result: Mapping[str, Any],
    feature_labels: Mapping[str, str] | None = None,
) -> str:
    """Format a deterministic non-causal plain-language summary of local SHAP values."""
    prob_pct = float(prediction_result.get("probability", 0.0)) * 100.0
    threshold = float(prediction_result.get("threshold", 0.29))
    predicted_label = str(prediction_result.get("predicted_label") or "")
    shap_block = prediction_result.get("shap") or {}
    labels_map = dict(feature_labels or {})

    def _fmt_contrib(item: Mapping[str, Any], verb: str) -> str:
        feat = str(item.get("feature") or "")
        human = labels_map.get(feat, feat.replace("_", " "))
        fval = float(item.get("feature_value", 0.0))
        fval_str = f"{int(fval)}" if fval.is_integer() else f"{fval:.3g}"
        delta = abs(float(item.get("shap_value", 0.0)))
        return f"{human} ({fval_str}) {verb} {delta:.3f}"

    positives = list(shap_block.get("top_positive_contributors") or ())[:3]
    negatives = list(shap_block.get("top_negative_contributors") or ())[:3]

    parts = [
        f"The saved LightGBM model outputs a {prob_pct:.1f}% pre-race podium probability "
        f"(class: {predicted_label}, threshold {threshold:.2f})."
    ]
    if positives:
        pos_text = "; ".join(_fmt_contrib(item, "added") for item in positives)
        parts.append(f"Largest positive log-odds contributors: {pos_text}.")
    if negatives:
        neg_text = "; ".join(_fmt_contrib(item, "subtracted") for item in negatives)
        parts.append(f"Largest negative log-odds contributors: {neg_text}.")
    parts.append(
        "These SHAP values describe saved-model reliance in log-odds units and do not represent causal effects."
    )
    return " ".join(parts)


def render_sector_race_bar_html(
    answers: Sequence[Mapping[str, Any]],
    display_names: Mapping[str, str] | None = None,
) -> str:
    """Render a 16-bit Purple Sector speed & token bar below a 2-model comparison."""
    if not answers:
        return ""
    entries: list[dict[str, Any]] = []
    grounded_latencies: list[float] = []
    max_latency = 0.0
    max_tokens = 0

    for idx, ans in enumerate(answers):
        model_id = str(ans.get("model_id") or f"model_{idx + 1}")
        label = (display_names or {}).get(model_id, model_id)
        is_grounded = (
            (not bool(ans.get("used_fallback")))
            and (not bool(ans.get("fallback_used")))
            and (not bool(ans.get("error")))
        )
        raw_lat = ans.get("latency_seconds")
        if raw_lat is None:
            raw_lat = ans.get("latency_s")
        lat = (
            float(raw_lat)
            if isinstance(raw_lat, (int, float)) and not isinstance(raw_lat, bool) and raw_lat >= 0
            else None
        )
        out_tok = int(ans.get("output_tokens") or 0)
        in_tok = int(ans.get("input_tokens") or 0)
        if lat is not None:
            max_latency = max(max_latency, lat)
            if is_grounded:
                grounded_latencies.append(lat)
        max_tokens = max(max_tokens, out_tok)
        entries.append(
            {
                "slot": f"CAR {chr(65 + idx)}",
                "label": html.escape(label),
                "is_grounded": is_grounded,
                "latency_s": lat,
                "out_tokens": out_tok,
                "in_tokens": in_tok,
            }
        )

    fastest_grounded = min(grounded_latencies) if grounded_latencies else None
    max_latency_safe = max(max_latency, 0.25)

    rows_html: list[str] = []
    for item in entries:
        lat = item["latency_s"]
        is_purple = (
            item["is_grounded"]
            and fastest_grounded is not None
            and lat is not None
            and abs(lat - fastest_grounded) < 1e-9
        )
        if is_purple:
            badge_text = "PURPLE SECTOR"
            badge_color = "#C084FC"
            bar_color = "#C084FC"
        elif item["is_grounded"]:
            badge_text = "GROUNDED"
            badge_color = DARK_PALETTE["emerald"]
            bar_color = DARK_PALETTE["cyan"]
        else:
            badge_text = "DNF · FALLBACK"
            badge_color = DARK_PALETTE["rose"]
            bar_color = DARK_PALETTE["rose"]

        pct = 12 if lat is None else max(8, min(100, int(round((lat / max_latency_safe) * 100))))
        bar_track = (
            f'<div style="width:110px;height:6px;background:rgba(255,255,255,0.08);'
            f'border-radius:999px;overflow:hidden;border:1px solid rgba(255,255,255,0.06);">'
            f'<div style="width:{pct}%;height:100%;background:{bar_color};border-radius:999px;"></div>'
            f'</div>'
        )
        lat_txt = f"{lat:.2f}s" if lat is not None else "—"
        tok_txt = f"OUT {item['out_tokens']}" if item["is_grounded"] else "FALLBACK"
        rows_html.append(
            '<div style="display:flex;align-items:center;justify-content:space-between;'
            'gap:10px;padding:7px 10px;background:rgba(13,15,21,0.72);'
            'border:1px solid rgba(255,255,255,0.07);border-radius:8px;flex-wrap:wrap;">'
            '<div style="display:flex;align-items:center;gap:8px;min-width:190px;">'
            f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:10px;font-weight:600;color:#94A3B8;letter-spacing:0.06em;">{item["slot"]}</span>'
            f'<span style="font-size:12.5px;font-weight:700;color:#F5F6F8;">{item["label"]}</span>'
            f'<span style="font-family:\'Space Grotesk\',sans-serif;font-size:9px;font-weight:700;letter-spacing:0.07em;padding:2px 8px;'
            f'border-radius:999px;border:1px solid {badge_color};color:{badge_color};background:rgba(9,10,13,0.78);">{badge_text}</span>'
            '</div>'
            '<div style="display:flex;align-items:center;gap:10px;">'
            f'{bar_track}'
            f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:11px;font-variant-numeric:tabular-nums;color:#F5F6F8;min-width:52px;text-align:right;">{lat_txt}</span>'
            f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:11px;font-variant-numeric:tabular-nums;color:#94A3B8;min-width:66px;text-align:right;">{tok_txt}</span>'
            '</div>'
            '</div>'
        )

    header_note = (
        f"FASTEST GROUNDED LAP: {fastest_grounded:.2f}s"
        if fastest_grounded is not None
        else "NO GROUNDED MODEL · ERROR LATENCY EXCLUDED"
    )
    return (
        '<div style="background:rgba(18,20,27,0.78);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);'
        'border:1px solid rgba(255,255,255,0.09);border-radius:12px;padding:10px 12px;'
        'margin:6px 0 8px 0;box-shadow:inset 0 1px 0 rgba(255,255,255,0.06),0 12px 28px rgba(0,0,0,0.34);">'
        '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:7px;gap:8px;flex-wrap:wrap;">'
        '<span style="font-family:\'Space Grotesk\',sans-serif;font-size:10.5px;font-weight:700;letter-spacing:0.08em;color:#C084FC;">'
        'SECTOR TIMING · MODEL RACE'
        '</span>'
        f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:10px;color:#94A3B8;">{header_note}</span>'
        '</div>'
        f'<div style="display:flex;flex-direction:column;gap:6px;">{"".join(rows_html)}</div>'
        '</div>'
    )


def render_pipeline_telemetry_strip_html(turn: Mapping[str, Any]) -> str:
    """Render the 4-stage pixel telemetry bar (PARSE -> NEO4J -> GRAPH -> LLMS) for a turn."""
    status = str(turn.get("status") or "")
    rows = turn.get("rows") or ()
    has_trace = bool(turn.get("trace"))
    answers = turn.get("answers") or ()

    if status == "out_of_scope":
        stages = [
            ("1. PARSE", "REFUSED", DARK_PALETTE["rose"]),
            ("2. NEO4J", "BYPASSED", DARK_PALETTE["muted"]),
            ("3. GRAPH", "BYPASSED", DARK_PALETTE["muted"]),
            ("4. LLMS", "BYPASSED", DARK_PALETTE["muted"]),
        ]
    elif status.startswith("clarify"):
        stages = [
            ("1. PARSE", "CLARIFY", DARK_PALETTE["amber"]),
            ("2. NEO4J", "STANDBY", DARK_PALETTE["muted"]),
            ("3. GRAPH", "STANDBY", DARK_PALETTE["muted"]),
            ("4. LLMS", "STANDBY", DARK_PALETTE["muted"]),
        ]
    elif status == "prediction_view":
        stages = [
            ("1. PARSE", "HANDOFF", DARK_PALETTE["cyan"]),
            ("2. NEO4J", "STANDBY", DARK_PALETTE["muted"]),
            ("3. GRAPH", "STANDBY", DARK_PALETTE["muted"]),
            ("4. LLMS", "STANDBY", DARK_PALETTE["muted"]),
        ]
    elif status == "empty_result":
        stages = [
            ("1. PARSE", "READY", DARK_PALETTE["emerald"]),
            ("2. NEO4J", "0 ROWS", DARK_PALETTE["amber"]),
            ("3. GRAPH", "EMPTY", DARK_PALETTE["muted"]),
            ("4. LLMS", "BYPASSED", DARK_PALETTE["muted"]),
        ]
    elif status == "success":
        grounded_count = sum(
            1
            for ans in answers
            if isinstance(ans, Mapping)
            and (not bool(ans.get("used_fallback")))
            and (not bool(ans.get("fallback_used")))
            and (not bool(ans.get("error")))
        )
        total_ans = len(answers)
        if total_ans == 0:
            llm_state, llm_color = "BYPASSED", DARK_PALETTE["muted"]
        elif grounded_count == total_ans:
            llm_state, llm_color = f"{grounded_count}/{total_ans} OK", DARK_PALETTE["emerald"]
        elif grounded_count > 0:
            llm_state, llm_color = f"{grounded_count}/{total_ans} MIXED", DARK_PALETTE["amber"]
        else:
            llm_state, llm_color = "FALLBACK", DARK_PALETTE["rose"]

        stages = [
            ("1. PARSE", "READY", DARK_PALETTE["emerald"]),
            ("2. NEO4J", f"{len(rows)} ROWS", DARK_PALETTE["emerald"]),
            ("3. GRAPH", "TRACE" if has_trace else "SUMMARY", DARK_PALETTE["cyan"]),
            ("4. LLMS", llm_state, llm_color),
        ]
    else:
        stages = [
            ("1. PARSE", "READY" if not turn.get("error_code") else "ALERT", DARK_PALETTE["amber"]),
            ("2. NEO4J", "ERROR", DARK_PALETTE["rose"]),
            ("3. GRAPH", "BYPASSED", DARK_PALETTE["muted"]),
            ("4. LLMS", "BYPASSED", DARK_PALETTE["muted"]),
        ]

    cells_html: list[str] = []
    for idx, (stage_name, stage_val, stage_color) in enumerate(stages):
        arrow = (
            '<span style="font-family:\'JetBrains Mono\',monospace;font-size:11px;color:#475569;padding:0 2px;">&rsaquo;</span>'
            if idx < len(stages) - 1
            else ""
        )
        cells_html.append(
            f'<div style="display:flex;align-items:center;gap:6px;background:rgba(18,20,27,0.85);'
            f'border:1px solid rgba(255,255,255,0.08);border-left:2.5px solid {stage_color};'
            f'border-radius:999px;padding:3px 9px;">'
            f'<span style="font-family:\'Space Grotesk\',sans-serif;font-size:9.5px;font-weight:600;letter-spacing:0.06em;color:#94A3B8;">{stage_name}</span>'
            f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:10px;font-weight:700;color:{stage_color};">{html.escape(stage_val)}</span>'
            f'</div>{arrow}'
        )

    return (
        '<div style="display:flex;align-items:center;gap:5px;flex-wrap:wrap;'
        'background:rgba(13,15,21,0.74);backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px);'
        'border:1px solid rgba(255,255,255,0.09);border-radius:10px;padding:6px 10px;margin:4px 0 6px 0;">'
        '<span style="font-family:\'Space Grotesk\',sans-serif;font-size:9.5px;font-weight:700;letter-spacing:0.08em;color:#94A3B8;margin-right:4px;">TELEMETRY</span>'
        f'{"".join(cells_html)}'
        '</div>'
    )


CONSTRUCTOR_LIVERY_COLORS: tuple[tuple[str, str], ...] = (
    ("red bull", "#3671C6"),
    ("ferrari", "#DC0000"),
    ("mercedes", "#00D2BE"),
    ("mclaren", "#FF8000"),
    ("aston martin", "#006F62"),
    ("alpine", "#0090FF"),
    ("renault", "#FFD700"),
    ("williams", "#005AFF"),
    ("haas", "#B6BABD"),
    ("alfa romeo", "#900000"),
    ("sauber", "#52E252"),
    ("kick", "#52E252"),
    ("alphatauri", "#4E7C9B"),
    ("toro rosso", "#4E7C9B"),
    ("racing point", "#F596C8"),
    ("force india", "#F596C8"),
    ("lotus", "#FFB800"),
    ("brawn", "#B8F227"),
    ("jordan", "#FFD700"),
    ("benetton", "#00A8E8"),
    ("rb", "#4E7C9B"),
)


def constructor_livery_color(name: str | None) -> str:
    """Return an authentic 16-bit F1 constructor livery hex color."""
    cleaned = str(name or "").strip().lower()
    if not cleaned:
        return "#D91E18"
    best: tuple[int, int, str] | None = None
    for keyword, hex_color in CONSTRUCTOR_LIVERY_COLORS:
        match = re.search(rf"\b{re.escape(keyword)}\b", cleaned)
        if match is None:
            continue
        candidate = (match.start(), -len(keyword), hex_color)
        if best is None or candidate < best:
            best = candidate
    return best[2] if best is not None else "#D91E18"


def render_starting_grid_html(
    grid: Any,
    *,
    qual_position: Any = None,
    grid_penalty: Any = None,
    driver_label: str = "DRIVER",
    constructor_name: str | None = None,
) -> str:
    """Render a 16-bit staggered 2-row F1 starting grid (P1-P20, Pit Lane, penalties)."""
    try:
        grid_val = int(round(float(grid)))
    except (TypeError, ValueError):
        grid_val = 0

    try:
        qual_val = int(round(float(qual_position))) if qual_position is not None else None
    except (TypeError, ValueError):
        qual_val = None

    try:
        penalty_val = int(round(float(grid_penalty))) if grid_penalty is not None else 0
    except (TypeError, ValueError):
        penalty_val = 0

    if penalty_val == 0 and qual_val is not None and grid_val > 0 and qual_val != grid_val:
        penalty_val = grid_val - qual_val

    livery = constructor_livery_color(constructor_name)
    badges: list[tuple[str, str]] = []
    if grid_val == 0:
        badges.append(("PIT LANE START", DARK_PALETTE["amber"]))
    elif 1 <= grid_val <= 2:
        badges.append(("FRONT ROW", DARK_PALETTE["amber"]))
    elif grid_val > 20:
        badges.append((f"BACK OF GRID · P{grid_val}", DARK_PALETTE["rose"]))
    else:
        badges.append((f"GRID P{grid_val}", DARK_PALETTE["cyan"]))

    if penalty_val > 0:
        quali_tag = f" (Q{qual_val}->P{grid_val})" if qual_val else f" (+{penalty_val})"
        badges.append((f"GRID PENALTY +{penalty_val}{quali_tag}", DARK_PALETTE["rose"]))
    elif penalty_val < 0:
        quali_tag = f" (Q{qual_val}->P{grid_val})" if qual_val else f" ({penalty_val})"
        badges.append((f"PROMOTED {abs(penalty_val)}P{quali_tag}", DARK_PALETTE["emerald"]))

    if constructor_name and str(constructor_name).strip():
        badges.append((str(constructor_name).strip().upper(), livery))

    badges_html = "".join(
        f'<span style="font-family:\'Space Grotesk\',sans-serif;font-size:9.5px;font-weight:700;letter-spacing:0.06em;padding:2px 8px;'
        f'border-radius:999px;border:1px solid {color};color:{color};background:rgba(9,10,13,0.78);">{html.escape(text)}</span>'
        for text, color in badges
    )

    def _slot_box(pos: int, *, active: bool, margin_top: int) -> str:
        bg = livery if active else "rgba(18,20,27,0.82)"
        border = "#FBBF24" if active else "rgba(255,255,255,0.10)"
        txt = "#090A0D" if (active and livery in {"#FFD700", "#00D2BE", "#B8F227", "#52E252", "#FFB800", "#B6BABD"}) else ("#FFFFFF" if active else "#94A3B8")
        weight = "700" if active else "500"
        marker = "&#9658; " if active else ""
        return (
            f'<div style="margin-top:{margin_top}px;background:{bg};border:1.5px solid {border};'
            f'border-bottom:none;border-radius:6px 6px 2px 2px;padding:4px 4px;text-align:center;min-width:34px;">'
            f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:10px;font-weight:{weight};color:{txt};">'
            f'{marker}P{pos}</span></div>'
        )

    pairs_html: list[str] = []
    for row_idx in range(10):
        odd_pos = row_idx * 2 + 1
        even_pos = row_idx * 2 + 2
        pairs_html.append(
            '<div style="display:flex;flex-direction:column;gap:4px;">'
            f'{_slot_box(odd_pos, active=(grid_val == odd_pos), margin_top=0)}'
            f'{_slot_box(even_pos, active=(grid_val == even_pos), margin_top=6)}'
            '</div>'
        )

    extra_slot = ""
    if grid_val == 0:
        extra_slot = (
            '<div style="margin-top:8px;padding:4px 10px;background:rgba(251,191,36,0.12);'
            'border:1px solid #FBBF24;border-radius:999px;display:inline-block;">'
            '<span style="font-family:\'Space Grotesk\',sans-serif;font-size:10px;font-weight:700;letter-spacing:0.06em;color:#FBBF24;">'
            '&#9658; PIT LANE BOX (GRID 0)'
            '</span></div>'
        )
    elif grid_val > 20:
        extra_slot = (
            f'<div style="margin-top:8px;padding:4px 10px;background:rgba(251,113,133,0.12);'
            f'border:1px solid #FB7185;border-radius:999px;display:inline-block;">'
            f'<span style="font-family:\'Space Grotesk\',sans-serif;font-size:10px;font-weight:700;letter-spacing:0.06em;color:#FB7185;">'
            f'&#9658; OVERFLOW SLOT P{grid_val}'
            '</span></div>'
        )

    safe_driver = html.escape(str(driver_label or "DRIVER").upper())
    return (
        f'<div style="background:rgba(18,20,27,0.78);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);'
        f'border:1px solid rgba(255,255,255,0.09);border-left:3.5px solid {livery};border-radius:12px;padding:10px 12px;'
        'margin:6px 0 14px 0;box-shadow:inset 0 1px 0 rgba(255,255,255,0.06),0 12px 28px rgba(0,0,0,0.34);">'
        '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px;">'
        f'<span style="font-family:\'Space Grotesk\',sans-serif;font-size:10.5px;font-weight:700;letter-spacing:0.08em;color:#F5F6F8;">STARTING GRID · {safe_driver}</span>'
        f'<div style="display:flex;gap:6px;flex-wrap:wrap;">{badges_html}</div>'
        '</div>'
        '<div style="display:grid;grid-template-columns:repeat(10,minmax(36px,1fr));gap:5px;'
        'padding:8px;background:rgba(11,13,18,0.75);border:1px solid rgba(255,255,255,0.07);border-radius:9px;overflow-x:auto;">'
        f'{"".join(pairs_html)}'
        '</div>'
        f'{extra_slot}'
        '</div>'
    )


def _driver_short_code(name: str) -> str:
    parts = [p for p in str(name or "").strip().split() if p]
    if not parts:
        return "DRV"
    normalized = unicodedata.normalize("NFKD", parts[-1]).encode("ascii", "ignore").decode("ascii")
    surname = re.sub(r"[^A-Za-z0-9]", "", normalized).upper()
    return (surname[:3] or "DRV").ljust(3, " ")


def render_race_timing_tower_html(
    tower_data: Mapping[str, Any],
    *,
    selected_driver_id: int | None = None,
) -> str:
    """Render an F1 broadcast 16-bit Pre-Race Timing Tower for all race entries."""
    entries = list(tower_data.get("entries") or ())
    if not entries:
        return ""
    threshold = float(tower_data.get("threshold") or 0.29)
    thresh_pct = threshold * 100.0
    race_name = html.escape(str(tower_data.get("race_name") or "GRAND PRIX").upper())
    year_val = html.escape(str(tower_data.get("year") or ""))
    above_count = sum(1 for e in entries if float(e.get("probability") or 0.0) >= threshold)
    skipped = int(tower_data.get("skipped") or 0)

    rows_html: list[str] = []
    cutoff_inserted = False
    for entry in entries:
        prob = max(0.0, min(1.0, float(entry.get("probability") or 0.0)))
        if (not cutoff_inserted) and prob < threshold:
            cutoff_inserted = True
            rows_html.append(
                f'<div style="display:flex;align-items:center;gap:8px;margin:5px 0;">'
                f'<div style="flex:1;border-top:1.5px dashed rgba(225,6,0,0.75);"></div>'
                f'<span style="font-family:\'Space Grotesk\',sans-serif;font-size:9.5px;font-weight:700;letter-spacing:0.08em;color:#FF6B6B;white-space:nowrap;">'
                f'CUTOFF &tau; = {thresh_pct:.1f}% (ABOVE = PODIUM FINISH)</span>'
                f'<div style="flex:1;border-top:1.5px dashed rgba(225,6,0,0.75);"></div>'
                f'</div>'
            )

        rank = int(entry.get("rank") or 0)
        did = entry.get("driver_id")
        is_selected = selected_driver_id is not None and did == selected_driver_id
        driver_name = str(entry.get("driver_name") or f"Driver #{did}")
        constructor_name = str(entry.get("constructor_name") or "")
        livery = constructor_livery_color(constructor_name)
        grid = int(entry.get("grid") or 0)
        grid_tag = f"G{grid:02d}" if grid > 0 else "PL "
        code = html.escape(_driver_short_code(driver_name))
        is_podium_pred = prob >= threshold
        bar_color = "#22C55E" if is_podium_pred else "#64748B"
        fill_pct = max(2, min(100, int(round(prob * 100.0))))
        prob_bar = (
            f'<div style="width:96px;height:6px;background:rgba(255,255,255,0.08);'
            f'border-radius:999px;overflow:hidden;border:1px solid rgba(255,255,255,0.06);">'
            f'<div style="width:{fill_pct}%;height:100%;background:{bar_color};border-radius:999px;"></div>'
            f'</div>'
        )
        actual_badge = ""
        act_pos = entry.get("actual_position")
        if act_pos is not None:
            act_color = "#FBBF24" if entry.get("actual_is_podium") else "#94A3B8"
            actual_badge = (
                f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:10px;font-variant-numeric:tabular-nums;'
                f'color:{act_color};min-width:46px;text-align:right;">ACT P{html.escape(str(act_pos))}</span>'
            )

        row_border = "rgba(56,189,248,0.65)" if is_selected else "rgba(255,255,255,0.07)"
        row_bg = "rgba(56,189,248,0.10)" if is_selected else "rgba(13,15,21,0.72)"
        sel_tag = (
            '<span style="font-family:\'Space Grotesk\',sans-serif;font-size:8.5px;font-weight:700;letter-spacing:0.07em;'
            'color:#38BDF8;background:rgba(56,189,248,0.12);border:1px solid rgba(56,189,248,0.35);'
            'border-radius:999px;padding:1px 6px;margin-left:4px;">ACTIVE</span>'
            if is_selected
            else ""
        )
        rows_html.append(
            f'<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;'
            f'padding:6px 10px;background:{row_bg};border:1px solid {row_border};border-left:4px solid {livery};border-radius:8px;">'
            f'<div style="display:flex;align-items:center;gap:8px;min-width:210px;">'
            f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:10.5px;font-weight:700;font-variant-numeric:tabular-nums;color:#FBBF24;min-width:24px;">{rank:02d}</span>'
            f'<span style="font-family:\'Space Grotesk\',sans-serif;font-size:11px;font-weight:700;letter-spacing:0.06em;color:#F5F6F8;min-width:30px;">{code}</span>'
            f'<span style="font-size:12.5px;color:#F5F6F8;font-weight:600;">{html.escape(driver_name)}</span>'
            f'<span style="font-size:11px;color:#94A3B8;">({html.escape(constructor_name)})</span>'
            f'{sel_tag}'
            f'</div>'
            f'<div style="display:flex;align-items:center;gap:9px;">'
            f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:10px;color:#94A3B8;'
            f'background:rgba(9,10,13,0.75);border:1px solid rgba(255,255,255,0.09);border-radius:999px;padding:1px 7px;">{grid_tag}</span>'
            f'{prob_bar}'
            f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:11px;font-weight:700;font-variant-numeric:tabular-nums;color:{bar_color};'
            f'min-width:48px;text-align:right;">{prob * 100:.1f}%</span>'
            f'{actual_badge}'
            f'</div>'
            f'</div>'
        )

    skip_note = f" · {skipped} skipped" if skipped else ""
    return (
        '<div style="background:rgba(18,20,27,0.78);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);'
        'border:1px solid rgba(255,255,255,0.09);border-radius:14px;padding:12px 14px;'
        'margin:8px 0 12px 0;box-shadow:inset 0 1px 0 rgba(255,255,255,0.06),0 14px 32px rgba(0,0,0,0.36);">'
        '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:9px;">'
        f'<span style="font-family:\'Space Grotesk\',sans-serif;font-size:11.5px;font-weight:700;letter-spacing:0.08em;color:#FBBF24;">'
        f'TIMING TOWER · {year_val} {race_name}</span>'
        f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:10.5px;color:#94A3B8;">'
        f'{above_count}/{len(entries)} ABOVE &tau; = {thresh_pct:.1f}%{skip_note}</span>'
        '</div>'
        f'<div style="display:flex;flex-direction:column;gap:5px;">{"".join(rows_html)}</div>'
        '</div>'
    )


def render_ghost_delta_html(
    baseline: Mapping[str, Any],
    current: Mapping[str, Any],
) -> str:
    """Render a Ghost Lap Delta counterfactual comparison bar for What-If mode."""
    base_prob = float(baseline.get("probability") or 0.0) * 100.0
    curr_prob = float(current.get("probability") or 0.0) * 100.0
    delta_pp = curr_prob - base_prob
    base_label = str(baseline.get("predicted_label") or "Unknown")
    curr_label = str(current.get("predicted_label") or "Unknown")
    flipped = base_label.strip().lower() != curr_label.strip().lower()

    if abs(delta_pp) < 0.05:
        delta_color = DARK_PALETTE["muted"]
        delta_txt = "0.0 pp"
    elif delta_pp > 0:
        delta_color = DARK_PALETTE["emerald"]
        delta_txt = f"+{delta_pp:.1f} pp"
    else:
        delta_color = DARK_PALETTE["rose"]
        delta_txt = f"{delta_pp:.1f} pp"

    verdict_badge = (
        f'<span style="font-family:\'Space Grotesk\',sans-serif;font-size:9.5px;font-weight:700;letter-spacing:0.06em;padding:2px 8px;'
        f'border-radius:999px;border:1px solid #FBBF24;color:#FBBF24;background:rgba(251,191,36,0.12);">'
        f'VERDICT FLIPPED: {html.escape(base_label.upper())} &rarr; {html.escape(curr_label.upper())}</span>'
        if flipped
        else f'<span style="font-family:\'Space Grotesk\',sans-serif;font-size:9.5px;font-weight:600;letter-spacing:0.06em;padding:2px 8px;'
        f'border-radius:999px;border:1px solid rgba(255,255,255,0.10);color:#94A3B8;background:rgba(9,10,13,0.75);">VERDICT UNCHANGED</span>'
    )

    grid_shift = ""
    base_grid = baseline.get("grid")
    curr_grid = current.get("grid")
    if base_grid is not None and curr_grid is not None:
        try:
            bg, cg = int(round(float(base_grid))), int(round(float(curr_grid)))
            if bg != cg:
                grid_shift = (
                    f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:10.5px;color:#38BDF8;">'
                    f'GRID G{bg} &rarr; G{cg}</span>'
                )
        except (TypeError, ValueError):
            pass

    base_name = html.escape(str(baseline.get("label") or "Baseline"))
    return (
        '<div style="background:rgba(18,20,27,0.80);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);'
        'border:1px solid rgba(56,189,248,0.40);border-radius:12px;padding:10px 14px;'
        'margin:6px 0 8px 0;box-shadow:inset 0 1px 0 rgba(255,255,255,0.06),0 10px 24px rgba(0,0,0,0.32);">'
        '<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">'
        '<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">'
        '<span style="font-family:\'Space Grotesk\',sans-serif;font-size:10.5px;font-weight:700;letter-spacing:0.08em;color:#38BDF8;">GHOST LAP DELTA</span>'
        f'<span style="font-size:11.5px;color:#94A3B8;">vs {base_name}</span>'
        f'{grid_shift}'
        '</div>'
        f'<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">'
        f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:12px;font-variant-numeric:tabular-nums;color:#CBD5E1;">'
        f'{base_prob:.1f}% &rarr; <strong style="color:#F5F6F8;">{curr_prob:.1f}%</strong></span>'
        f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:11px;font-weight:700;font-variant-numeric:tabular-nums;color:{delta_color};'
        f'background:rgba(9,10,13,0.78);border:1px solid {delta_color};border-radius:999px;padding:2px 9px;">{delta_txt}</span>'
        f'{verdict_badge}'
        '</div>'
        '</div>'
        '</div>'
    )


def render_result_highlight_html(turn: Mapping[str, Any]) -> str:
    """Render result-aware 16-bit Podium Stand or Head-to-Head Duel bar from Neo4j rows."""
    intent = str(turn.get("intent") or "")
    metric = str(turn.get("metric") or "")
    rows = list(turn.get("rows") or ())
    if not rows:
        return ""
    if intent == "race_results" and metric == "podium":
        by_pos: dict[int, Mapping[str, Any]] = {}
        for row in rows:
            if not isinstance(row, Mapping):
                continue
            try:
                pos = int(row.get("position_order") or 0)
            except (TypeError, ValueError):
                pos = 0
            if pos in {1, 2, 3} and pos not in by_pos:
                by_pos[pos] = row
        if not by_pos:
            return ""
        race_title = html.escape(str(rows[0].get("race_name") or "RACE PODIUM").upper())
        race_date = html.escape(str(rows[0].get("race_date") or ""))
        step_specs = (
            (2, "P2", "#C0C7D6", 62),
            (1, "P1", "#FFD700", 82),
            (3, "P3", "#CD7F32", 48),
        )
        steps_html: list[str] = []
        for pos, badge, metal_color, height_px in step_specs:
            row = by_pos.get(pos)
            if row is None:
                continue
            drv = html.escape(str(row.get("driver_name") or f"P{pos}"))
            con = str(row.get("constructor_name") or "")
            livery = constructor_livery_color(con)
            pts = row.get("points")
            pts_txt = f" · {float(pts):g} pts" if isinstance(pts, (int, float)) else ""
            steps_html.append(
                f'<div style="flex:1;min-width:130px;display:flex;flex-direction:column;justify-content:flex-end;">'
                f'<div style="padding:7px 9px;background:rgba(13,15,21,0.80);border:1px solid rgba(255,255,255,0.10);'
                f'border-top:3.5px solid {livery};border-radius:10px 10px 0 0;text-align:center;">'
                f'<div style="font-size:12.5px;font-weight:700;color:#F5F6F8;">{drv}</div>'
                f'<div style="font-size:10.5px;color:#94A3B8;">{html.escape(con)}{pts_txt}</div>'
                f'</div>'
                f'<div style="height:{height_px}px;background:rgba(255,255,255,0.03);border:1px solid {metal_color};'
                f'border-top:1px solid rgba(255,255,255,0.08);border-radius:0 0 10px 10px;display:flex;align-items:center;justify-content:center;">'
                f'<span style="font-family:\'Space Grotesk\',sans-serif;font-size:16px;font-weight:700;letter-spacing:0.06em;color:{metal_color};">{badge}</span>'
                f'</div>'
                f'</div>'
            )

        return (
            '<div style="background:rgba(18,20,27,0.78);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);'
            'border:1px solid rgba(255,255,255,0.09);border-radius:12px;padding:12px 14px;'
            'margin:4px 0 8px 0;box-shadow:inset 0 1px 0 rgba(255,255,255,0.06),0 12px 28px rgba(0,0,0,0.34);">'
            '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:9px;flex-wrap:wrap;gap:6px;">'
            f'<span style="font-family:\'Space Grotesk\',sans-serif;font-size:10.5px;font-weight:700;letter-spacing:0.08em;color:#FBBF24;">PODIUM STAND · {race_title}</span>'
            f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:10px;color:#94A3B8;">{race_date}</span>'
            '</div>'
            f'<div style="display:flex;align-items:flex-end;gap:8px;flex-wrap:wrap;">{"".join(steps_html)}</div>'
            '</div>'
        )

    if intent == "head_to_head" and isinstance(rows[0], Mapping):
        row = rows[0]
        if "driver_a_ahead" not in row or "driver_b_ahead" not in row:
            return ""
        name_a = html.escape(str(row.get("driver_a_name") or "Driver A"))
        name_b = html.escape(str(row.get("driver_b_name") or "Driver B"))
        a_ahead = int(row.get("driver_a_ahead") or 0)
        b_ahead = int(row.get("driver_b_ahead") or 0)
        ties = int(row.get("ties") or 0)
        shared = int(row.get("shared_races") or row.get("shared_qualifying_sessions") or (a_ahead + b_ahead + ties))
        total_decisive = max(1, a_ahead + b_ahead)
        pct_a = max(6, min(94, int(round((a_ahead / total_decisive) * 100)))) if (a_ahead or b_ahead) else 50
        pct_b = 100 - pct_a
        mode_lbl = "QUALIFYING DUEL" if metric == "qualifying" else "RACE FINISHES DUEL"
        return (
            '<div style="background:rgba(18,20,27,0.78);backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px);'
            'border:1px solid rgba(255,255,255,0.09);border-radius:12px;padding:12px 14px;'
            'margin:4px 0 8px 0;box-shadow:inset 0 1px 0 rgba(255,255,255,0.06),0 12px 28px rgba(0,0,0,0.34);">'
            '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:7px;flex-wrap:wrap;gap:6px;">'
            f'<span style="font-family:\'Space Grotesk\',sans-serif;font-size:10.5px;font-weight:700;letter-spacing:0.08em;color:#38BDF8;">HEAD-TO-HEAD · {mode_lbl}</span>'
            f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:10px;color:#94A3B8;">'
            f'{shared} SHARED · {ties} TIES</span>'
            '</div>'
            '<div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:7px;gap:8px;flex-wrap:wrap;">'
            f'<div><span style="font-family:\'JetBrains Mono\',monospace;font-size:15px;font-weight:700;font-variant-numeric:tabular-nums;color:#C084FC;">{a_ahead}</span> '
            f'<span style="font-size:13px;font-weight:700;color:#F5F6F8;">{name_a}</span></div>'
            '<span style="font-family:\'Space Grotesk\',sans-serif;font-size:10px;font-weight:700;letter-spacing:0.1em;color:#FBBF24;">VS</span>'
            f'<div><span style="font-size:13px;font-weight:700;color:#F5F6F8;">{name_b}</span> '
            f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:15px;font-weight:700;font-variant-numeric:tabular-nums;color:#38BDF8;">{b_ahead}</span></div>'
            '</div>'
            '<div style="display:flex;height:9px;border:1px solid rgba(255,255,255,0.10);border-radius:999px;overflow:hidden;background:rgba(9,10,13,0.80);">'
            f'<div style="width:{pct_a}%;background:#C084FC;"></div>'
            '<div style="width:2px;background:#FBBF24;"></div>'
            f'<div style="width:{pct_b}%;background:#38BDF8;"></div>'
            '</div>'
            '</div>'
        )

    return ""

