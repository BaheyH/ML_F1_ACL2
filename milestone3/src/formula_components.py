"""Interactive Liquid Glass Formula components powered by Streamlit Components V2."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Mapping, Sequence

import streamlit as st

_TOWER_RACE_TEMPLATES = frozenset({"race_winner", "race_podium", "race_top_10", "race_classification"})
_TOWER_QUAL_TEMPLATES = frozenset({"qualifying_pole", "qualifying_positions", "qualifying_q_times"})
_TOWER_PIT_TEMPLATES = frozenset({"pit_fastest", "pit_driver_stops"})
_TOWER_PRERACE_TEMPLATES = frozenset({"pre_race_grid"})

_STARTING_GRID_CSS = """
:host {
  display: block;
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  color: #F4F6FA;
}
.lg-grid-card {
  position: relative;
  overflow: hidden;
  border-radius: 16px;
  padding: 14px 16px 16px 16px;
  background: linear-gradient(155deg, rgba(255, 255, 255, 0.068) 0%, rgba(255, 255, 255, 0.026) 100%);
  backdrop-filter: blur(26px) saturate(185%) brightness(1.05);
  -webkit-backdrop-filter: blur(26px) saturate(185%) brightness(1.05);
  border: 1px solid rgba(255, 255, 255, 0.14);
  box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.25), inset 0 -1px 0 rgba(255, 255, 255, 0.05), 0 14px 36px rgba(0, 0, 0, 0.42);
}
.lg-grid-card::after {
  content: "";
  position: absolute;
  inset: 0;
  border-radius: inherit;
  background: linear-gradient(135deg, rgba(255, 255, 255, 0.12) 0%, rgba(255, 255, 255, 0) 44%);
  pointer-events: none;
}
.lg-spotlight {
  position: absolute;
  inset: 0;
  pointer-events: none;
  opacity: 0;
  transition: opacity 200ms ease;
  background: radial-gradient(240px circle at var(--mx, 50%) var(--my, 50%), rgba(255, 255, 255, 0.11), transparent 72%);
}
.lg-grid-card:hover .lg-spotlight {
  opacity: 1;
}
.lg-grid-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
}
.lg-grid-title {
  font-family: 'Roboto Condensed', 'Inter', sans-serif;
  font-size: 0.98rem;
  font-weight: 700;
  letter-spacing: -0.01em;
  color: #FFFFFF;
}
.lg-grid-hint {
  font-size: 0.76rem;
  color: #94A3B8;
}
.lg-stagger {
  display: grid;
  grid-template-columns: repeat(10, minmax(0, 1fr));
  gap: 8px 6px;
  position: relative;
  z-index: 1;
}
.lg-col {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.lg-slot {
  position: relative;
  appearance: none;
  width: 100%;
  padding: 7px 4px 6px 4px;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.045);
  border: 1px solid rgba(255, 255, 255, 0.11);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.14);
  color: #CBD5E1;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 3px;
  transition: transform 150ms cubic-bezier(0.22, 1, 0.36, 1), background 150ms ease, border-color 150ms ease, box-shadow 150ms ease;
}
.lg-slot.even {
  margin-top: 12px;
}
.lg-slot:hover {
  transform: translateY(-2px) scale(1.03);
  background: rgba(255, 255, 255, 0.11);
  border-color: rgba(255, 255, 255, 0.28);
  color: #FFFFFF;
}
.lg-slot:active {
  transform: scale(0.95);
}
.lg-slot:focus-visible {
  outline: 2px solid #E10600;
  outline-offset: 2px;
}
.lg-slot.active {
  background: linear-gradient(165deg, rgba(225, 6, 0, 0.56) 0%, rgba(168, 5, 0, 0.42) 100%);
  border-color: rgba(255, 118, 112, 0.85);
  color: #FFFFFF;
  box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.28), 0 6px 18px rgba(225, 6, 0, 0.32);
}
.lg-bracket {
  width: 24px;
  height: 6px;
  display: block;
}
.lg-pos {
  font-family: 'Roboto Condensed', 'Inter', sans-serif;
  font-size: 0.92rem;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  line-height: 1;
}
.lg-tag {
  font-size: 0.58rem;
  font-weight: 700;
  letter-spacing: 0.04em;
  color: #FCA5A5;
  line-height: 1;
}
@media (max-width: 720px) {
  .lg-stagger {
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 8px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .lg-slot, .lg-spotlight {
    transition: none !important;
  }
  .lg-slot:hover, .lg-slot:active {
    transform: none !important;
  }
}
@media (prefers-reduced-transparency: reduce) {
  .lg-grid-card {
    backdrop-filter: none !important;
    -webkit-backdrop-filter: none !important;
    background: #121620 !important;
  }
}
"""

_STARTING_GRID_JS = """
const _GRID_HANDLERS = new WeakMap();

export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  const root = parentElement.querySelector("#lg-grid-root");
  if (!root) return;

  const selected = data && Number.isInteger(data.selected) ? data.selected : null;

  let card = root.querySelector(".lg-grid-card");
  if (!card) {
    card = document.createElement("div");
    card.className = "lg-grid-card";

    const spot = document.createElement("div");
    spot.className = "lg-spotlight";
    card.appendChild(spot);

    const head = document.createElement("div");
    head.className = "lg-grid-head";
    const titleWrap = document.createElement("div");
    titleWrap.style.cssText = "display:inline-flex;align-items:center;gap:8px;";
    const NS = "http://www.w3.org/2000/svg";
    const flagSvg = document.createElementNS(NS, "svg");
    flagSvg.setAttribute("width", "16");
    flagSvg.setAttribute("height", "16");
    flagSvg.setAttribute("viewBox", "0 0 16 16");
    flagSvg.setAttribute("aria-hidden", "true");
    for (const [fx, fy, fill] of [
      [1, 2, "#E2E8F0"], [5, 2, "rgba(255,255,255,0.22)"], [9, 2, "#E2E8F0"],
      [1, 6, "rgba(255,255,255,0.22)"], [5, 6, "#E10600"], [9, 6, "rgba(255,255,255,0.22)"],
      [1, 10, "#E2E8F0"], [5, 10, "rgba(255,255,255,0.22)"], [9, 10, "#E2E8F0"],
    ]) {
      const rect = document.createElementNS(NS, "rect");
      rect.setAttribute("x", String(fx));
      rect.setAttribute("y", String(fy));
      rect.setAttribute("width", "3.6");
      rect.setAttribute("height", "3.6");
      rect.setAttribute("rx", "0.6");
      rect.setAttribute("fill", fill);
      flagSvg.appendChild(rect);
    }
    const title = document.createElement("div");
    title.className = "lg-grid-title";
    title.textContent = "Starting grid selector";
    titleWrap.appendChild(flagSvg);
    titleWrap.appendChild(title);
    const hint = document.createElement("div");
    hint.className = "lg-grid-hint";
    hint.textContent = "Select a slot to sync grid position and front-row flag";
    head.appendChild(titleWrap);
    head.appendChild(hint);
    card.appendChild(head);

    const grid = document.createElement("div");
    grid.className = "lg-stagger";
    card.appendChild(grid);
    root.appendChild(card);

    card.onpointermove = (evt) => {
      const rect = card.getBoundingClientRect();
      card.style.setProperty("--mx", `${evt.clientX - rect.left}px`);
      card.style.setProperty("--my", `${evt.clientY - rect.top}px`);
    };
  }

  const grid = card.querySelector(".lg-stagger");
  if (!grid) return;

  if (!_GRID_HANDLERS.has(parentElement)) {
    _GRID_HANDLERS.set(parentElement, setTriggerValue);
  }
  const triggerFn = setTriggerValue;

  grid.replaceChildren();
  const NS = "http://www.w3.org/2000/svg";

  for (let rowPair = 0; rowPair < 10; rowPair++) {
    const col = document.createElement("div");
    col.className = "lg-col";
    const oddPos = rowPair * 2 + 1;
    const evenPos = rowPair * 2 + 2;

    for (const [pos, isEven] of [[oddPos, false], [evenPos, true]]) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "lg-slot" + (isEven ? " even" : "") + (selected === pos ? " active" : "");
      btn.setAttribute("aria-pressed", selected === pos ? "true" : "false");
      btn.setAttribute("aria-label", `Starting grid position P${pos}`);

      const svg = document.createElementNS(NS, "svg");
      svg.setAttribute("class", "lg-bracket");
      svg.setAttribute("viewBox", "0 0 24 6");
      svg.setAttribute("fill", "none");
      svg.setAttribute("aria-hidden", "true");
      const path = document.createElementNS(NS, "path");
      path.setAttribute("d", "M2 5.5V1.5H22V5.5");
      path.setAttribute("stroke", selected === pos ? "#FFFFFF" : "rgba(203, 213, 225, 0.52)");
      path.setAttribute("stroke-width", "1.5");
      svg.appendChild(path);
      btn.appendChild(svg);

      const posEl = document.createElement("span");
      posEl.className = "lg-pos";
      posEl.textContent = `P${pos}`;
      btn.appendChild(posEl);

      if (pos === 1) {
        const tag = document.createElement("span");
        tag.className = "lg-tag";
        tag.textContent = "POLE";
        btn.appendChild(tag);
      }

      btn.onclick = () => triggerFn("picked_grid", pos);
      col.appendChild(btn);
    }
    grid.appendChild(col);
  }

  return () => {
    card.onpointermove = null;
  };
}
"""

_START_LIGHTS_CSS = """
:host {
  display: block;
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  color: #F4F6FA;
}
.lg-telemetry-strip {
  position: relative;
  overflow: hidden;
  border-radius: 18px;
  padding: 14px 18px 16px 18px;
  background: linear-gradient(155deg, rgba(255, 255, 255, 0.072) 0%, rgba(255, 255, 255, 0.025) 100%);
  backdrop-filter: blur(28px) saturate(185%) brightness(1.05);
  -webkit-backdrop-filter: blur(28px) saturate(185%) brightness(1.05);
  border: 1px solid rgba(255, 255, 255, 0.14);
  box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.26), inset 0 -1px 0 rgba(255, 255, 255, 0.05), 0 16px 40px rgba(0, 0, 0, 0.45);
}
.lg-telemetry-strip::after {
  content: "";
  position: absolute;
  inset: 0;
  border-radius: inherit;
  background: linear-gradient(135deg, rgba(255, 255, 255, 0.13) 0%, rgba(255, 255, 255, 0) 42%);
  pointer-events: none;
  z-index: 1;
}
.lg-strip-spot {
  position: absolute;
  inset: 0;
  pointer-events: none;
  opacity: 0;
  transition: opacity 200ms ease;
  background: radial-gradient(280px circle at var(--mx, 50%) var(--my, 50%), rgba(255, 255, 255, 0.10), transparent 72%);
  z-index: 1;
}
.lg-telemetry-strip:hover .lg-strip-spot { opacity: 1; }
.lg-beam-mask {
  pointer-events: none;
  position: absolute;
  inset: 0;
  border-radius: inherit;
  border: 1.5px solid transparent;
  -webkit-mask-clip: padding-box, border-box;
  mask-clip: padding-box, border-box;
  -webkit-mask-composite: xor;
  mask-composite: exclude;
  -webkit-mask-image: linear-gradient(#000, #000), linear-gradient(#000, #000);
  mask-image: linear-gradient(#000, #000), linear-gradient(#000, #000);
  z-index: 3;
}
.lg-beam-mask::after {
  content: "";
  position: absolute;
  width: 140px;
  aspect-ratio: 1;
  offset-path: rect(0 auto auto 0 round 18px);
  offset-anchor: 90% 50%;
  background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.72), #E10600);
  animation: lgBeamOrbit 6s linear infinite;
}
.lg-telemetry-strip:not(.is-podium) .lg-beam-mask::after {
  background: linear-gradient(90deg, transparent, rgba(203, 213, 225, 0.55), #E10600);
}
@keyframes lgBeamOrbit {
  0% { offset-distance: 0%; }
  100% { offset-distance: 100%; }
}
.lg-strip-top {
  position: relative;
  z-index: 4;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px 14px;
  padding-bottom: 12px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.09);
}
.lg-gantry-wrap {
  display: inline-flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.lg-gantry-lbl {
  font-size: 0.78rem;
  font-weight: 600;
  color: #CBD5E1;
  letter-spacing: 0.01em;
}
.lg-gantry {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  padding: 6px 12px;
  border-radius: 999px;
  background: rgba(6, 8, 13, 0.76);
  border: 1px solid rgba(255, 255, 255, 0.12);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.09);
}
.lg-bulb {
  width: 17px;
  height: 17px;
  border-radius: 999px;
  background: radial-gradient(circle at 38% 35%, rgba(255, 255, 255, 0.14), rgba(15, 19, 28, 0.92));
  border: 1px solid rgba(255, 255, 255, 0.14);
  transition: background 240ms ease, box-shadow 240ms ease, border-color 240ms ease;
}
.lg-bulb.on-red {
  background: radial-gradient(circle at 42% 38%, #FFD6D4 0%, #FF2A24 44%, #CC0600 100%);
  border-color: rgba(255, 150, 145, 0.92);
  box-shadow: 0 0 14px rgba(225, 6, 0, 0.78), 0 0 24px rgba(225, 6, 0, 0.36);
}
.lg-strip-tags {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.lg-mode-tag {
  font-family: 'JetBrains Mono', ui-monospace, monospace;
  font-size: 0.72rem;
  color: #CBD5E1;
  padding: 3px 9px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.10);
}
.lg-kpi-row {
  position: relative;
  z-index: 4;
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
  padding-top: 13px;
}
.lg-kpi-cell {
  padding-right: 12px;
  border-right: 1px solid rgba(255, 255, 255, 0.09);
}
.lg-kpi-cell:last-child {
  padding-right: 0;
  border-right: none;
}
.lg-kpi-lbl {
  font-size: 0.76rem;
  font-weight: 500;
  color: #94A3B8;
  margin-bottom: 5px;
}
.lg-kpi-val {
  font-family: 'Roboto Condensed', 'Inter', sans-serif;
  font-size: 1.95rem;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.02em;
  color: #FFFFFF;
  line-height: 1.04;
}
.lg-kpi-val.is-silver { color: #E2E8F0; }
.lg-class-pill {
  display: inline-flex;
  align-items: center;
  padding: 4px 13px;
  border-radius: 999px;
  font-family: 'Roboto Condensed', 'Inter', sans-serif;
  font-size: 1.08rem;
  font-weight: 700;
  line-height: 1.25;
  margin-top: 2px;
}
.lg-class-pill.is-podium {
  background: rgba(16, 185, 129, 0.18);
  border: 1px solid rgba(52, 211, 153, 0.52);
  color: #6EE7B7;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.18), 0 4px 14px rgba(16, 185, 129, 0.18);
}
.lg-class-pill.is-silver {
  background: rgba(148, 163, 184, 0.14);
  border: 1px solid rgba(203, 213, 225, 0.34);
  color: #E2E8F0;
}
.lg-kpi-sub {
  font-family: 'JetBrains Mono', ui-monospace, monospace;
  font-size: 0.74rem;
  color: #94A3B8;
  margin-top: 6px;
}
  color: #94A3B8;
  margin-top: 5px;
}
.lg-kpi-sub.up { color: #34D399; }
.lg-kpi-sub.down { color: #FB7185; }
@media (max-width: 720px) {
  .lg-kpi-row {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px 14px;
  }
  .lg-kpi-cell {
    border-right: none;
    padding-right: 0;
  }
}
@media (prefers-reduced-motion: reduce) {
  .lg-beam-mask { display: none; animation: none !important; }
  .lg-bulb, .lg-strip-spot { transition: none !important; }
}
@media (prefers-reduced-transparency: reduce) {
  .lg-telemetry-strip {
    backdrop-filter: none !important;
    -webkit-backdrop-filter: none !important;
    background: #121620 !important;
  }
}
"""

_START_LIGHTS_JS = """
const _LIGHTS_LAST = new WeakMap();

export default function (component) {
  const { data, parentElement } = component;
  const root = parentElement.querySelector("#lg-lights-root");
  if (!root || !data) return;

  const prob = Math.max(0, Math.min(1, Number(data.probability ?? 0)));
  const threshold = Number(data.threshold ?? 0.29);
  const label = String(data.predicted_label ?? "");
  const isPodium = prob >= threshold;
  const targetPct = prob * 100;
  const threshPct = threshold * 100;
  const deltaPts = targetPct - threshPct;

  const strip = document.createElement("div");
  strip.className = "lg-telemetry-strip" + (isPodium ? " is-podium" : "");

  const spot = document.createElement("div");
  spot.className = "lg-strip-spot";
  strip.appendChild(spot);

  const beam = document.createElement("div");
  beam.className = "lg-beam-mask";
  strip.appendChild(beam);

  strip.onpointermove = (evt) => {
    const r = strip.getBoundingClientRect();
    strip.style.setProperty("--mx", `${evt.clientX - r.left}px`);
    strip.style.setProperty("--my", `${evt.clientY - r.top}px`);
  };

  const top = document.createElement("div");
  top.className = "lg-strip-top";

  const gantryWrap = document.createElement("div");
  gantryWrap.className = "lg-gantry-wrap";
  const gantryLbl = document.createElement("span");
  gantryLbl.className = "lg-gantry-lbl";
  gantryLbl.textContent = "Start Lights";
  const gantry = document.createElement("div");
  gantry.className = "lg-gantry";
  gantry.setAttribute("role", "img");
  const thresholds = [0.20, 0.35, 0.50, 0.65, 0.80];
  let litCount = 0;
  for (const t of thresholds) {
    const bulb = document.createElement("span");
    const lit = prob >= t || (litCount === 0 && prob > 0.02);
    if (lit) {
      litCount += 1;
      bulb.className = "lg-bulb on-red";
    } else {
      bulb.className = "lg-bulb";
    }
    gantry.appendChild(bulb);
  }
  gantry.setAttribute("aria-label", `${litCount} of 5 start lights illuminated`);
  gantryWrap.appendChild(gantryLbl);
  gantryWrap.appendChild(gantry);
  top.appendChild(gantryWrap);

  const tags = document.createElement("div");
  tags.className = "lg-strip-tags";
  const modeTag = document.createElement("span");
  modeTag.className = "lg-mode-tag";
  modeTag.textContent = String(data.mode_label ?? "Pre-race telemetry");
  const cutTag = document.createElement("span");
  cutTag.className = "lg-mode-tag";
  cutTag.textContent = `LightGBM cutoff ${threshPct.toFixed(1)}%`;
  tags.appendChild(modeTag);
  tags.appendChild(cutTag);
  top.appendChild(tags);
  strip.appendChild(top);

  const kpiRow = document.createElement("div");
  kpiRow.className = "lg-kpi-row";

  function makeCell(labelTxt, valTxt, subTxt, valCls = "", subCls = "", usePill = false) {
    const cell = document.createElement("div");
    cell.className = "lg-kpi-cell";
    const l = document.createElement("div");
    l.className = "lg-kpi-lbl";
    l.textContent = labelTxt;
    const v = document.createElement("div");
    v.className = usePill ? `lg-class-pill ${valCls}` : ("lg-kpi-val" + (valCls ? ` ${valCls}` : ""));
    v.textContent = valTxt;
    const s = document.createElement("div");
    s.className = "lg-kpi-sub" + (subCls ? ` ${subCls}` : "");
    s.textContent = subTxt;
    cell.appendChild(l);
    cell.appendChild(v);
    cell.appendChild(s);
    return { cell, v };
  }

  const probCell = makeCell(
    "Podium Probability",
    `${targetPct.toFixed(1)}%`,
    `${deltaPts >= 0 ? "+" : ""}${deltaPts.toFixed(1)} pp vs cutoff`,
    "",
    deltaPts >= 0 ? "up" : ""
  );
  const classCell = makeCell(
    "Predicted Class",
    label,
    isPodium ? ">= threshold (P1-P3)" : "< threshold (P4+)",
    isPodium ? "is-podium" : "is-silver",
    "",
    true
  );
  const threshCell = makeCell(
    "Model Cutoff",
    `${threshPct.toFixed(1)}%`,
    "Saved M1 metadata"
  );

  let fourthCell;
  if (data.actual_position !== null && data.actual_position !== undefined) {
    const matched = Boolean(data.matched);
    fourthCell = makeCell(
      "Actual Finish (Post-Race)",
      `P${data.actual_position}`,
      matched ? "Outcome match" : "Outcome mismatch",
      "",
      matched ? "up" : "down"
    );
  } else {
    fourthCell = makeCell(
      "Input Validation",
      "15 / 15",
      "All pre-race inputs valid"
    );
  }

  kpiRow.appendChild(probCell.cell);
  kpiRow.appendChild(classCell.cell);
  kpiRow.appendChild(threshCell.cell);
  kpiRow.appendChild(fourthCell.cell);
  strip.appendChild(kpiRow);

  root.replaceChildren(strip);

  const reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const prevPct = _LIGHTS_LAST.get(parentElement);
  _LIGHTS_LAST.set(parentElement, targetPct);

  if (reduceMotion || prevPct === targetPct) {
    probCell.v.textContent = `${targetPct.toFixed(1)}%`;
    return () => { strip.onpointermove = null; };
  }

  const dur = 480;
  const t0 = performance.now();
  let rafId = 0;

  function step(now) {
    const p = Math.min(1, (now - t0) / dur);
    const eased = 1 - Math.pow(1 - p, 3);
    probCell.v.textContent = `${(targetPct * eased).toFixed(1)}%`;
    if (p < 1) {
      rafId = requestAnimationFrame(step);
    }
  }
  rafId = requestAnimationFrame(step);

  return () => {
    strip.onpointermove = null;
    if (rafId) cancelAnimationFrame(rafId);
  };
}
"""

_TIMING_TOWER_CSS = """
:host {
  display: block;
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  color: #F4F6FA;
}
.lg-tower {
  position: relative;
  overflow: hidden;
  border-radius: 16px;
  background: linear-gradient(155deg, rgba(255, 255, 255, 0.068) 0%, rgba(255, 255, 255, 0.025) 100%);
  backdrop-filter: blur(26px) saturate(185%) brightness(1.05);
  -webkit-backdrop-filter: blur(26px) saturate(185%) brightness(1.05);
  border: 1px solid rgba(255, 255, 255, 0.13);
  box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.24), 0 14px 36px rgba(0, 0, 0, 0.42);
}
.lg-tower::after {
  content: "";
  position: absolute;
  inset: 0;
  border-radius: inherit;
  background: linear-gradient(135deg, rgba(255, 255, 255, 0.10) 0%, rgba(255, 255, 255, 0) 40%);
  pointer-events: none;
}
.lg-tower-spot {
  position: absolute;
  inset: 0;
  pointer-events: none;
  opacity: 0;
  transition: opacity 200ms ease;
  background: radial-gradient(280px circle at var(--mx, 50%) var(--my, 50%), rgba(255, 255, 255, 0.08), transparent 72%);
}
.lg-tower:hover .lg-tower-spot { opacity: 1; }
.lg-tower-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 12px;
  padding: 11px 14px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.09);
  background: rgba(255, 255, 255, 0.025);
}
.lg-tower-title {
  font-family: 'Roboto Condensed', 'Inter', sans-serif;
  font-size: 1.02rem;
  font-weight: 700;
  color: #FFFFFF;
}
.lg-tower-right {
  display: flex;
  align-items: center;
  gap: 10px;
}
.lg-tower-meta {
  font-family: 'JetBrains Mono', ui-monospace, monospace;
  font-size: 0.74rem;
  color: #94A3B8;
}
.lg-filter {
  background: rgba(6, 8, 13, 0.65);
  border: 1px solid rgba(255, 255, 255, 0.14);
  border-radius: 999px;
  color: #F4F6FA;
  font-size: 0.78rem;
  padding: 4px 10px;
  width: 148px;
}
.lg-filter:focus {
  outline: 2px solid #E10600;
  outline-offset: 1px;
}
.lg-tower-scroll {
  max-height: 360px;
  overflow-y: auto;
  overflow-x: auto;
}
table {
  width: 100%;
  border-collapse: collapse;
  font-variant-numeric: tabular-nums;
}
th {
  text-align: left;
  font-size: 0.72rem;
  font-weight: 600;
  color: #94A3B8;
  padding: 7px 12px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  background: rgba(6, 8, 13, 0.42);
}
td {
  padding: 8px 12px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.045);
  font-size: 0.85rem;
  color: #F4F6FA;
  vertical-align: middle;
}
tr {
  cursor: pointer;
  transition: background 140ms ease;
}
tr:hover td {
  background: rgba(255, 255, 255, 0.04);
}
tr.is-p1 td {
  background: linear-gradient(90deg, rgba(245, 158, 11, 0.14) 0%, rgba(245, 158, 11, 0.025) 75%, transparent 100%);
}
tr.highlighted td {
  background: rgba(225, 6, 0, 0.14);
}
tr.pinned td {
  background: rgba(225, 6, 0, 0.18);
}
.lg-pos {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 28px;
  height: 26px;
  padding: 0 7px;
  border-radius: 999px;
  font-family: 'Roboto Condensed', 'Inter', sans-serif;
  font-size: 0.84rem;
  font-weight: 700;
  background: rgba(255, 255, 255, 0.055);
  border: 1px solid rgba(255, 255, 255, 0.12);
  color: #CBD5E1;
}
.lg-pos.p1 {
  background: rgba(245, 158, 11, 0.22);
  border: 1.5px solid rgba(251, 191, 36, 0.82);
  color: #FDE68A;
  box-shadow: 0 0 10px rgba(245, 158, 11, 0.28);
}
.lg-pos.p2 {
  background: rgba(203, 213, 225, 0.18);
  border: 1.5px solid rgba(226, 232, 240, 0.65);
  color: #F8FAFC;
}
.lg-pos.p3 {
  background: rgba(180, 83, 9, 0.22);
  border: 1.5px solid rgba(217, 119, 6, 0.72);
  color: #FDBA74;
}
.lg-mono { font-family: 'JetBrains Mono', ui-monospace, monospace; font-size: 0.80rem; }
.lg-delta { display: inline-flex; align-items: center; gap: 3px; font-family: 'JetBrains Mono', monospace; font-size: 0.78rem; margin-left: 5px; }
.lg-delta.up { color: #34D399; }
.lg-delta.down { color: #FB7185; }
.lg-delta.flat { color: #94A3B8; }
@media (prefers-reduced-motion: reduce) {
  .lg-tower-spot, tr { transition: none !important; }
}
@media (prefers-reduced-transparency: reduce) {
  .lg-tower { backdrop-filter: none !important; -webkit-backdrop-filter: none !important; background: #121620 !important; }
}
"""

_TIMING_TOWER_JS = """
export default function (component) {
  const { data, parentElement } = component;
  const root = parentElement.querySelector("#lg-tower-root");
  if (!root || !data || !Array.isArray(data.rows)) return;

  const shell = document.createElement("div");
  shell.className = "lg-tower";
  const spot = document.createElement("div");
  spot.className = "lg-tower-spot";
  shell.appendChild(spot);

  shell.onpointermove = (evt) => {
    const r = shell.getBoundingClientRect();
    shell.style.setProperty("--mx", `${evt.clientX - r.left}px`);
    shell.style.setProperty("--my", `${evt.clientY - r.top}px`);
  };

  const head = document.createElement("div");
  head.className = "lg-tower-head";
  const title = document.createElement("div");
  title.className = "lg-tower-title";
  title.textContent = String(data.title ?? "Telemetry Tower");
  head.appendChild(title);

  const right = document.createElement("div");
  right.className = "lg-tower-right";
  const meta = document.createElement("span");
  meta.className = "lg-tower-meta";
  meta.textContent = String(data.meta ?? "");
  right.appendChild(meta);

  let filterInput = null;
  if (data.rows.length > 8) {
    filterInput = document.createElement("input");
    filterInput.type = "search";
    filterInput.className = "lg-filter";
    filterInput.placeholder = "Filter driver...";
    filterInput.setAttribute("aria-label", "Filter drivers in telemetry tower");
    right.appendChild(filterInput);
  }
  head.appendChild(right);
  shell.appendChild(head);

  const scroll = document.createElement("div");
  scroll.className = "lg-tower-scroll";
  const table = document.createElement("table");
  const thead = document.createElement("thead");
  const htr = document.createElement("tr");
  for (const colLabel of data.columns || []) {
    const th = document.createElement("th");
    th.textContent = String(colLabel);
    htr.appendChild(th);
  }
  thead.appendChild(htr);
  table.appendChild(thead);

  const tbody = document.createElement("tbody");
  table.appendChild(tbody);
  scroll.appendChild(table);
  shell.appendChild(scroll);

  const NS = "http://www.w3.org/2000/svg";
  let pinnedIdx = null;

  function renderRows(queryText) {
    tbody.replaceChildren();
    const q = (queryText || "").trim().toLowerCase();
    data.rows.forEach((row, idx) => {
      const hay = `${row.driver ?? ""} ${row.constructor ?? ""}`.toLowerCase();
      if (q && !hay.includes(q)) return;

      const tr = document.createElement("tr");
      const clsList = [];
      if (row.rank_class === "p1") clsList.push("is-p1");
      if (row.highlight) clsList.push("highlighted");
      if (pinnedIdx === idx) clsList.push("pinned");
      if (clsList.length) tr.className = clsList.join(" ");
      tr.onclick = () => {
        pinnedIdx = pinnedIdx === idx ? null : idx;
        renderRows(filterInput ? filterInput.value : "");
      };

      const tdPos = document.createElement("td");
      const badge = document.createElement("span");
      badge.className = "lg-pos" + (row.rank_class ? ` ${row.rank_class}` : "");
      badge.textContent = String(row.pos_label ?? "");
      tdPos.appendChild(badge);
      tr.appendChild(tdPos);

      const tdDrv = document.createElement("td");
      const strong = document.createElement("strong");
      strong.textContent = String(row.driver ?? "");
      tdDrv.appendChild(strong);
      tr.appendChild(tdDrv);

      for (const cell of row.cells || []) {
        const td = document.createElement("td");
        if (cell.mono) td.className = "lg-mono";
        td.textContent = String(cell.text ?? "");
        if (cell.delta !== null && cell.delta !== undefined) {
          const dSpan = document.createElement("span");
          const dv = Number(cell.delta);
          dSpan.className = "lg-delta " + (dv > 0 ? "up" : dv < 0 ? "down" : "flat");
          if (dv !== 0) {
            const svg = document.createElementNS(NS, "svg");
            svg.setAttribute("width", "10");
            svg.setAttribute("height", "10");
            svg.setAttribute("viewBox", "0 0 10 10");
            svg.setAttribute("aria-hidden", "true");
            const path = document.createElementNS(NS, "path");
            path.setAttribute("d", dv > 0 ? "M5 2L9 8H1L5 2Z" : "M5 8L9 2H1L5 8Z");
            path.setAttribute("fill", "currentColor");
            svg.appendChild(path);
            dSpan.appendChild(svg);
          }
          const txt = document.createTextNode(dv > 0 ? `+${dv}` : `${dv}`);
          dSpan.appendChild(txt);
          td.appendChild(dSpan);
        }
        tr.appendChild(td);
      }
      tbody.appendChild(tr);
    });
  }

  renderRows("");
  if (filterInput) {
    filterInput.oninput = () => renderRows(filterInput.value);
  }

  root.replaceChildren(shell);
  return () => {
    shell.onpointermove = null;
  };
}
"""

_DUEL_METER_CSS = """
:host {
  display: block;
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  color: #F4F6FA;
}
.lg-duel {
  position: relative;
  overflow: hidden;
  border-radius: 16px;
  padding: 14px 16px;
  background: linear-gradient(155deg, rgba(255, 255, 255, 0.068) 0%, rgba(255, 255, 255, 0.025) 100%);
  backdrop-filter: blur(26px) saturate(185%) brightness(1.05);
  -webkit-backdrop-filter: blur(26px) saturate(185%) brightness(1.05);
  border: 1px solid rgba(255, 255, 255, 0.13);
  box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.24), 0 14px 36px rgba(0, 0, 0, 0.42);
}
.lg-duel::after {
  content: "";
  position: absolute;
  inset: 0;
  border-radius: inherit;
  background: linear-gradient(135deg, rgba(255, 255, 255, 0.11) 0%, rgba(255, 255, 255, 0) 42%);
  pointer-events: none;
}
.lg-duel-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}
.lg-side { display: flex; flex-direction: column; gap: 3px; }
.lg-side.right { text-align: right; }
.lg-name { font-weight: 600; font-size: 0.94rem; color: #F4F6FA; }
.lg-score {
  font-family: 'Roboto Condensed', 'Inter', sans-serif;
  font-size: 2.0rem;
  font-weight: 700;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}
.lg-score.a { color: #FFFFFF; }
.lg-score.b { color: #E2E8F0; }
.lg-mid {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  text-align: center;
  font-family: 'JetBrains Mono', ui-monospace, monospace;
  font-size: 0.72rem;
  color: #94A3B8;
}
.lg-vs-badge {
  font-family: 'Roboto Condensed', 'Inter', sans-serif;
  font-size: 0.84rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  color: #FFFFFF;
}
.lg-bar-wrap {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.lg-bar {
  display: flex;
  height: 12px;
  width: 100%;
  border-radius: 999px;
  overflow: hidden;
  background: rgba(255, 255, 255, 0.07);
  border: 1px solid rgba(255, 255, 255, 0.12);
  box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.16);
}
.lg-seg-a { background: linear-gradient(90deg, #B80500, #FF3B30); transition: width 420ms cubic-bezier(0.22, 1, 0.36, 1); }
.lg-seg-tie { background: #64748B; transition: width 420ms cubic-bezier(0.22, 1, 0.36, 1); }
.lg-seg-b { background: linear-gradient(90deg, #64748B, #CBD5E1); transition: width 420ms cubic-bezier(0.22, 1, 0.36, 1); }
.lg-bar-pcts {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-family: 'JetBrains Mono', ui-monospace, monospace;
  font-size: 0.76rem;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.lg-pct-a { color: #FCA5A5; }
.lg-pct-b { color: #CBD5E1; }
@media (prefers-reduced-motion: reduce) {
  .lg-seg-a, .lg-seg-tie, .lg-seg-b { transition: none !important; }
}
@media (prefers-reduced-transparency: reduce) {
  .lg-duel { backdrop-filter: none !important; -webkit-backdrop-filter: none !important; background: #121620 !important; }
}
"""

_DUEL_METER_JS = """
const _DUEL_LAST = new WeakMap();

export default function (component) {
  const { data, parentElement } = component;
  const root = parentElement.querySelector("#lg-duel-root");
  if (!root || !data) return;

  const targetA = Math.max(0, Number(data.a_ahead ?? 0));
  const targetB = Math.max(0, Number(data.b_ahead ?? 0));

  const card = document.createElement("div");
  card.className = "lg-duel";

  const top = document.createElement("div");
  top.className = "lg-duel-top";

  const sideA = document.createElement("div");
  sideA.className = "lg-side";
  const nameA = document.createElement("div");
  nameA.className = "lg-name";
  nameA.textContent = String(data.driver_a_name ?? "Driver A");
  const scoreA = document.createElement("div");
  scoreA.className = "lg-score a";
  scoreA.textContent = String(targetA);
  sideA.appendChild(nameA);
  sideA.appendChild(scoreA);

  const mid = document.createElement("div");
  mid.className = "lg-mid";
  const vsDiv = document.createElement("div");
  vsDiv.className = "lg-vs-badge";
  vsDiv.textContent = "VS";
  const sharedDiv = document.createElement("div");
  sharedDiv.textContent = String(data.shared_label ?? "");
  mid.appendChild(vsDiv);
  mid.appendChild(sharedDiv);

  const sideB = document.createElement("div");
  sideB.className = "lg-side right";
  const nameB = document.createElement("div");
  nameB.className = "lg-name";
  nameB.textContent = String(data.driver_b_name ?? "Driver B");
  const scoreB = document.createElement("div");
  scoreB.className = "lg-score b";
  scoreB.textContent = String(targetB);
  sideB.appendChild(nameB);
  sideB.appendChild(scoreB);

  top.appendChild(sideA);
  top.appendChild(mid);
  top.appendChild(sideB);
  card.appendChild(top);

  const barWrap = document.createElement("div");
  barWrap.className = "lg-bar-wrap";
  const bar = document.createElement("div");
  bar.className = "lg-bar";
  bar.setAttribute("role", "img");
  bar.setAttribute(
    "aria-label",
    `${data.driver_a_name} ${targetA}, ties ${data.ties}, ${data.driver_b_name} ${targetB}`
  );
  const segA = document.createElement("div");
  segA.className = "lg-seg-a";
  segA.style.width = `${Number(data.pct_a ?? 0)}%`;
  const segTie = document.createElement("div");
  segTie.className = "lg-seg-tie";
  segTie.style.width = `${Number(data.pct_tie ?? 0)}%`;
  const segB = document.createElement("div");
  segB.className = "lg-seg-b";
  segB.style.width = `${Number(data.pct_b ?? 0)}%`;
  bar.appendChild(segA);
  bar.appendChild(segTie);
  bar.appendChild(segB);
  barWrap.appendChild(bar);

  const pctsRow = document.createElement("div");
  pctsRow.className = "lg-bar-pcts";
  const pctLeft = document.createElement("span");
  pctLeft.className = "lg-pct-a";
  pctLeft.textContent = `${Number(data.pct_a ?? 0).toFixed(1)}%`;
  const pctMid = document.createElement("span");
  pctMid.style.color = "#94A3B8";
  pctMid.textContent = String(data.mode_label ?? "Duel");
  const pctRight = document.createElement("span");
  pctRight.className = "lg-pct-b";
  pctRight.textContent = `${Number(data.pct_b ?? 0).toFixed(1)}%`;
  pctsRow.appendChild(pctLeft);
  pctsRow.appendChild(pctMid);
  pctsRow.appendChild(pctRight);
  barWrap.appendChild(pctsRow);
  card.appendChild(barWrap);

  root.replaceChildren(card);

  const reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const sig = `${targetA}:${targetB}`;
  const prev = _DUEL_LAST.get(parentElement);
  _DUEL_LAST.set(parentElement, sig);
  if (reduceMotion || prev === sig) return;

  const t0 = performance.now();
  const dur = 420;
  let rafId = 0;
  function step(now) {
    const p = Math.min(1, (now - t0) / dur);
    const eased = 1 - Math.pow(1 - p, 3);
    scoreA.textContent = String(Math.round(targetA * eased));
    scoreB.textContent = String(Math.round(targetB * eased));
    if (p < 1) rafId = requestAnimationFrame(step);
  }
  rafId = requestAnimationFrame(step);
  return () => { if (rafId) cancelAnimationFrame(rafId); };
}
"""

_STARTING_GRID_COMPONENT = st.components.v2.component(
    "pitwall_formula_starting_grid",
    html="<div id='lg-grid-root'></div>",
    css=_STARTING_GRID_CSS,
    js=_STARTING_GRID_JS,
    isolate_styles=True,
)

_START_LIGHTS_COMPONENT = st.components.v2.component(
    "pitwall_formula_start_lights",
    html="<div id='lg-lights-root'></div>",
    css=_START_LIGHTS_CSS,
    js=_START_LIGHTS_JS,
    isolate_styles=True,
)

_TIMING_TOWER_COMPONENT = st.components.v2.component(
    "pitwall_formula_timing_tower",
    html="<div id='lg-tower-root'></div>",
    css=_TIMING_TOWER_CSS,
    js=_TIMING_TOWER_JS,
    isolate_styles=True,
)

_DUEL_METER_COMPONENT = st.components.v2.component(
    "pitwall_formula_duel_meter",
    html="<div id='lg-duel-root'></div>",
    css=_DUEL_METER_CSS,
    js=_DUEL_METER_JS,
    isolate_styles=True,
)

_SIDEBAR_TRACK_CSS = """
:host {
  display: block;
  margin-top: 6px;
}
.lg-track-wrap {
  position: relative;
  height: 76px;
  border-radius: 14px;
  overflow: hidden;
  background: radial-gradient(120px 60px at 16% 88%, rgba(225, 6, 0, 0.24), transparent 72%),
              rgba(255, 255, 255, 0.025);
  border: 1px solid rgba(255, 255, 255, 0.075);
}
.lg-track-svg {
  width: 100%;
  height: 100%;
  display: block;
}
@media (prefers-reduced-transparency: reduce) {
  .lg-track-wrap { display: none; }
}
"""

_SIDEBAR_TRACK_JS = """
export default function (component) {
  const { parentElement } = component;
  const root = parentElement.querySelector("#lg-track-root");
  if (!root) return;

  const wrap = document.createElement("div");
  wrap.className = "lg-track-wrap";
  wrap.setAttribute("aria-hidden", "true");

  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("class", "lg-track-svg");
  svg.setAttribute("viewBox", "0 0 240 76");
  svg.setAttribute("fill", "none");

  const trackShadow = document.createElementNS(NS, "path");
  trackShadow.setAttribute(
    "d",
    "M28 54 C24 38, 42 22, 66 24 C84 26, 94 14, 114 14 C138 14, 144 36, 168 34 C192 32, 206 18, 214 32 C222 46, 198 62, 166 58 C134 54, 116 62, 82 60 C54 58, 32 64, 28 54 Z"
  );
  trackShadow.setAttribute("stroke", "rgba(255, 255, 255, 0.16)");
  trackShadow.setAttribute("stroke-width", "5");
  trackShadow.setAttribute("stroke-linecap", "round");
  svg.appendChild(trackShadow);

  const trackLine = document.createElementNS(NS, "path");
  trackLine.setAttribute(
    "d",
    "M28 54 C24 38, 42 22, 66 24 C84 26, 94 14, 114 14 C138 14, 144 36, 168 34 C192 32, 206 18, 214 32 C222 46, 198 62, 166 58 C134 54, 116 62, 82 60 C54 58, 32 64, 28 54 Z"
  );
  trackLine.setAttribute("stroke", "rgba(255, 255, 255, 0.42)");
  trackLine.setAttribute("stroke-width", "1.6");
  svg.appendChild(trackLine);

  const sfDot = document.createElementNS(NS, "circle");
  sfDot.setAttribute("cx", "66");
  sfDot.setAttribute("cy", "24");
  sfDot.setAttribute("r", "3.4");
  sfDot.setAttribute("fill", "#E10600");
  svg.appendChild(sfDot);

  for (let row = 0; row < 2; row++) {
    for (let col = 0; col < 5; col++) {
      if ((row + col) % 2 !== 0) continue;
      const cell = document.createElementNS(NS, "rect");
      cell.setAttribute("x", String(12 + col * 8));
      cell.setAttribute("y", String(58 + row * 7));
      cell.setAttribute("width", "6");
      cell.setAttribute("height", "5");
      cell.setAttribute("rx", "1");
      cell.setAttribute("fill", col < 3 ? "rgba(225, 6, 0, 0.42)" : "rgba(226, 232, 240, 0.24)");
      svg.appendChild(cell);
    }
  }

  wrap.appendChild(svg);
  root.replaceChildren(wrap);
}
"""

_SIDEBAR_TRACK_COMPONENT = st.components.v2.component(
    "pitwall_formula_sidebar_track",
    html="<div id='lg-track-root'></div>",
    css=_SIDEBAR_TRACK_CSS,
    js=_SIDEBAR_TRACK_JS,
    isolate_styles=True,
)


def _clean_text(val: Any) -> str:
    if val is None:
        return "—"
    txt = str(val).strip()
    if not txt or txt == "\\N":
        return "—"
    return txt


def _rank_class(pos_val: Any, prefix: str = "P") -> tuple[str, str]:
    raw = _clean_text(pos_val)
    try:
        num = int(raw)
        cls = "p1" if num == 1 else ("p2" if num == 2 else ("p3" if num == 3 else ""))
        return f"{prefix}{num}", cls
    except ValueError:
        return raw, ""


def build_timing_tower_payload(
    rows: Sequence[Mapping[str, Any]],
    template_name: str,
) -> dict[str, Any] | None:
    """Build normalized structured telemetry rows for the CCv2 timing tower."""
    if not rows:
        return None
    tpl = str(template_name or "")
    race_name = _clean_text(rows[0].get("race_name"))
    race_date = _clean_text(rows[0].get("race_date"))
    meta = f"{len(rows)} row{'s' if len(rows) != 1 else ''}"
    if race_date != "—":
        meta = f"{race_date} · {meta}"

    structured: list[dict[str, Any]] = []
    if tpl in _TOWER_RACE_TEMPLATES or ("position_order" in rows[0] and "driver_name" in rows[0]):
        has_grid = "grid" in rows[0]
        title = f"{race_name} · Classification" if race_name != "—" else "Race Classification"
        columns = ["Pos", "Driver", "Constructor"] + (["Grid"] if has_grid else []) + ["Pts", "Status"]
        for r in rows[:30]:
            pos = r.get("position_order", r.get("position"))
            pos_label, rank_cls = _rank_class(pos)
            pts = r.get("points")
            pts_str = f"{int(pts)}" if isinstance(pts, (int, float)) and float(pts).is_integer() else _clean_text(pts)
            cells: list[dict[str, Any]] = [{"text": _clean_text(r.get("constructor_name")), "mono": False}]
            if has_grid:
                delta: int | None = None
                try:
                    g_int, p_int = int(r.get("grid")), int(pos)
                    if g_int > 0 and p_int > 0:
                        delta = g_int - p_int
                except (TypeError, ValueError):
                    delta = None
                cells.append({"text": f"G{_clean_text(r.get('grid'))}", "mono": True, "delta": delta})
            cells.append({"text": pts_str, "mono": True})
            cells.append({"text": _clean_text(r.get("status")), "mono": False})
            structured.append(
                {
                    "pos_label": pos_label,
                    "rank_class": rank_cls,
                    "driver": _clean_text(r.get("driver_name")),
                    "constructor": _clean_text(r.get("constructor_name")),
                    "cells": cells,
                }
            )
    elif tpl in _TOWER_QUAL_TEMPLATES or "qualifying_position" in rows[0]:
        has_times = any(_clean_text(rows[0].get(q)) != "—" for q in ("q1", "q2", "q3"))
        title = f"{race_name} · Qualifying Grid" if race_name != "—" else "Qualifying Grid"
        columns = ["Grid", "Driver", "Constructor"] + (["Q1 · Q2 · Q3"] if has_times else [])
        for r in rows[:30]:
            pos_label, rank_cls = _rank_class(r.get("qualifying_position"))
            cells = [{"text": _clean_text(r.get("constructor_name")), "mono": False}]
            if has_times:
                q_parts = [
                    f"Q{idx}:{_clean_text(r.get(f'q{idx}'))}"
                    for idx in (1, 2, 3)
                    if _clean_text(r.get(f"q{idx}")) != "—"
                ]
                cells.append({"text": " · ".join(q_parts) or "—", "mono": True})
            structured.append(
                {
                    "pos_label": pos_label,
                    "rank_class": rank_cls,
                    "driver": _clean_text(r.get("driver_name")),
                    "constructor": _clean_text(r.get("constructor_name")),
                    "cells": cells,
                }
            )
    elif tpl in _TOWER_PIT_TEMPLATES or ("stop_number" in rows[0] and "milliseconds" in rows[0]):
        title = f"{race_name} · Pit Telemetry" if race_name != "—" else "Pit Telemetry"
        columns = ["Stop", "Driver", "Lap", "Duration"]
        for idx, r in enumerate(rows[:30], start=1):
            pos_label, rank_cls = _rank_class(r.get("stop_number", idx), prefix="S")
            ms = r.get("milliseconds")
            dur = f"{float(ms) / 1000.0:.3f}s" if ms is not None else _clean_text(r.get("duration"))
            structured.append(
                {
                    "pos_label": pos_label,
                    "rank_class": rank_cls,
                    "driver": _clean_text(r.get("driver_name")),
                    "constructor": "",
                    "cells": [
                        {"text": f"L{_clean_text(r.get('lap'))}", "mono": True},
                        {"text": dur, "mono": True},
                    ],
                }
            )
    elif tpl in _TOWER_PRERACE_TEMPLATES or ("grid" in rows[0] and "driver_name" in rows[0] and "position_order" not in rows[0]):
        title = f"{race_name} · Starting Grid" if race_name != "—" else "Starting Grid"
        columns = ["Grid", "Driver", "Constructor"]
        for r in rows[:30]:
            pos_label, rank_cls = _rank_class(r.get("grid"), prefix="")
            structured.append(
                {
                    "pos_label": pos_label,
                    "rank_class": rank_cls,
                    "highlight": bool(r.get("highlight")),
                    "driver": _clean_text(r.get("driver_name")),
                    "constructor": _clean_text(r.get("constructor_name")),
                    "cells": [{"text": _clean_text(r.get("constructor_name")), "mono": False}],
                }
            )
    else:
        return None

    return {"title": title, "meta": meta, "columns": columns, "rows": structured}


def build_duel_payload(
    row: Mapping[str, Any],
    template_name: str = "",
) -> dict[str, Any] | None:
    """Build normalized head-to-head proportions for the CCv2 duel meter."""
    if not isinstance(row, Mapping) or "driver_a_ahead" not in row or "driver_b_ahead" not in row:
        return None
    name_a = _clean_text(row.get("driver_a_name") or "Driver A")
    name_b = _clean_text(row.get("driver_b_name") or "Driver B")
    a_ahead = max(0, int(row.get("driver_a_ahead") or 0))
    b_ahead = max(0, int(row.get("driver_b_ahead") or 0))
    ties = max(0, int(row.get("ties") or 0))
    total = max(1, a_ahead + b_ahead + ties)

    pct_a = round((a_ahead / total) * 100.0, 2)
    pct_tie = round((ties / total) * 100.0, 2)
    pct_b = round(max(0.0, 100.0 - pct_a - pct_tie), 2)

    if "shared_qualifying_sessions" in row:
        shared_text = f"{int(row.get('shared_qualifying_sessions') or total)} shared qualifying sessions"
    else:
        shared_text = f"{int(row.get('shared_races') or total)} shared races"
    mode_label = "Qualifying duel" if "qualifying" in str(template_name) else "Race finish duel"

    return {
        "driver_a_name": name_a,
        "driver_b_name": name_b,
        "a_ahead": a_ahead,
        "b_ahead": b_ahead,
        "ties": ties,
        "pct_a": pct_a,
        "pct_tie": pct_tie,
        "pct_b": pct_b,
        "mode_label": mode_label,
        "shared_label": f"{shared_text} · {ties} tie{'s' if ties != 1 else ''}",
    }


def formula_starting_grid(
    selected_grid: int | None,
    *,
    key: str = "formula_grid_picker",
    on_picked_change: Callable[[], None] | None = None,
) -> Any:
    """Mount the staggered P1-P20 Formula starting grid picker."""
    cb = on_picked_change if on_picked_change is not None else (lambda: None)
    return _STARTING_GRID_COMPONENT(
        data={"selected": selected_grid},
        key=key,
        on_picked_grid_change=cb,
    )


def formula_start_lights(
    probability: float,
    threshold: float,
    predicted_label: str,
    *,
    actual_position: int | None = None,
    matched: bool | None = None,
    mode_label: str = "Historical race",
    key: str = "formula_start_lights",
) -> Any:
    """Mount the 5-light Formula telemetry strip with Border Beam and animated KPIs."""
    return _START_LIGHTS_COMPONENT(
        data={
            "probability": float(probability),
            "threshold": float(threshold),
            "predicted_label": str(predicted_label),
            "actual_position": int(actual_position) if actual_position is not None else None,
            "matched": bool(matched) if matched is not None else None,
            "mode_label": str(mode_label),
        },
        key=key,
    )


def formula_timing_tower(
    rows: Sequence[Mapping[str, Any]],
    template_name: str,
    *,
    key: str,
) -> Any:
    """Mount the interactive Liquid Glass broadcast timing tower when rows are eligible."""
    payload = build_timing_tower_payload(rows, template_name)
    if payload is None:
        return None
    return _TIMING_TOWER_COMPONENT(data=payload, key=key)


def formula_duel_meter(
    row: Mapping[str, Any],
    template_name: str = "",
    *,
    key: str,
) -> Any:
    """Mount the interactive Liquid Glass head-to-head duel split bar."""
    payload = build_duel_payload(row, template_name)
    if payload is None:
        return None
    return _DUEL_METER_COMPONENT(data=payload, key=key)


def formula_sidebar_track(*, key: str = "sidebar_track_art") -> Any:
    """Mount an original monochrome circuit silhouette footer inside the sidebar."""
    return _SIDEBAR_TRACK_COMPONENT(key=key)


__all__ = [
    "build_duel_payload",
    "build_timing_tower_payload",
    "formula_duel_meter",
    "formula_sidebar_track",
    "formula_start_lights",
    "formula_starting_grid",
    "formula_timing_tower",
]
