"""Streamlit entry point for the Milestone 3 Formula 1 Pit-Wall Graph-RAG assistant."""

from __future__ import annotations

import base64
import html
import json
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Mapping

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st

from milestone3.member1.pipeline import Member1Pipeline
from milestone3.src.app_controller import (
    MANUAL_PRESETS,
    MODEL_DISPLAY_NAMES,
    UI_MODEL_IDS,
    HistoricalRaceCatalog,
    RetryingAnswerClient,
    UI_MODELS_BY_PROVIDER,
    UnavailableAnswerClient,
    apply_clarification_choice,
    compute_demo_checklist,
    compute_session_telemetry,
    explain_prediction_with_models,
    export_session_markdown,
    extract_verified_fact_tokens,
    format_answer_html,
    format_model_label,
    handle_chat_message,
    parse_and_validate_manual_inputs,
    score_race_grid,
    suggest_followup_prompts,
)
from milestone3.src.graph_visualization import (
    DARK_PALETTE,
    constructor_livery_color,
    figure_to_png_bytes,
    format_non_causal_shap_summary,
    render_ghost_delta_html,
    render_interactive_subgraph_html,
    render_pipeline_telemetry_strip_html,
    render_probability_gauge_html,
    render_race_timing_tower_html,
    render_result_highlight_html,
    render_sector_race_bar_html,
    render_shap_chart_matplotlib,
    render_starting_grid_html,
    render_subgraph_matplotlib,
)
from milestone3.src.groq_client import GroqClient
from milestone3.src.neo4j_client import Neo4jClientError, Neo4jConfig, Neo4jReadOnlyClient
from milestone3.src.openrouter_client import OpenRouterClient
from milestone3.src.prediction import PredictionError, PredictionInputError, PodiumPredictionService
from milestone3.src.prediction_explanations import PredictionExperience, PodiumPredictionExplainer
from milestone3.src.session_state import (
    SLOT_COLORS,
    SLOT_DISPLAY_NAMES,
    ConversationSession,
    EntityLabelIndex,
)
from milestone3.src.settings import get_groq_api_key, get_llm_api_key
from milestone3.src.tracing import TurnLogger, default_log_path

VIEW_CHAT = "Chat & Graph-RAG"
VIEW_PREDICTION = "Podium Prediction"

STARTER_PROMPTS: tuple[dict[str, str], ...] = (
    {
        "tag": "Multi-Hop · Follow-up Ready",
        "title": "Hamilton 2021 Podiums",
        "question": "How many podiums did Lewis Hamilton get in 2021?",
        "hint": "Then ask: What about 2020?",
    },
    {
        "tag": "Detail Subgraph",
        "title": "2023 Bahrain Podium",
        "question": "List the podium finishers in the 2023 Bahrain Grand Prix.",
        "hint": "Inspect Driver-Result-Race-Constructor edges",
    },
    {
        "tag": "20-Row Qualifying Trace",
        "title": "2019 German GP Qualifying",
        "question": "Show qualifying positions from the 2019 German Grand Prix.",
        "hint": "Q1/Q2/Q3 grid classification",
    },
    {
        "tag": "Clarification Flow",
        "title": "Ambiguous Surname",
        "question": "How many wins did Schumacher get in 2004?",
        "hint": "Triggers disambiguation without guessing",
    },
    {
        "tag": "Multi-Entity Duel",
        "title": "Hamilton vs Rosberg",
        "question": "Compare Lewis Hamilton versus Nico Rosberg in race finishes in 2016.",
        "hint": "Head-to-head race comparison",
    },
    {
        "tag": "Out-of-Scope Refusal",
        "title": "Driver Salary Check",
        "question": "What is Lewis Hamilton's current salary?",
        "hint": "Refused with zero Neo4j/LLM calls; preserves cache",
    },
)


def _pixel_grid_sprite(
    rows: tuple[str, ...],
    palette: Mapping[str, str],
    *,
    cell_px: int = 4,
    border: str = "#343D5E",
    bg: str = "#101322",
    padding: str = "4px",
    shadow: bool = True,
) -> str:
    cols = len(rows[0]) if rows else 1
    cells = "".join(
        f'<div style="width:{cell_px}px;height:{cell_px}px;background:{palette.get(ch, "transparent")};"></div>'
        for row in rows
        for ch in row
    )
    box_shadow = "box-shadow:3px 3px 0 #05060B;" if shadow else ""
    return (
        f'<div aria-hidden="true" style="display:inline-grid;grid-template-columns:repeat({cols},{cell_px}px);'
        f'gap:0;padding:{padding};background:{bg};border:2px solid {border};{box_shadow}flex-shrink:0;">'
        f"{cells}</div>"
    )


def _f1_logo_html(*, width: int = 116, height: int = 30) -> str:
    logo_path = Path(__file__).resolve().parent / "assets" / "f1-logo.png"
    logo_data = base64.b64encode(logo_path.read_bytes()).decode("ascii")
    return (
        '<img alt="Formula 1 logo mark" '
        f'src="data:image/png;base64,{logo_data}" '
        f'style="display:block;width:{width}px;height:{height}px;object-fit:contain;flex-shrink:0;" />'
    )


def _pixel_lights_html() -> str:
    dots = "".join(
        f'<span style="display:inline-block;width:5px;height:5px;border-radius:999px;'
        f'background:{"#E10600" if i == 4 else "rgba(255,255,255,0.20)"};'
        f'{"box-shadow:0 0 8px rgba(225,6,0,0.85);" if i == 4 else ""}"></span>'
        for i in range(5)
    )
    return (
        '<div aria-hidden="true" style="display:inline-flex;align-items:center;gap:5px;'
        'padding:5px 9px;border-radius:999px;background:rgba(255,255,255,0.04);'
        'border:1px solid rgba(255,255,255,0.09);">'
        f"{dots}</div>"
    )


def _pixel_helmet_html() -> str:
    return (
        '<div aria-hidden="true" style="display:inline-flex;align-items:center;justify-content:center;'
        'width:30px;height:30px;border-radius:8px;background:rgba(225,6,0,0.16);'
        'border:1px solid rgba(225,6,0,0.42);flex-shrink:0;">'
        '<span style="width:8px;height:8px;border-radius:999px;background:#E10600;'
        'box-shadow:0 0 10px rgba(225,6,0,0.8);"></span>'
        '</div>'
    )


def _pixel_yellow_flag_html() -> str:
    return (
        '<div aria-hidden="true" style="display:inline-flex;align-items:center;justify-content:center;'
        'width:22px;height:22px;border-radius:999px;background:rgba(251,191,36,0.16);'
        'border:1px solid rgba(251,191,36,0.45);color:#FBBF24;'
        'font-family:\'JetBrains Mono\',monospace;font-size:12px;font-weight:700;flex-shrink:0;">!</div>'
    )


def _pixel_barrier_html() -> str:
    return (
        '<div aria-hidden="true" style="display:inline-flex;align-items:center;justify-content:center;'
        'width:22px;height:22px;border-radius:999px;background:rgba(251,113,133,0.14);'
        'border:1px solid rgba(251,113,133,0.42);color:#FB7185;'
        'font-family:\'JetBrains Mono\',monospace;font-size:12px;font-weight:700;flex-shrink:0;">&times;</div>'
    )


def _pixel_podium_html() -> str:
    return (
        '<div aria-hidden="true" style="display:inline-flex;align-items:center;justify-content:center;'
        'width:38px;height:38px;border-radius:10px;background:rgba(251,191,36,0.12);'
        'border:1px solid rgba(251,191,36,0.38);color:#FBBF24;'
        'font-family:\'JetBrains Mono\',monospace;font-size:13px;font-weight:700;flex-shrink:0;">P1</div>'
    )


def _pixel_starter_icon(idx: int) -> str:
    accents = ("#FBBF24", "#34D399", "#38BDF8", "#F59E0B", "#C084FC", "#FB7185")
    accent = accents[idx % len(accents)]
    return (
        f'<div aria-hidden="true" style="display:inline-flex;align-items:center;justify-content:center;'
        f'min-width:26px;height:22px;padding:0 6px;border-radius:6px;'
        f'background:rgba(255,255,255,0.04);border:1px solid rgba(255,255,255,0.10);'
        f'border-top:2px solid {accent};color:{accent};'
        f'font-family:\'JetBrains Mono\',monospace;font-size:10px;font-weight:600;flex-shrink:0;">'
        f'{idx + 1:02d}</div>'
    )


def _inject_pixel_css(manual_field_css: str = "") -> None:
    st.html(
        f"""
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap');

  .stApp {{
    background-color: {DARK_PALETTE["bg"]};
    background-image:
      radial-gradient(ellipse 85% 42% at 50% -12%, rgba(255, 255, 255, 0.055), transparent 72%),
      radial-gradient(ellipse 65% 48% at 94% 4%, rgba(225, 6, 0, 0.14), transparent 70%),
      radial-gradient(ellipse 36% 24% at 5% 100%, rgba(225, 6, 0, 0.055), transparent 74%);
    color: {DARK_PALETTE["text"]};
  }}
  header[data-testid="stHeader"] {{
    background: rgba(9, 10, 13, 0.52) !important;
    backdrop-filter: blur(18px) saturate(155%);
    -webkit-backdrop-filter: blur(18px) saturate(155%);
    border-bottom: 1px solid rgba(255, 255, 255, 0.07);
  }}
  header[data-testid="stHeader"] [data-testid="stToolbar"] {{
    background: transparent !important;
  }}
  .px-font {{
    font-family: 'Space Grotesk', 'Inter', system-ui, -apple-system, sans-serif !important;
    letter-spacing: -0.015em;
  }}
  .px-kerb {{
    height: 1px;
    width: 100%;
    background: linear-gradient(90deg, rgba(255,255,255,0.14), rgba(255,255,255,0.03));
    margin: 14px 0;
  }}
  .px-checker {{
    display: none;
  }}
  .px-banner {{
    background: rgba(18, 20, 27, 0.78);
    backdrop-filter: blur(20px) saturate(145%);
    -webkit-backdrop-filter: blur(20px) saturate(145%);
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 16px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.07), 0 14px 36px rgba(0, 0, 0, 0.42);
    padding: 16px 20px;
    margin-bottom: 16px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 14px;
  }}
  .px-title {{
    font-family: 'Space Grotesk', 'Inter', system-ui, sans-serif;
    font-size: 20px;
    font-weight: 700;
    letter-spacing: -0.025em;
    color: #F5F6F8;
    margin: 0;
  }}
  .px-sub {{
    font-size: 12.5px;
    color: {DARK_PALETTE["muted"]};
    font-family: 'Inter', system-ui, sans-serif;
    margin-top: 3px;
  }}
  .px-pill {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 10.5px;
    font-weight: 600;
    font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, monospace;
    border: 1px solid rgba(255, 255, 255, 0.11);
    background: rgba(255, 255, 255, 0.04);
    color: #E5E7EB;
    letter-spacing: 0.04em;
  }}
  .px-pill-ok {{
    border-color: rgba(52, 211, 153, 0.35);
    background: rgba(52, 211, 153, 0.11);
    color: #6EE7B7;
  }}
  .px-pill-warn {{
    border-color: rgba(251, 191, 36, 0.38);
    background: rgba(251, 191, 36, 0.11);
    color: #FDE68A;
  }}
  .px-pill-red {{
    border-color: rgba(225, 6, 0, 0.45);
    background: rgba(225, 6, 0, 0.14);
    color: #FCA5A5;
  }}
  .px-pill-cyan {{
    border-color: rgba(56, 189, 248, 0.38);
    background: rgba(56, 189, 248, 0.11);
    color: #7DD3FC;
  }}
  .px-sidebar-head {{
    display: flex;
    align-items: center;
    gap: 11px;
    background: rgba(20, 23, 32, 0.80);
    backdrop-filter: blur(14px);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 12px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.06);
    padding: 10px 12px;
    margin-bottom: 12px;
  }}
  .px-sidebar-card {{
    background: rgba(20, 23, 32, 0.78);
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 10px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.04);
    padding: 10px 12px;
    margin: 8px 0 10px 0;
    font-size: 12px;
    font-family: 'JetBrains Mono', ui-monospace, monospace;
    font-variant-numeric: tabular-nums;
  }}
  .px-turn-user {{
    background: rgba(18, 20, 27, 0.72);
    backdrop-filter: blur(14px);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-left: 3px solid #E10600;
    border-radius: 12px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.05), 0 8px 24px rgba(0, 0, 0, 0.28);
    padding: 12px 16px;
    margin: 12px 0 10px 0;
  }}
  .px-starter-card {{
    background: rgba(18, 20, 27, 0.72);
    backdrop-filter: blur(16px);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 12px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.05), 0 8px 24px rgba(0, 0, 0, 0.28);
    padding: 14px 15px;
    margin-bottom: 8px;
    transition: border-color 160ms ease, transform 160ms ease;
  }}
  .px-model-card {{
    background: rgba(18, 20, 27, 0.78);
    backdrop-filter: blur(18px) saturate(135%);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 14px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.06), 0 10px 28px rgba(0, 0, 0, 0.34);
    padding: 16px 18px;
    margin-bottom: 6px;
  }}
  .px-model-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    padding-bottom: 10px;
    border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    margin-bottom: 12px;
  }}
  .px-model-foot {{
    margin-top: 14px;
    padding-top: 10px;
    border-top: 1px solid rgba(255, 255, 255, 0.07);
    font-size: 11px;
    color: #9CA3AF;
    font-family: 'JetBrains Mono', ui-monospace, monospace;
    font-variant-numeric: tabular-nums;
  }}
  .px-clarify-card {{
    background: rgba(251, 191, 36, 0.08);
    backdrop-filter: blur(14px);
    border: 1px solid rgba(251, 191, 36, 0.32);
    border-left: 3px solid #FBBF24;
    border-radius: 12px;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.28);
    padding: 13px 16px;
    margin: 8px 0 10px 0;
  }}
  .px-oos-card {{
    background: rgba(20, 23, 32, 0.72);
    backdrop-filter: blur(14px);
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-left: 3px solid #9CA3AF;
    border-radius: 12px;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.28);
    padding: 13px 16px;
    margin: 8px 0 10px 0;
  }}
  .px-cache-bar {{
    background: rgba(18, 20, 27, 0.74);
    backdrop-filter: blur(16px);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 12px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.05), 0 8px 24px rgba(0, 0, 0, 0.26);
    padding: 10px 14px;
    margin: 10px 0 8px 0;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }}
  .px-chip {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 11.5px;
    background: rgba(255, 255, 255, 0.04);
    border: 1px solid rgba(255, 255, 255, 0.12);
    color: #F5F6F8;
  }}
  .px-field-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-top: 8px;
    margin-bottom: -2px;
    font-size: 12px;
    color: #E5E7EB;
  }}
  .px-state-tag {{
    font-family: 'JetBrains Mono', ui-monospace, monospace;
    font-size: 9.5px;
    font-weight: 600;
    padding: 2px 7px;
    border-radius: 999px;
    letter-spacing: 0.04em;
  }}
  .px-tag-default {{
    background: rgba(255, 255, 255, 0.04);
    color: #9CA3AF;
    border: 1px solid rgba(255, 255, 255, 0.10);
  }}
  .px-tag-edited {{
    background: rgba(56, 189, 248, 0.12);
    color: #7DD3FC;
    border: 1px solid rgba(56, 189, 248, 0.38);
  }}
  .px-tag-invalid {{
    background: rgba(251, 113, 133, 0.12);
    color: #FDA4AF;
    border: 1px solid rgba(251, 113, 133, 0.42);
  }}
  .px-fact-hit {{
    background: rgba(52, 211, 153, 0.14);
    color: #6EE7B7;
    border: 1px solid rgba(52, 211, 153, 0.35);
    border-radius: 4px;
    padding: 0 5px;
    font-weight: 600;
  }}

  /* Spatial + Swiss Minimalist styling for native Streamlit controls */
  [data-testid="stButton"] button,
  [data-testid="stDownloadButton"] button {{
    border-radius: 9px !important;
    border: 1px solid rgba(255, 255, 255, 0.12) !important;
    background: rgba(24, 27, 36, 0.85) !important;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.06), 0 4px 12px rgba(0, 0, 0, 0.25) !important;
    font-family: 'Inter', system-ui, sans-serif !important;
    font-size: 12.5px !important;
    font-weight: 600 !important;
    letter-spacing: 0.01em !important;
    color: #F5F6F8 !important;
    height: auto !important;
    min-height: 2.5rem !important;
    padding: 7px 12px !important;
    white-space: normal !important;
    line-height: 1.3 !important;
    transition: transform 120ms cubic-bezier(0.2, 0.8, 0.2, 1), border-color 140ms ease, background-color 140ms ease !important;
  }}
  [data-testid="stButton"] button p,
  [data-testid="stDownloadButton"] button p,
  [data-testid="stButton"] button [data-testid="stMarkdownContainer"],
  [data-testid="stDownloadButton"] button [data-testid="stMarkdownContainer"] {{
    white-space: normal !important;
    overflow: visible !important;
    text-overflow: clip !important;
    line-height: 1.3 !important;
    text-align: center !important;
  }}
  [data-testid="stButton"] button[kind="primary"] {{
    background: linear-gradient(180deg, #E10600 0%, #B80500 100%) !important;
    border-color: rgba(255, 120, 112, 0.45) !important;
    color: #FFFFFF !important;
  }}
  [data-testid="stButton"] button:hover,
  [data-testid="stDownloadButton"] button:hover {{
    border-color: rgba(255, 255, 255, 0.28) !important;
    background: rgba(34, 38, 50, 0.92) !important;
  }}
  [data-testid="stButton"] button[kind="primary"]:hover {{
    border-color: rgba(255, 180, 175, 0.7) !important;
    background: linear-gradient(180deg, #F2150F 0%, #C70700 100%) !important;
  }}
  [data-testid="stButton"] button:active,
  [data-testid="stDownloadButton"] button:active {{
    transform: scale(0.985) !important;
  }}
  [data-testid="stMetric"] {{
    background: rgba(18, 20, 27, 0.76) !important;
    border: 1px solid rgba(255, 255, 255, 0.09) !important;
    border-radius: 12px !important;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.05) !important;
    padding: 12px 14px !important;
    height: 100% !important;
  }}
  [data-testid="stMetricLabel"],
  [data-testid="stMetricLabel"] > div,
  [data-testid="stMetricLabel"] p {{
    font-family: 'JetBrains Mono', ui-monospace, monospace !important;
    font-size: 10.5px !important;
    text-transform: uppercase !important;
    color: #9CA3AF !important;
    letter-spacing: 0.05em !important;
    white-space: normal !important;
    overflow: visible !important;
    text-overflow: clip !important;
    line-height: 1.3 !important;
  }}
  [data-testid="stMetricValue"],
  [data-testid="stMetricValue"] > div {{
    font-family: 'Space Grotesk', 'Inter', system-ui, sans-serif !important;
    font-variant-numeric: tabular-nums !important;
    font-size: clamp(1.1rem, 1.55vw, 1.5rem) !important;
    white-space: normal !important;
    overflow: visible !important;
    text-overflow: clip !important;
    line-height: 1.25 !important;
    overflow-wrap: break-word !important;
  }}
  [data-testid="stExpander"] {{
    border: 1px solid rgba(255, 255, 255, 0.09) !important;
    border-radius: 12px !important;
    background: rgba(16, 18, 24, 0.76) !important;
    backdrop-filter: blur(14px) !important;
    overflow: hidden !important;
  }}
  [data-testid="stExpander"] summary {{
    font-family: 'Inter', system-ui, sans-serif !important;
    font-size: 13px !important;
    font-weight: 600 !important;
    background: rgba(22, 25, 34, 0.72) !important;
  }}
  button[role="tab"] {{
    font-family: 'Inter', system-ui, sans-serif !important;
    font-size: 12.5px !important;
    font-weight: 600 !important;
    border-radius: 8px 8px 0 0 !important;
  }}
  button[role="tab"][aria-selected="true"] {{
    border-bottom: 2px solid #E10600 !important;
    color: #F5F6F8 !important;
  }}
  [data-testid="stRadio"] > div[role="radiogroup"] label {{
    border: 1px solid rgba(255, 255, 255, 0.10) !important;
    border-radius: 9px !important;
    background: rgba(20, 23, 32, 0.78) !important;
    padding: 5px 12px !important;
    margin-right: 6px !important;
    transition: border-color 140ms ease, background-color 140ms ease !important;
  }}
  [data-testid="stChatInput"] > div,
  [data-testid="stSelectbox"] > div > div,
  [data-testid="stTextInput"] > div > div,
  [data-testid="stAlert"] {{
    border-radius: 10px !important;
  }}
  [data-testid="stChatInput"] > div {{
    border: 1px solid rgba(255, 255, 255, 0.15) !important;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.05), 0 10px 28px rgba(0, 0, 0, 0.36) !important;
    background: rgba(18, 20, 27, 0.88) !important;
    backdrop-filter: blur(16px) !important;
  }}
  [data-testid="stAppDeployButton"] {{
    display: none !important;
  }}
  [data-testid="stStatusWidget"] {{
    background: rgba(18, 20, 27, 0.85) !important;
    backdrop-filter: blur(14px) !important;
    border: 1px solid rgba(255, 255, 255, 0.12) !important;
    border-radius: 999px !important;
    padding: 2px 10px !important;
    font-family: 'JetBrains Mono', ui-monospace, monospace !important;
  }}

  @keyframes sp-pulse {{
    0%, 100% {{
      opacity: 0.45;
      transform: scale(0.92);
    }}
    50% {{
      opacity: 1;
      transform: scale(1.1);
    }}
  }}
  @keyframes sp-sweep {{
    0% {{
      transform: translateX(-100%);
    }}
    100% {{
      transform: translateX(320%);
    }}
  }}
  .px-loader-card {{
    background: rgba(18, 20, 27, 0.82);
    backdrop-filter: blur(18px) saturate(140%);
    border: 1px solid rgba(255, 255, 255, 0.11);
    border-radius: 14px;
    box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.06), 0 12px 30px rgba(0, 0, 0, 0.38);
    margin: 10px 0 12px 0;
    overflow: hidden;
  }}
  .px-loader-body {{
    padding: 14px 18px 16px 18px;
  }}
  .px-loader-top {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 10px;
    margin-bottom: 12px;
  }}
  .px-live-dot {{
    width: 8px;
    height: 8px;
    border-radius: 999px;
    background: #E10600;
    box-shadow: 0 0 10px rgba(225, 6, 0, 0.8);
    animation: sp-pulse 1.2s ease-in-out infinite;
  }}
  .px-rail {{
    position: relative;
    height: 3px;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.08);
    overflow: hidden;
  }}
  .px-rail-sweep {{
    width: 32%;
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, transparent, #E10600, #38BDF8, transparent);
    animation: sp-sweep 1.35s cubic-bezier(0.4, 0, 0.2, 1) infinite;
  }}
  @media (prefers-reduced-motion: reduce) {{
    .px-live-dot, .px-rail-sweep {{
      animation: none !important;
    }}
    .px-rail-sweep {{
      width: 100%;
      opacity: 0.7;
    }}
  }}
  @media (prefers-reduced-transparency: reduce) {{
    .px-banner, .px-model-card, .px-turn-user, .px-starter-card, .px-cache-bar, .px-loader-card {{
      background: #12141B !important;
      backdrop-filter: none !important;
      -webkit-backdrop-filter: none !important;
    }}
    header[data-testid="stHeader"] {{
      background: #12141B !important;
      backdrop-filter: none !important;
      -webkit-backdrop-filter: none !important;
    }}
  }}
  button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible {{
    outline: 2px solid #38BDF8 !important;
    outline-offset: 2px !important;
  }}
  {manual_field_css}
</style>
"""
    )


@contextmanager
def _pixel_loader(title: str, subtitle: str) -> Iterator[None]:
    """Show a Spatial Swiss progress rail loader while work executes."""
    placeholder = st.empty()
    placeholder.html(
        f"""
<div class="px-loader-card" role="status" aria-live="polite">
  <div class="px-loader-body">
    <div class="px-loader-top">
      <div>
        <div class="px-font" style="font-size:13px;font-weight:600;color:#F5F6F8;letter-spacing:-0.01em;">
          {html.escape(title)}
        </div>
        <div style="font-size:12px;color:#9CA3AF;font-family:'Inter',system-ui,sans-serif;margin-top:3px;">
          {html.escape(subtitle)}
        </div>
      </div>
      <div style="display:inline-flex;align-items:center;gap:6px;padding:4px 10px;border-radius:999px;background:rgba(255,255,255,0.04);border:1px solid rgba(255,255,255,0.09);">
        <div class="px-live-dot" aria-hidden="true"></div>
        <span style="font-family:'JetBrains Mono',monospace;font-size:10px;color:#9CA3AF;">PROCESSING</span>
      </div>
    </div>
    <div class="px-rail" aria-hidden="true">
      <div class="px-rail-sweep"></div>
    </div>
  </div>
</div>
"""
    )
    try:
        yield
    finally:
        placeholder.empty()


@st.cache_resource
def _load_parser_cached(mode: str) -> Member1Pipeline:
    return Member1Pipeline(mode=mode)


def _get_parser(mode: str) -> tuple[Member1Pipeline, str | None]:
    try:
        return _load_parser_cached(mode), None
    except Exception as exc:  # fallback cleanly if neural dependency is absent
        return _load_parser_cached("rule"), f"Classifier mode '{mode}' unavailable ({exc}); using rule mode."


@st.cache_resource
def _load_label_index() -> EntityLabelIndex:
    return EntityLabelIndex()


@st.cache_resource
def _load_race_catalog() -> HistoricalRaceCatalog:
    return HistoricalRaceCatalog()


@st.cache_resource
def _load_prediction_components() -> tuple[PodiumPredictionService, PodiumPredictionExplainer]:
    service = PodiumPredictionService()
    explainer = PodiumPredictionExplainer(service)
    return service, explainer


def _default_llm_provider() -> str:
    try:
        get_groq_api_key()
        return "groq"
    except RuntimeError:
        return "openrouter"


def _get_answer_client(provider: str = "openrouter") -> tuple[Any, bool]:
    if provider == "groq":
        try:
            get_groq_api_key()
        except RuntimeError:
            return UnavailableAnswerClient(), False
        try:
            return RetryingAnswerClient(GroqClient.from_env(timeout_seconds=60.0)), True
        except Exception:
            return UnavailableAnswerClient(), False

    try:
        get_llm_api_key()
    except RuntimeError:
        return UnavailableAnswerClient(), False
    try:
        return RetryingAnswerClient(OpenRouterClient.from_env(timeout_seconds=45.0)), True
    except Exception:
        return UnavailableAnswerClient(), False


def _is_neo4j_configured() -> bool:
    try:
        Neo4jConfig.load()
        return True
    except Exception:
        return False


def _init_session() -> ConversationSession:
    if "m4_session" not in st.session_state:
        st.session_state["m4_session"] = ConversationSession()
    if "active_view" not in st.session_state:
        st.session_state["active_view"] = VIEW_CHAT
    if "pending_active_view" in st.session_state:
        st.session_state["active_view"] = st.session_state.pop("pending_active_view")
    if "pred_mode" not in st.session_state:
        st.session_state["pred_mode"] = "Historical Race Lookup"
    if "pending_pred_mode" in st.session_state:
        st.session_state["pred_mode"] = st.session_state.pop("pending_pred_mode")
    if "pred_result" not in st.session_state:
        st.session_state["pred_result"] = None
    if "pred_llm_comparison" not in st.session_state:
        st.session_state["pred_llm_comparison"] = None
    return st.session_state["m4_session"]


def _get_logger(session: ConversationSession) -> TurnLogger:
    return TurnLogger(default_log_path(session.session_id))


def _relative_log_label(logger: TurnLogger) -> str:
    try:
        return logger.log_path.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return logger.log_path.name


def _run_chat_question(
    session: ConversationSession,
    question: str,
    *,
    classifier_mode: str,
    model_pair: tuple[str, str],
    prompt_style: str,
    provider: str = "openrouter",
) -> None:
    parser, warn_msg = _get_parser(classifier_mode)
    if warn_msg:
        st.session_state["classifier_warning"] = warn_msg
    else:
        st.session_state.pop("classifier_warning", None)

    answer_client, _ = _get_answer_client(provider)
    label_index = _load_label_index()
    logger = _get_logger(session)

    with _pixel_loader(
        "BOX BOX · QUERYING NEO4J KG & COMPARING 2 MODELS",
        "Running intent parser, parameterized Cypher template, and grounded LLMs...",
    ):
        with Neo4jReadOnlyClient() as graph_client:
            handle_chat_message(
                session,
                question,
                parser=parser,
                graph_client=graph_client,
                answer_client=answer_client,
                model_pair=model_pair,
                prompt_style=prompt_style,
                classifier_mode=parser.mode,
                label_index=label_index,
                logger=logger,
            )


def _run_clarification_choice(
    session: ConversationSession,
    choice: Mapping[str, Any],
    *,
    classifier_mode: str,
    model_pair: tuple[str, str],
    prompt_style: str,
    provider: str = "openrouter",
) -> None:
    answer_client, _ = _get_answer_client(provider)
    label_index = _load_label_index()
    logger = _get_logger(session)
    with _pixel_loader(
        "RACE CONTROL · RESOLVING CLARIFICATION",
        "Applying chosen entity/metric and querying Neo4j knowledge graph...",
    ):
        with Neo4jReadOnlyClient() as graph_client:
            apply_clarification_choice(
                session,
                choice,
                graph_client=graph_client,
                answer_client=answer_client,
                model_pair=model_pair,
                prompt_style=prompt_style,
                classifier_mode=classifier_mode,
                label_index=label_index,
                logger=logger,
            )


def _render_sidebar(
    session: ConversationSession,
    logger: TurnLogger,
) -> tuple[tuple[str, str], str, str, str, bool]:
    with st.sidebar:
        st.html(
            f'<div class="px-sidebar-head">'
            f'{_f1_logo_html(width=60, height=25)}'
            f'<div><div class="px-font" style="font-size:13px;font-weight:700;color:#F4F6FB;">RACE CONTROL</div>'
            f'<div style="font-size:10.5px;color:#9BA7C9;font-family:ui-monospace,monospace;">PIT-WALL CONFIG</div></div>'
            f'</div>'
        )

    default_provider = _default_llm_provider()
    provider = st.sidebar.radio(
        "LLM Provider",
        options=["groq", "openrouter"],
        index=0 if default_provider == "groq" else 1,
        horizontal=True,
        format_func=lambda p: "Groq" if p == "groq" else "OpenRouter",
        key="cfg_llm_provider",
    )
    provider_models = list(UI_MODELS_BY_PROVIDER[provider])
    model_a = st.sidebar.selectbox(
        "Model A (Primary)",
        options=provider_models,
        index=0,
        format_func=format_model_label,
        key=f"cfg_model_a_{provider}",
    )
    model_b_choices = [m for m in provider_models if m != model_a]
    model_b = st.sidebar.selectbox(
        "Model B (Comparison)",
        options=model_b_choices,
        index=0,
        format_func=format_model_label,
        key=f"cfg_model_b_{provider}",
    )
    prompt_style = st.sidebar.radio(
        "Prompt Style",
        options=["zero_shot", "few_shot"],
        index=0,
        horizontal=True,
        key="cfg_prompt_style",
    )
    classifier_mode = st.sidebar.selectbox(
        "Intent Classifier Mode",
        options=["rule", "embedding", "hybrid"],
        index=0,
        key="cfg_classifier_mode",
    )

    with st.sidebar:
        st.html('<div class="px-kerb"></div>')
    st.sidebar.markdown("### Diagnostics & State")
    highlight_facts = st.sidebar.toggle(
        "Highlight Verified Facts",
        value=True,
        key="cfg_highlight_facts",
    )

    if st.sidebar.button("Test Neo4j Connection", width="stretch"):
        with _pixel_loader(
            "TELEMETRY CHECK · PINGING NEO4J",
            "Verifying read-only Neo4j AuraDB connectivity...",
        ):
            try:
                with Neo4jReadOnlyClient() as graph:
                    ok = graph.verify_connectivity()
                st.session_state["neo4j_probe"] = ("ok", "Neo4j read-only connection verified.") if ok else ("err", "Neo4j check failed.")
            except Neo4jClientError as exc:
                st.session_state["neo4j_probe"] = ("err", str(exc))

    probe = st.session_state.get("neo4j_probe")
    if probe:
        if probe[0] == "ok":
            st.sidebar.success(probe[1])
        else:
            st.sidebar.error(probe[1])

    cache = session.cache
    with st.sidebar:
        st.html(
            f'<div class="px-sidebar-card">'
            f'<div class="px-font" style="font-size:10px;color:#FFD700;margin-bottom:5px;">LIVE CACHE TELEMETRY</div>'
            f'<div><span style="color:#9BA7C9;">Intent:</span> <span style="color:#F4F6FB;">{html.escape(cache.intent or "None")}</span></div>'
            f'<div><span style="color:#9BA7C9;">Metric:</span> <span style="color:#F4F6FB;">{html.escape(cache.metric or "None")}</span></div>'
            f'<div><span style="color:#9BA7C9;">Status:</span> <span style="color:#00E5FF;">{html.escape(cache.status)}</span></div>'
            f'</div>'
        )
    col_r1, col_r2 = st.sidebar.columns(2)
    with col_r1:
        if st.button("Reset Cache", width="stretch"):
            session.reset_cache()
            st.rerun()
    with col_r2:
        if st.button("Clear Chat", width="stretch"):
            session.clear_history()
            st.rerun()

    with st.sidebar:
        st.html('<div class="px-kerb"></div>')
    telemetry = compute_session_telemetry(session.history)
    if telemetry["total_turns"] > 0:
        model_rows_list: list[str] = []
        for m in telemetry["model_stats"]:
            avg_txt = f"{m['avg_latency_s']:.2f}s" if m["avg_latency_s"] is not None else "—"
            model_rows_list.append(
                f'<div style="font-size:11px;color:#9BA7C9;margin-top:2px;">'
                f'{html.escape(str(m["display_name"]))}: '
                f'<span style="color:#F4F6FB;">{avg_txt}</span> '
                f'({m["grounded"]}/{m["calls"]})</div>'
            )
        model_rows_html = "".join(model_rows_list)
        with st.sidebar:
            st.html(
                '<div class="px-sidebar-card">'
                '<div class="px-font" style="font-size:10px;color:#00E5FF;margin-bottom:5px;">SESSION SCOREBOARD</div>'
                f'<div><span style="color:#9BA7C9;">Laps / Follow-ups:</span> <span style="color:#F4F6FB;">{telemetry["total_turns"]} / {telemetry["followup_turns"]}</span></div>'
                f'<div><span style="color:#9BA7C9;">Grounded / Fallback:</span> <span style="color:#22FF88;">{telemetry["grounded_calls"]}</span> / <span style="color:#FF4D6D;">{telemetry["fallback_calls"]}</span></div>'
                f'<div><span style="color:#9BA7C9;">Total Tokens:</span> <span style="color:#FFD700;">{telemetry["total_tokens"]:,}</span></div>'
                f'{model_rows_html}'
                '</div>'
            )

    log_count = logger.record_count()
    st.sidebar.markdown("### Turn Logs & Export")
    st.sidebar.caption(f"Path: `{_relative_log_label(logger)}`")
    st.sidebar.caption(f"Logged records: **{log_count}**")
    st.sidebar.download_button(
        "Download Session JSONL",
        data=logger.read_text() or "",
        file_name=logger.log_path.name,
        mime="application/x-ndjson",
        disabled=log_count == 0,
        width="stretch",
    )
    st.sidebar.download_button(
        "Export Session Report (.md)",
        data=export_session_markdown(session, label_index=_load_label_index())
        if session.history
        else "",
        file_name=f"{logger.log_path.stem}_report.md",
        mime="text/markdown",
        disabled=len(session.history) == 0,
        width="stretch",
    )

    demo_steps = compute_demo_checklist(
        session.history,
        has_prediction=bool(st.session_state.get("pred_result")),
    )
    demo_done = sum(1 for item in demo_steps if item["done"])
    with st.sidebar.expander(f"Demo Tour ({demo_done}/{len(demo_steps)} Laps)", expanded=False):
        demo_rows_html = "".join(
            f'<div style="display:flex;align-items:flex-start;gap:8px;margin-bottom:6px;font-size:11.5px;">'
            f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:11px;font-weight:600;color:{"#34D399" if item["done"] else "#6B7280"};">'
            f'{"&#10003;" if item["done"] else "&#9675;"}</span>'
            f'<div><div style="color:{"#F5F6F8" if item["done"] else "#9CA3AF"};font-weight:600;">{html.escape(item["label"])}</div>'
            f'<div style="font-size:10.5px;color:#6B7280;">{html.escape(item["hint"])}</div></div>'
            f'</div>'
            for item in demo_steps
        )
        st.html(f'<div class="px-sidebar-card">{demo_rows_html}</div>')

    return (model_a, model_b), prompt_style, classifier_mode, provider, highlight_facts


def _render_entity_cache_bar(session: ConversationSession, label_index: EntityLabelIndex) -> None:
    cache = session.cache
    status_badge = {
        "updated": '<span class="px-pill px-pill-ok">UPDATED</span>',
        "preserved": '<span class="px-pill px-pill-warn">PRESERVED</span>',
        "cleared": '<span class="px-pill">CLEARED</span>',
        "empty": '<span class="px-pill">EMPTY</span>',
    }.get(cache.status, '<span class="px-pill">ACTIVE</span>')

    chips_html: list[str] = [
        '<span class="px-font" style="font-size:10.5px;font-weight:700;letter-spacing:0.06em;color:#FFD700;">RADIO MEMORY</span>',
        status_badge,
        f'<span class="px-chip"><span style="color:#9BA7C9;">Intent:</span> <code>{html.escape(cache.intent or "—")}</code></span>',
        f'<span class="px-chip"><span style="color:#9BA7C9;">Metric:</span> <code>{html.escape(cache.metric or "—")}</code></span>',
    ]

    for slot_key, raw_val in cache.entities.items():
        slot_name = SLOT_DISPLAY_NAMES.get(slot_key, slot_key)
        val_label = label_index.format_slot(slot_key, raw_val)
        color = (
            constructor_livery_color(val_label)
            if slot_key == "constructor_id"
            else SLOT_COLORS.get(slot_key, "#64748B")
        )
        tag = ""
        if slot_key in cache.updated_slots:
            tag = ' <span class="px-font" style="color:#22FF88;font-size:9px;font-weight:700;">NEW</span>'
        elif slot_key in cache.retained_slots:
            tag = ' <span class="px-font" style="color:#FFD700;font-size:9px;font-weight:700;">KEPT</span>'
        chips_html.append(
            f'<span class="px-chip" style="border-color:{color};">'
            f'<span style="color:{color};font-weight:700;">{html.escape(slot_name)}</span> '
            f'{html.escape(val_label)}{tag}</span>'
        )

    c_bar, c_btn = st.columns([0.88, 0.12], vertical_alignment="center")
    with c_bar:
        st.html(f'<div class="px-cache-bar">{"".join(chips_html)}</div>')
    with c_btn:
        if st.button("Reset", key="inline_cache_reset", width="stretch"):
            session.reset_cache()
            st.rerun()


def _render_model_comparison_cards(
    turn: Mapping[str, Any],
    *,
    highlight_facts: bool = False,
) -> None:
    answers = list(turn.get("answers") or ())
    if not answers:
        return
    fact_tokens = (
        extract_verified_fact_tokens(turn.get("rows") or ())
        if highlight_facts
        else []
    )
    cols = st.columns(len(answers))
    for col, ans in zip(cols, answers):
        with col:
            model_id = str(ans.get("model_id") or "")
            friendly = MODEL_DISPLAY_NAMES.get(model_id, model_id)
            err = ans.get("error")
            used_fallback = bool(ans.get("used_fallback"))
            in_tok = ans.get("input_tokens")
            out_tok = ans.get("output_tokens")
            lat = float(ans.get("latency_seconds") or 0.0)
            tok_str = (
                f"In: {in_tok} · Out: {out_tok}"
                if in_tok is not None or out_tok is not None
                else "Tokens: —"
            )
            badge = (
                '<span class="px-pill px-pill-red">FALLBACK</span>'
                if used_fallback
                else '<span class="px-pill px-pill-ok">GROUNDED</span>'
            )
            answer_html = format_answer_html(
                str(ans.get("answer") or ""),
                verified_tokens=fact_tokens if (highlight_facts and not used_fallback) else None,
            )
            st.html(
                f'<div class="px-model-card">'
                f'<div class="px-model-head">'
                f'<div><div class="px-font" style="font-size:12px;font-weight:700;color:#F4F6FB;">{html.escape(friendly)}</div>'
                f'<div style="font-size:10.5px;color:#9BA7C9;font-family:ui-monospace,monospace;">{html.escape(model_id)} · {html.escape(str(turn.get("prompt_style") or ""))}</div></div>'
                f'{badge}'
                f'</div>'
                f'<div style="font-size:14px;line-height:1.55;color:#F4F6FB;">{answer_html}</div>'
                f'<div class="px-model-foot">Latency: {lat:.2f}s · {html.escape(tok_str)}</div>'
                f'</div>'
            )
            if err:
                st.error(str(err))


def _render_retrieval_trace_drawer(turn: Mapping[str, Any]) -> None:
    # Out-of-scope turns expose ZERO retrieval trace per contract.
    if turn.get("status") == "out_of_scope" or turn.get("trace") is None:
        return
    trace = turn["trace"]
    tables = turn.get("trace_tables") or {}
    row_count = len(turn.get("rows") or ())
    template_name = str(trace.get("template_name") or turn.get("template_name") or "template")

    with st.expander(f"Retrieval Trace · {template_name} ({row_count} row{'s' if row_count != 1 else ''})", expanded=False):
        meta_cols = st.columns(5)
        meta_cols[0].metric("Intent", str(trace.get("intent") or "-"))
        meta_cols[1].metric("Metric", str(trace.get("metric") or "-"))
        meta_cols[2].metric("Template", template_name)
        meta_cols[3].metric("Policy", str(trace.get("policy_status") or "-"))
        meta_cols[4].metric("Evidence", str(trace.get("evidence_status") or "-"))

        tab_graph, tab_tables, tab_rows, tab_cypher = st.tabs(
            ["Graph", "Statements & Tables", "Raw Rows", "Cypher & Params"]
        )

        with tab_graph:
            if tables.get("has_graph"):
                viz_mode = st.radio(
                    "Renderer",
                    options=["Interactive SVG", "Static Matplotlib"],
                    horizontal=True,
                    key=f"viz_mode_{turn['turn_id']}",
                )
                if viz_mode == "Interactive SVG":
                    svg_html = render_interactive_subgraph_html(trace, height=460)
                    if svg_html:
                        st.iframe(
                            svg_html,
                            height=470,
                            alt=f"Interactive knowledge graph evidence subgraph for {template_name}",
                        )
                else:
                    fig = render_subgraph_matplotlib(trace)
                    if fig is not None:
                        png_bytes = figure_to_png_bytes(fig)
                        st.image(
                            png_bytes,
                            width="stretch",
                            alt=f"Static Neo4j evidence subgraph for {template_name}",
                        )
                        st.download_button(
                            "Download Subgraph PNG",
                            data=png_bytes,
                            file_name=f"subgraph_turn_{turn['turn_id']}.png",
                            mime="image/png",
                            key=f"dl_subgraph_{turn['turn_id']}",
                        )
            else:
                st.info(
                    f"Aggregate or tabular query (`{template_name}`): returned scalar/table values scoped to `{turn.get('scope') or 'registered KG template'}` without individual event-path edges."
                )

        with tab_tables:
            statements = tables.get("statements") or tables.get("raw_statements") or []
            if statements:
                st.markdown("**Directed Relationship Statements**")
                for stmt in statements[:25]:
                    st.markdown(f"- `{stmt}`")
            else:
                st.caption("No edge relationship statements for this aggregate/scalar trace.")

            tcol1, tcol2 = st.columns(2)
            with tcol1:
                st.markdown("**Node Table**")
                st.dataframe(
                    tables.get("node_rows") or [],
                    width="stretch",
                    hide_index=True,
                    alt=f"Retrieved Neo4j evidence nodes for {template_name}",
                )
            with tcol2:
                st.markdown("**Edge Table**")
                st.dataframe(
                    tables.get("edge_rows") or [],
                    width="stretch",
                    hide_index=True,
                    alt=f"Retrieved Neo4j evidence edges for {template_name}",
                )

        with tab_rows:
            rows = turn.get("rows") or []
            if rows:
                st.dataframe(
                    rows,
                    width="stretch",
                    hide_index=True,
                    alt=f"Raw Neo4j result rows for {template_name}",
                )
            else:
                st.info("0 rows returned from Neo4j.")

        with tab_cypher:
            if trace.get("cypher"):
                st.code(str(trace["cypher"]).strip(), language="cypher")
            st.markdown("**Bound Parameters (no user string interpolation)**")
            st.json(trace.get("parameters") or {})
            answers = turn.get("answers") or []
            if answers and answers[0].get("prompt"):
                with st.expander("Exact 3-Part LLM Prompt Sent", expanded=False):
                    st.code(str(answers[0]["prompt"]), language="text")


def _render_chat_view(
    session: ConversationSession,
    model_pair: tuple[str, str],
    prompt_style: str,
    classifier_mode: str,
    provider: str = "openrouter",
    highlight_facts: bool = True,
) -> None:
    label_index = _load_label_index()
    if st.session_state.get("classifier_warning"):
        st.warning(st.session_state["classifier_warning"])

    if not session.history:
        st.markdown("#### Hotlap Starter Queries")
        st.caption("Click any telemetry prompt to test multi-hop retrieval, subgraph visualization, clarifications, or refusals.")
        cols = st.columns(3)
        for idx, item in enumerate(STARTER_PROMPTS):
            with cols[idx % 3]:
                st.html(
                    f'<div class="px-starter-card">'
                    f'<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">'
                    f'<div>'
                    f'<div class="px-font" style="font-size:9.5px;font-weight:700;color:#00E5FF;text-transform:uppercase;letter-spacing:0.05em;">{html.escape(item["tag"])}</div>'
                    f'<div class="px-font" style="font-size:13px;font-weight:700;color:#F4F6FB;margin:6px 0 4px 0;">{html.escape(item["title"])}</div>'
                    f'</div>'
                    f'{_pixel_starter_icon(idx)}'
                    f'</div>'
                    f'<div style="font-size:12.5px;color:#CBD5E1;margin-bottom:4px;">"{html.escape(item["question"])}"</div>'
                    f'<div style="font-size:11px;color:#9BA7C9;font-family:ui-monospace,monospace;">{html.escape(item["hint"])}</div>'
                    f'</div>'
                )
                if st.button("Run Query", key=f"starter_{idx}", width="stretch"):
                    _run_chat_question(
                        session,
                        item["question"],
                        classifier_mode=classifier_mode,
                        model_pair=model_pair,
                        prompt_style=prompt_style,
                        provider=provider,
                    )
                    st.rerun()

    for idx, turn in enumerate(session.history):
        is_latest = idx == len(session.history) - 1
        st.html(
            f'<div class="px-turn-user">'
            f'<span class="px-pill px-pill-cyan" style="margin-right:8px;">T{int(turn["turn_id"]):02d}</span>'
            f'<span style="font-size:11px;color:#9BA7C9;font-family:ui-monospace,monospace;">{html.escape(str(turn.get("timestamp") or ""))}</span>'
            f'<div style="font-size:14.5px;font-weight:600;color:#F4F6FB;margin-top:6px;">{html.escape(str(turn["question"]))}</div>'
            f'</div>'
        )

        status = turn.get("status")
        if status == "out_of_scope":
            st.html(
                f'<div class="px-oos-card">'
                f'<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">'
                f'{_pixel_barrier_html()}'
                f'<span class="px-pill px-pill-warn">OUT OF BOUNDS</span>'
                f'<span class="px-pill px-pill-ok">CACHE PRESERVED · 0 DB · 0 LLM</span>'
                f'</div>'
                f'<div style="margin-top:8px;font-size:13.5px;color:#F4F6FB;">{html.escape(str(turn.get("message") or ""))}</div>'
                f'</div>'
            )
            st.html(render_pipeline_telemetry_strip_html(turn))
            continue

        if status in {"clarify_intent", "clarify_metric", "clarify_entities"}:
            st.html(
                f'<div class="px-clarify-card">'
                f'<div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">'
                f'{_pixel_yellow_flag_html()}'
                f'<span class="px-pill px-pill-warn">YELLOW FLAG · {html.escape(str(status).upper())}</span>'
                f'</div>'
                f'<div style="margin-top:8px;font-size:13.5px;color:#FFF3C4;">{html.escape(str(turn.get("message") or ""))}</div>'
                f'</div>'
            )
            if turn.get("resolved_label"):
                st.caption(f"Resolved via choice: **{turn['resolved_label']}**")
            elif is_latest and session.pending_clarification is not None:
                opts = list(turn.get("clarification_options") or ())
                if opts:
                    bcols = st.columns(min(4, max(1, len(opts))))
                    for o_idx, opt in enumerate(opts):
                        with bcols[o_idx % min(4, len(opts))]:
                            if st.button(
                                str(opt["label"]),
                                key=f"clarify_{turn['turn_id']}_{o_idx}",
                                width="stretch",
                            ):
                                _run_clarification_choice(
                                    session,
                                    opt,
                                    classifier_mode=classifier_mode,
                                    model_pair=model_pair,
                                    prompt_style=prompt_style,
                                    provider=provider,
                                )
                                st.rerun()
                if st.button("Cancel clarification", key=f"cancel_clarify_{turn['turn_id']}"):
                    session.clear_pending_clarification()
                    st.rerun()
            st.html(render_pipeline_telemetry_strip_html(turn))
            continue

        if status == "prediction_view":
            handoff = turn.get("prediction_handoff") or {}
            st.info(str(turn.get("message") or "Routed to Podium Prediction view."))
            if handoff:
                st.caption("Pre-resolved context: " + json.dumps(label_index.format_entities(handoff), ensure_ascii=False))
            if st.button("Open Podium Prediction View →", key=f"goto_pred_{turn['turn_id']}", type="primary"):
                st.session_state["pending_active_view"] = VIEW_PREDICTION
                st.session_state["pred_handoff"] = dict(handoff)
                st.rerun()
            st.html(render_pipeline_telemetry_strip_html(turn))
            continue

        if status == "empty_result":
            st.info(f"{turn.get('message')} (LLM bypassed · 0 API calls)")
            st.html(render_pipeline_telemetry_strip_html(turn))
            _render_retrieval_trace_drawer(turn)
            continue

        if status == "success":
            highlight_html = render_result_highlight_html(turn)
            if highlight_html:
                st.html(highlight_html)
            _render_model_comparison_cards(turn, highlight_facts=highlight_facts)
            sector_bar_html = render_sector_race_bar_html(
                turn.get("answers") or (),
                display_names=MODEL_DISPLAY_NAMES,
            )
            if sector_bar_html:
                st.html(sector_bar_html)
            if turn.get("scope"):
                st.caption(f"Data scope: {turn['scope']}")
            st.html(render_pipeline_telemetry_strip_html(turn))
            _render_retrieval_trace_drawer(turn)
            continue

        st.error(f"{turn.get('message') or 'Request failed.'} (code: {turn.get('error_code') or status})")
        st.html(render_pipeline_telemetry_strip_html(turn))

    _render_entity_cache_bar(session, label_index)
    if session.pending_clarification is None:
        next_laps = suggest_followup_prompts(session.cache, label_index=label_index)
        if next_laps:
            st.caption("NEXT LAP · 1-CLICK FOLLOW-UPS")
            f_cols = st.columns(len(next_laps))
            for f_idx, item in enumerate(next_laps):
                with f_cols[f_idx]:
                    if st.button(
                        f"{item['label']} · {item['prompt']}",
                        key=f"next_lap_{f_idx}",
                        width="stretch",
                    ):
                        _run_chat_question(
                            session,
                            item["prompt"],
                            classifier_mode=classifier_mode,
                            model_pair=model_pair,
                            prompt_style=prompt_style,
                            provider=provider,
                        )
                        st.rerun()

    prompt_text = st.chat_input(
        "Ask about F1 drivers, circuits, qualifying, pit stops, head-to-head duels, or follow up..."
    )
    if prompt_text:
        _run_chat_question(
            session,
            prompt_text,
            classifier_mode=classifier_mode,
            model_pair=model_pair,
            prompt_style=prompt_style,
            provider=provider,
        )
        st.rerun()


def _render_prediction_results(
    result: Mapping[str, Any],
    *,
    feature_labels: Mapping[str, str],
    model_pair: tuple[str, str],
    prompt_style: str,
    session: ConversationSession,
    logger: TurnLogger,
    provider: str = "openrouter",
) -> None:
    st.html(
        render_probability_gauge_html(
            float(result["probability"]),
            float(result["threshold"]),
            str(result["predicted_label"]),
            actual_outcome=result.get("actual_outcome"),
            model_name=str(result.get("model_name") or "LightGBM"),
        )
    )
    feature_values = result.get("feature_values") or {}
    if "grid" in feature_values:
        selection = result.get("selection") or {}
        driver_id = selection.get("driver_id")
        race_id = selection.get("race_id")
        driver_lbl = (
            _load_label_index().driver_name(int(driver_id))
            if driver_id is not None
            else "WHAT-IF DRIVER"
        )
        con_name: str | None = None
        if driver_id is not None and race_id is not None:
            for ent in _load_race_catalog().entries_for_race(int(race_id)):
                if int(ent["driver_id"]) == int(driver_id):
                    con_name = str(ent.get("constructor_name") or "") or None
                    break
        st.html(
            render_starting_grid_html(
                feature_values.get("grid"),
                qual_position=feature_values.get("qual_position_imputed"),
                grid_penalty=feature_values.get("grid_penalty"),
                driver_label=driver_lbl,
                constructor_name=con_name,
            )
        )

    ghost_baseline = st.session_state.get("whatif_ghost_baseline")
    if (
        (result.get("selection") or {}).get("mode") == "manual"
        and isinstance(ghost_baseline, Mapping)
    ):
        g_col1, g_col2 = st.columns([0.85, 0.15], vertical_alignment="center")
        with g_col1:
            st.html(
                render_ghost_delta_html(
                    ghost_baseline,
                    {
                        "probability": float(result["probability"]),
                        "predicted_label": str(result["predicted_label"]),
                        "grid": feature_values.get("grid"),
                    },
                )
            )
        with g_col2:
            if st.button("Clear Ghost", key="btn_clear_ghost", width="stretch"):
                st.session_state.pop("whatif_ghost_baseline", None)
                st.rerun()

    shap_block = result.get("shap") or {}
    col_chart, col_explain = st.columns([1.25, 1.0])
    with col_chart:
        fig = render_shap_chart_matplotlib(shap_block, feature_labels=feature_labels)
        png_bytes = figure_to_png_bytes(fig)
        st.image(
            png_bytes,
            width="stretch",
            alt="Local SHAP log-odds feature contributions for the pre-race podium prediction",
        )
        st.download_button(
            "Download SHAP Plot PNG",
            data=png_bytes,
            file_name="shap_local_explanation.png",
            mime="image/png",
            key="dl_shap_png",
        )
    with col_explain:
        st.markdown("#### Model Reliance Summary (Non-Causal)")
        st.markdown(format_non_causal_shap_summary(result, feature_labels=feature_labels))
        verified = bool(shap_block.get("additivity_verified"))
        st.html(
            f'<div style="background:#101322;border:2px solid #343D5E;border-radius:0px;box-shadow:3px 3px 0 #05060B;padding:10px 12px;margin-top:8px;font-family:ui-monospace,monospace;font-size:11.5px;">'
            f'<div>SHAP Additivity: <strong style="color:{"#22FF88" if verified else "#FF4D6D"};">{"VERIFIED ✓" if verified else "CHECK FAILED"}</strong></div>'
            f'<div>Base log-odds: {float(shap_block.get("base_value", 0.0)):+.4f}</div>'
            f'<div>Raw score sum: {float(shap_block.get("raw_score", 0.0)):+.4f}</div>'
            f'<div>Reconstructed P: {float(shap_block.get("reconstructed_probability", 0.0)) * 100:.2f}%</div>'
            f'</div>'
        )

    with st.expander("All 15 Pre-Race Features & SHAP Contributions", expanded=False):
        rows_tbl = []
        provenance = result.get("feature_provenance") or {}
        for item in shap_block.get("feature_contributions") or ():
            fname = str(item["feature"])
            raw_val = item["feature_value"]
            val_display = (
                round(float(raw_val), 2)
                if isinstance(raw_val, (int, float)) and not isinstance(raw_val, bool)
                else raw_val
            )
            rows_tbl.append(
                {
                    "feature": fname,
                    "label": feature_labels.get(fname, fname),
                    "value": val_display,
                    "shap_log_odds": round(float(item["shap_value"]), 5),
                    "global_mean_abs_shap": round(float(item["global_mean_abs_shap"]), 5),
                    "provenance": provenance.get(fname, ""),
                }
            )
        st.dataframe(
            rows_tbl,
            width="stretch",
            hide_index=True,
            column_config={"value": st.column_config.NumberColumn("value", format="%.2f")},
            alt="All 15 pre-race features with values, local SHAP log-odds contributions, global importance, and provenance",
        )

    st.divider()
    ex_col1, ex_col2 = st.columns([0.62, 0.38], vertical_alignment="center")
    with ex_col1:
        st.markdown("#### Side-by-Side Grounded Prediction Explanation")
        st.caption("Actual race finish is strictly excluded from the prompt passed to both models.")
    with ex_col2:
        run_cmp = st.button("Compare 2-Model Explanation", key="btn_pred_llm_cmp", width="stretch")

    if run_cmp:
        answer_client, _ = _get_answer_client(provider)
        turn_id = session.next_turn_id()
        with _pixel_loader(
            "TEAM RADIO · GENERATING 2-MODEL EXPLANATION",
            "Comparing grounded non-causal explanations (post-race outcome excluded)...",
        ):
            st.session_state["pred_llm_comparison"] = explain_prediction_with_models(
                result,
                model_pair=model_pair,
                prompt_style=prompt_style,
                answer_client=answer_client,
                label_index=_load_label_index(),
                logger=logger,
                session_id=session.session_id,
                turn_id=turn_id,
            )

    pred_cmp = st.session_state.get("pred_llm_comparison")
    if pred_cmp:
        _render_model_comparison_cards(
            {"answers": pred_cmp["answers"], "prompt_style": pred_cmp["prompt_style"]}
        )

    graph_ctx = result.get("graph_context")
    if isinstance(graph_ctx, Mapping) and graph_ctx.get("rows"):
        ctx_row = graph_ctx["rows"][0]
        cutoff = (graph_ctx.get("parameters") or {}).get("before_date")
        with st.expander(f"Pre-Race Graph Context (Strictly before {cutoff})", expanded=False):
            t_drv, t_con, t_cir, t_cyp = st.tabs(
                ["Driver Last 5", "Constructor Last 10", "Driver at Circuit", "Cypher & Params"]
            )
            with t_drv:
                st.dataframe(
                    ctx_row.get("driver_history") or [],
                    width="stretch",
                    hide_index=True,
                    alt="Driver last 5 pre-race Neo4j results prior to target race date",
                )
            with t_con:
                st.dataframe(
                    ctx_row.get("constructor_history") or [],
                    width="stretch",
                    hide_index=True,
                    alt="Constructor last 10 pre-race Neo4j results prior to target race date",
                )
            with t_cir:
                st.dataframe(
                    ctx_row.get("driver_circuit_history") or [],
                    width="stretch",
                    hide_index=True,
                    alt="Driver pre-race history at the target circuit prior to target race date",
                )
            with t_cyp:
                st.code(str((graph_ctx.get("trace") or {}).get("cypher") or "").strip(), language="cypher")
                st.json(graph_ctx.get("parameters") or {})


def _render_prediction_view(
    session: ConversationSession,
    logger: TurnLogger,
    model_pair: tuple[str, str],
    prompt_style: str,
    provider: str = "openrouter",
) -> str:
    try:
        service, explainer = _load_prediction_components()
        feature_specs = service.manual_feature_spec()
    except PredictionError as exc:
        st.error(f"Saved Milestone 1 artifacts failed to load: {exc}")
        return ""

    feature_labels = {spec["name"]: spec["label"] for spec in feature_specs}

    mode = st.radio(
        "Prediction Mode",
        options=["Historical Race Lookup", "Manual What-If Simulator"],
        horizontal=True,
        key="pred_mode",
    )

    if mode == "Historical Race Lookup":
        catalog = _load_race_catalog()
        seasons = catalog.seasons()
        handoff = st.session_state.pop("pred_handoff", None) or {}

        default_year = int(handoff["year"]) if handoff.get("year") in seasons else (2024 if 2024 in seasons else seasons[0])
        if handoff.get("year") in seasons:
            st.session_state["hist_year"] = int(handoff["year"])
        c_year, c_race, c_driver = st.columns([0.8, 1.4, 1.4])
        with c_year:
            selected_year = st.selectbox(
                "Season",
                options=seasons,
                index=seasons.index(default_year),
                key="hist_year",
            )
        races = catalog.races_for_season(int(selected_year))
        race_ids = [r["race_id"] for r in races]
        race_labels = {r["race_id"]: f"R{r['round']:02d} · {r['name']} ({r['date']})" for r in races}
        default_race_idx = race_ids.index(int(handoff["race_id"])) if handoff.get("race_id") in race_ids else 0
        if handoff.get("race_id") in race_ids:
            st.session_state["hist_race_id"] = int(handoff["race_id"])
        with c_race:
            selected_race_id = st.selectbox(
                "Grand Prix",
                options=race_ids,
                index=default_race_idx,
                format_func=lambda rid: race_labels.get(rid, str(rid)),
                key="hist_race_id",
            )
        entries = catalog.entries_for_race(int(selected_race_id))
        driver_ids = [e["driver_id"] for e in entries]
        driver_labels = {
            e["driver_id"]: f"G{e['grid']} · {e['driver_name']} ({e['constructor_name']})"
            for e in entries
        }
        default_drv_idx = driver_ids.index(int(handoff["driver_id"])) if handoff.get("driver_id") in driver_ids else 0
        if handoff.get("driver_id") in driver_ids:
            st.session_state["hist_driver_id"] = int(handoff["driver_id"])
        with c_driver:
            selected_driver_id = st.selectbox(
                "Driver Entry",
                options=driver_ids,
                index=default_drv_idx,
                format_func=lambda did: driver_labels.get(did, str(did)),
                key="hist_driver_id",
            )

        if handoff.get("auto_predict") and driver_ids:
            try:
                st.session_state["pred_llm_comparison"] = None
                st.session_state["pred_result"] = PredictionExperience(
                    service, explainer=explainer
                ).predict_historical(
                    driver_id=int(selected_driver_id),
                    race_id=int(selected_race_id),
                    include_graph_context=False,
                )
            except (PredictionInputError, PredictionError) as exc:
                st.session_state["pred_result"] = None
                st.error(str(exc))

        opt1, opt2 = st.columns(2)
        include_graph = opt1.checkbox("Include strictly pre-race Neo4j graph context", value=True, key="hist_inc_graph")
        auto_llm = opt2.checkbox("Generate 2-model LLM explanation automatically", value=False, key="hist_auto_llm")

        btn_run, btn_tower, btn_copy = st.columns([1.0, 1.0, 1.1])
        if btn_run.button("Run Prediction & SHAP", type="primary", width="stretch"):
            st.session_state["pred_llm_comparison"] = None
            with _pixel_loader(
                "PIT WALL · SCORING M1 LIGHTGBM & SHAP",
                "Computing leakage-safe pre-race features, probability, and TreeExplainer SHAP...",
            ):
                try:
                    if include_graph:
                        try:
                            with Neo4jReadOnlyClient() as graph:
                                exp = PredictionExperience(service, graph_client=graph, explainer=explainer)
                                res = exp.predict_historical(
                                    driver_id=int(selected_driver_id),
                                    race_id=int(selected_race_id),
                                    include_graph_context=True,
                                )
                        except Neo4jClientError as g_exc:
                            st.warning(f"Pre-race Neo4j context unavailable ({g_exc}); recovered local prediction & SHAP.")
                            res = PredictionExperience(service, explainer=explainer).predict_historical(
                                driver_id=int(selected_driver_id),
                                race_id=int(selected_race_id),
                                include_graph_context=False,
                            )
                    else:
                        res = PredictionExperience(service, explainer=explainer).predict_historical(
                            driver_id=int(selected_driver_id),
                            race_id=int(selected_race_id),
                            include_graph_context=False,
                        )
                    st.session_state["pred_result"] = res
                    turn_id = session.next_turn_id()
                    if auto_llm:
                        answer_client, _ = _get_answer_client(provider)
                        st.session_state["pred_llm_comparison"] = explain_prediction_with_models(
                            res,
                            model_pair=model_pair,
                            prompt_style=prompt_style,
                            answer_client=answer_client,
                            label_index=_load_label_index(),
                            logger=logger,
                            session_id=session.session_id,
                            turn_id=turn_id,
                        )
                    else:
                        logger.log_prediction_turn(
                            session_id=session.session_id,
                            turn_id=turn_id,
                            mode="historical",
                            user_message=f"Historical podium prediction: driver {selected_driver_id} at race {selected_race_id}",
                            prediction_result=res,
                        )
                except (PredictionInputError, PredictionError) as exc:
                    st.session_state["pred_result"] = None
                    st.error(str(exc))

        if btn_tower.button("Score Full Race Grid", key="btn_score_grid", width="stretch"):
            with _pixel_loader(
                "PIT WALL · SCORING FULL STARTING GRID",
                "Running saved Milestone 1 LightGBM across every driver entered in this Grand Prix...",
            ):
                st.session_state["pred_timing_tower"] = score_race_grid(
                    service, catalog, int(selected_race_id)
                )

        if btn_copy.button("Copy Pre-Race Features to What-If Form", width="stretch"):
            try:
                hist = service.feature_engineer.build_historical(
                    driver_id=int(selected_driver_id),
                    race_id=int(selected_race_id),
                )
                base_res = PredictionExperience(
                    service, explainer=explainer
                ).predict_historical(
                    driver_id=int(selected_driver_id),
                    race_id=int(selected_race_id),
                    include_graph_context=False,
                )
                sel_entry = next(
                    (e for e in entries if int(e["driver_id"]) == int(selected_driver_id)),
                    None,
                )
                sel_race = next(
                    (r for r in races if int(r["race_id"]) == int(selected_race_id)),
                    None,
                )
                drv_nm = (sel_entry or {}).get("driver_name") or f"Driver #{selected_driver_id}"
                race_nm = (sel_race or {}).get("name") or f"Race #{selected_race_id}"
                st.session_state["whatif_ghost_baseline"] = {
                    "probability": float(base_res["probability"]),
                    "predicted_label": str(base_res["predicted_label"]),
                    "grid": hist.features.get("grid"),
                    "label": f"{drv_nm} · {selected_year} {race_nm}",
                }
                for fname, val in hist.features.items():
                    fval = float(val)
                    st.session_state[f"manual_{fname}"] = str(int(fval)) if fval.is_integer() else f"{fval:.3f}".rstrip("0").rstrip(".")
                st.session_state["pred_result"] = None
                st.session_state["pred_llm_comparison"] = None
                st.session_state["pending_pred_mode"] = "Manual What-If Simulator"
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

        tower_data = st.session_state.get("pred_timing_tower")
        if isinstance(tower_data, Mapping) and int(tower_data.get("race_id") or 0) == int(selected_race_id):
            st.html(
                render_race_timing_tower_html(
                    tower_data,
                    selected_driver_id=int(selected_driver_id),
                )
            )
            top_entries = list(tower_data.get("entries") or ())[:5]
            if top_entries:
                t_cols = st.columns(len(top_entries))
                for t_idx, t_entry in enumerate(top_entries):
                    surname = str(t_entry.get("driver_name") or "").split()[-1][:10].upper()
                    with t_cols[t_idx]:
                        if st.button(
                            f"Inspect P{t_entry['rank']} {surname}",
                            key=f"tower_pick_{selected_race_id}_{t_entry['driver_id']}",
                            width="stretch",
                        ):
                            st.session_state["pred_handoff"] = {
                                "year": int(selected_year),
                                "race_id": int(selected_race_id),
                                "driver_id": int(t_entry["driver_id"]),
                                "auto_predict": True,
                            }
                            st.rerun()

        if st.session_state.get("pred_result"):
            _render_prediction_results(
                st.session_state["pred_result"],
                feature_labels=feature_labels,
                model_pair=model_pair,
                prompt_style=prompt_style,
                session=session,
                logger=logger,
                provider=provider,
            )
        return ""

    # Manual What-If Simulator
    for spec in feature_specs:
        key = f"manual_{spec['name']}"
        if key not in st.session_state:
            dval = float(spec["default"])
            st.session_state[key] = str(int(dval)) if spec["input_type"] == "integer" and dval.is_integer() else f"{dval:.4g}"

    p_cols = st.columns(5)
    for idx, (preset_name, preset_vals) in enumerate(MANUAL_PRESETS.items()):
        if p_cols[idx].button(preset_name, key=f"preset_{idx}", width="stretch"):
            for fname, val in preset_vals.items():
                st.session_state[f"manual_{fname}"] = str(val)
            st.rerun()
    if p_cols[3].button("Reset Defaults", key="btn_reset_defaults", width="stretch"):
        for spec in feature_specs:
            dval = float(spec["default"])
            st.session_state[f"manual_{spec['name']}"] = str(int(dval)) if spec["input_type"] == "integer" and dval.is_integer() else f"{dval:.4g}"
        st.rerun()
    if p_cols[4].button("Clear All", key="btn_clear_all", width="stretch"):
        for spec in feature_specs:
            st.session_state[f"manual_{spec['name']}"] = ""
        st.session_state["pred_result"] = None
        st.rerun()

    raw_inputs = {spec["name"]: st.session_state.get(f"manual_{spec['name']}", "") for spec in feature_specs}
    validated_values, field_errors, edited_flags = parse_and_validate_manual_inputs(raw_inputs, feature_specs)

    edited_count = sum(1 for v in edited_flags.values() if v)
    default_count = len(feature_specs) - edited_count
    st.caption(
        f"**Input Provenance:** `{edited_count} / {len(feature_specs)} Edited` · `{default_count} / {len(feature_specs)} Default` "
        f"(Defaults from saved M1 training medians appear muted gray; edited values highlight blue.)"
    )

    css_rules: list[str] = []
    for spec in feature_specs:
        fname = spec["name"]
        if fname in field_errors:
            css_rules.append(
                f'.st-key-manual_{fname} input {{ border: 1px solid #FB7185 !important; border-radius: 8px !important; background: rgba(251, 113, 133, 0.10) !important; color: #FECDD3 !important; }}'
            )
        elif edited_flags.get(fname):
            css_rules.append(
                f'.st-key-manual_{fname} input {{ border: 1px solid #38BDF8 !important; border-radius: 8px !important; background: rgba(56, 189, 248, 0.08) !important; color: #F5F6F8 !important; font-weight: 600 !important; }}'
            )
        else:
            css_rules.append(
                f'.st-key-manual_{fname} input {{ border: 1px dashed rgba(255, 255, 255, 0.14) !important; border-radius: 8px !important; background: rgba(255, 255, 255, 0.025) !important; color: #9CA3AF !important; }}'
            )

    f_cols = st.columns(3)
    for idx, spec in enumerate(feature_specs):
        fname = spec["name"]
        with f_cols[idx % 3]:
            if fname in field_errors:
                tag_html = '<span class="px-state-tag px-tag-invalid">INVALID</span>'
            elif edited_flags.get(fname):
                tag_html = '<span class="px-state-tag px-tag-edited">EDITED</span>'
            else:
                tag_html = '<span class="px-state-tag px-tag-default">DEFAULT</span>'
            st.html(
                f'<div class="px-field-head"><span><strong>#{idx + 1}</strong> {html.escape(spec["label"])}</span>{tag_html}</div>'
            )
            st.text_input(
                spec["label"],
                key=f"manual_{fname}",
                label_visibility="collapsed",
                help=f"Unit: {spec['unit']} | Range: {spec['minimum']} to {spec['maximum']} | Default: {spec['default']}",
            )
            st.caption(f"{spec['unit']} · range [{spec['minimum']:.3g}, {spec['maximum']:.3g}]")
            if fname in field_errors:
                st.error(field_errors[fname])

    raw_grid = str(raw_inputs.get("grid") or "").strip()
    if raw_grid:
        try:
            grid_preview = float(raw_grid)
        except ValueError:
            grid_preview = None
        if grid_preview is not None:
            try:
                qual_preview = float(str(raw_inputs.get("qual_position_imputed") or "").strip())
            except ValueError:
                qual_preview = None
            try:
                pen_preview = float(str(raw_inputs.get("grid_penalty") or "").strip())
            except ValueError:
                pen_preview = None
            st.html(
                render_starting_grid_html(
                    grid_preview,
                    qual_position=qual_preview,
                    grid_penalty=pen_preview,
                    driver_label="MANUAL SETUP",
                )
            )

    auto_manual_llm = st.checkbox(
        "Generate 2-model LLM explanation automatically",
        value=False,
        key="manual_auto_llm",
    )
    if st.button("Validate & Predict Podium", type="primary", width="stretch"):
        st.session_state["pred_llm_comparison"] = None
        if validated_values is None:
            st.session_state["pred_result"] = None
            st.error(
                f"Validation refused ({len(field_errors)} invalid or missing field{'s' if len(field_errors) != 1 else ''}). "
                "No prediction probability can be returned until all 15 inputs pass range and type checks."
            )
        else:
            with _pixel_loader(
                "PIT WALL · SCORING WHAT-IF SETUP",
                "Running saved Milestone 1 LightGBM inference and local SHAP...",
            ):
                try:
                    prev_res = st.session_state.get("pred_result")
                    if (
                        not st.session_state.get("whatif_ghost_baseline")
                        and isinstance(prev_res, Mapping)
                        and (prev_res.get("selection") or {}).get("mode") == "manual"
                    ):
                        st.session_state["whatif_ghost_baseline"] = {
                            "probability": float(prev_res["probability"]),
                            "predicted_label": str(prev_res["predicted_label"]),
                            "grid": (prev_res.get("feature_values") or {}).get("grid"),
                            "label": "Previous What-If Setup",
                        }
                    res = PredictionExperience(service, explainer=explainer).predict_manual(validated_values)
                    st.session_state["pred_result"] = res
                    turn_id = session.next_turn_id()
                    if auto_manual_llm:
                        answer_client, _ = _get_answer_client(provider)
                        st.session_state["pred_llm_comparison"] = explain_prediction_with_models(
                            res,
                            model_pair=model_pair,
                            prompt_style=prompt_style,
                            answer_client=answer_client,
                            label_index=_load_label_index(),
                            logger=logger,
                            session_id=session.session_id,
                            turn_id=turn_id,
                        )
                    else:
                        logger.log_prediction_turn(
                            session_id=session.session_id,
                            turn_id=turn_id,
                            mode="manual",
                            user_message="Manual pre-race what-if podium prediction",
                            prediction_result=res,
                        )
                except (PredictionInputError, PredictionError) as exc:
                    st.session_state["pred_result"] = None
                    st.error(str(exc))

    if validated_values is not None and st.session_state.get("pred_result"):
        _render_prediction_results(
            st.session_state["pred_result"],
            feature_labels=feature_labels,
            model_pair=model_pair,
            prompt_style=prompt_style,
            session=session,
            logger=logger,
            provider=provider,
        )
    elif validated_values is None and not field_errors:
        pass
    elif validated_values is None and st.session_state.get("pred_result"):
        # Never keep a stale probability displayed when inputs become invalid.
        st.session_state["pred_result"] = None

    return "\n".join(css_rules)


def main() -> None:
    """Render the Milestone 3 F1 Telemetry Spatial Swiss Graph-RAG application."""
    st.set_page_config(
        page_title="F1 Telemetry · Graph-RAG",
        page_icon=":material/sports_motorsports:",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    session = _init_session()
    logger = _get_logger(session)
    model_pair, prompt_style, classifier_mode, provider, highlight_facts = _render_sidebar(session, logger)

    _, llm_ready = _get_answer_client(provider)
    neo4j_ready = _is_neo4j_configured()
    provider_label = "GROQ" if provider == "groq" else "OPENROUTER"
    llm_pill = (
        f'<span class="px-pill px-pill-ok">{provider_label} API READY</span>'
        if llm_ready
        else f'<span class="px-pill px-pill-warn">NO {provider_label} KEY · FALLBACK MODE</span>'
    )
    neo4j_pill = (
        '<span class="px-pill px-pill-ok">NEO4J CONFIGURED</span>'
        if neo4j_ready
        else '<span class="px-pill px-pill-red">NEO4J UNCONFIGURED</span>'
    )
    log_pill = f'<span class="px-pill">TURN LOG: {logger.record_count()}</span>'

    st.html(
        f"""
<div class="px-banner">
  <div style="display:flex;align-items:center;gap:14px;">
    {_f1_logo_html()}
    <div>
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
        <span class="px-title">F1 TELEMETRY</span>
        <span class="px-pill px-pill-red">GRAPH-RAG</span>
        {_pixel_lights_html()}
      </div>
      <div class="px-sub">Neo4j Knowledge Graph · Deterministic Cypher Templates · M1 LightGBM Predictor (τ = 0.29)</div>
    </div>
  </div>
  <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
    {neo4j_pill}
    {llm_pill}
    {log_pill}
  </div>
</div>
"""
    )

    view = st.radio(
        "Workspace View",
        options=[VIEW_CHAT, VIEW_PREDICTION],
        horizontal=True,
        key="active_view",
        label_visibility="collapsed",
    )

    manual_css = ""
    if view == VIEW_CHAT:
        _render_chat_view(
            session,
            model_pair,
            prompt_style,
            classifier_mode,
            provider=provider,
            highlight_facts=highlight_facts,
        )
    else:
        manual_css = _render_prediction_view(session, logger, model_pair, prompt_style, provider=provider)

    _inject_pixel_css(manual_css)


if __name__ == "__main__":
    main()
