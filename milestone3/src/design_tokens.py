"""Reusable design tokens, frosted-glass CSS system, and original SVG/HTML telemetry helpers."""

from __future__ import annotations

import html
import re
from typing import Any, Mapping, Sequence

COLORS: dict[str, str] = {
    "obsidian": "#06080D",
    "obsidian_deep": "#04060A",
    "graphite": "#121620",
    "graphite_elevated": "#171C28",
    "racing_red": "#E10600",
    "racing_red_aa": "#CC0600",
    "racing_red_soft": "rgba(225, 6, 0, 0.14)",
    "racing_red_glow": "rgba(225, 6, 0, 0.28)",
    "silver": "#CBD5E1",
    "silver_muted": "#94A3B8",
    "crisp_white": "#F4F6FA",
    "border_subtle": "rgba(255, 255, 255, 0.125)",
    "border_hover": "rgba(255, 255, 255, 0.22)",
    "specular_top": "rgba(255, 255, 255, 0.26)",
    "emerald": "#10B981",
    "crimson": "#F43F5E",
    "amber": "#F59E0B",
    "telemetry_blue": "#38BDF8",
    "podium_gold": "#EAB308",
    "podium_silver": "#CBD5E1",
    "podium_bronze": "#D97706",
}

GLASS: dict[str, dict[str, str]] = {
    "chrome_heavy": {
        "bg": "rgba(8, 11, 18, 0.72)",
        "blur": "blur(30px) saturate(180%)",
        "border": "rgba(255, 255, 255, 0.11)",
        "specular": "rgba(255, 255, 255, 0.16)",
    },
    "panel_mid": {
        "bg": "linear-gradient(155deg, rgba(255, 255, 255, 0.068) 0%, rgba(255, 255, 255, 0.028) 100%)",
        "blur": "blur(26px) saturate(185%) brightness(1.05)",
        "border": "rgba(255, 255, 255, 0.13)",
        "specular": "rgba(255, 255, 255, 0.24)",
    },
    "chip_subtle": {
        "bg": "rgba(255, 255, 255, 0.048)",
        "blur": "blur(14px) saturate(150%)",
        "border": "rgba(255, 255, 255, 0.11)",
        "specular": "rgba(255, 255, 255, 0.14)",
    },
}

SHADOWS: dict[str, str] = {
    "sm": "0 4px 14px rgba(0, 0, 0, 0.28)",
    "md": "0 12px 32px rgba(0, 0, 0, 0.40)",
    "lg": "0 20px 52px rgba(0, 0, 0, 0.56)",
    "red_focus": "0 6px 20px rgba(225, 6, 0, 0.24)",
    "blue_edited": "0 4px 14px rgba(56, 189, 248, 0.18)",
}

RADII: dict[str, str] = {
    "xs": "6px",
    "sm": "8px",
    "md": "12px",
    "lg": "16px",
    "xl": "20px",
    "pill": "999px",
}

SPACING: dict[str, str] = {
    "xs": "4px",
    "sm": "8px",
    "md": "14px",
    "lg": "20px",
    "xl": "28px",
    "section": "36px",
}

TYPOGRAPHY: dict[str, str] = {
    "body": "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
    "display": "'Roboto Condensed', 'Inter', sans-serif",
    "mono": "'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace",
    "display_tracking": "-0.025em",
    "metric_tracking": "-0.02em",
    "label_tracking": "0.02em",
}

MOTION: dict[str, str] = {
    "fast": "140ms",
    "base": "190ms",
    "slow": "260ms",
    "ease_fluid": "cubic-bezier(0.22, 1, 0.36, 1)",
}

BREAKPOINTS: dict[str, str] = {
    "mobile": "480px",
    "tablet": "768px",
    "laptop": "1024px",
    "desktop": "1440px",
}

_FONT_IMPORT = (
    "@import url('https://fonts.googleapis.com/css2?"
    "family=Inter:wght@400;500;600;700&"
    "family=Roboto+Condensed:wght@600;700&"
    "family=JetBrains+Mono:wght@400;500;600&display=swap');"
)

_ID_KEY_SKIP = frozenset(
    {
        "driver_id",
        "race_id",
        "constructor_id",
        "circuit_id",
        "event_id",
        "status_id",
        "result_id",
        "qualifying_id",
    }
)

_TOWER_RACE_TEMPLATES = frozenset({"race_winner", "race_podium", "race_top_10", "race_classification"})
_TOWER_QUAL_TEMPLATES = frozenset({"qualifying_pole", "qualifying_positions", "qualifying_q_times"})
_TOWER_PIT_TEMPLATES = frozenset({"pit_fastest", "pit_driver_stops"})


def _esc(val: Any) -> str:
    return html.escape(str(val), quote=True)


def _clean_cell(val: Any) -> str:
    if val is None:
        return "—"
    txt = str(val).strip()
    if not txt or txt == "\\N":
        return "—"
    return txt


def build_manual_field_state_css(manual_field_states: Mapping[str, str] | None) -> str:
    """Emit targeted `.st-key-manual_<name>` rules for Default / Edited / Invalid styling."""
    if not manual_field_states:
        return ""
    rules: list[str] = []
    for fname, state in manual_field_states.items():
        safe_name = re.sub(r"[^a-zA-Z0-9_-]", "", str(fname))
        if not safe_name:
            continue
        if state == "invalid":
            rules.append(
                f".st-key-manual_{safe_name} input {{"
                " border: 1.5px solid #F43F5E !important;"
                " background: rgba(244, 63, 94, 0.10) !important;"
                " color: #F4F6FA !important;"
                " box-shadow: 0 4px 14px rgba(244, 63, 94, 0.18) !important;"
                " }"
            )
        elif state == "edited":
            rules.append(
                f".st-key-manual_{safe_name} input {{"
                " border: 1.5px solid #38BDF8 !important;"
                " background: rgba(56, 189, 248, 0.08) !important;"
                " color: #F4F6FA !important;"
                " font-weight: 600 !important;"
                " box-shadow: 0 4px 14px rgba(56, 189, 248, 0.14) !important;"
                " }"
            )
        else:
            rules.append(
                f".st-key-manual_{safe_name} input {{"
                " border: 1px dashed rgba(148, 163, 184, 0.36) !important;"
                " background: rgba(9, 12, 19, 0.58) !important;"
                " color: #94A3B8 !important;"
                " font-style: italic !important;"
                " }"
            )
    return "<style>\n" + "\n".join(rules) + "\n</style>" if rules else ""


def build_glassmorphism_css(manual_field_states: Mapping[str, str] | None = None) -> str:
    """Return the complete Pit-Wall Glassmorphism x Formula 1 CSS theme block."""
    manual_css = build_manual_field_state_css(manual_field_states)
    css = f"""<style>
{_FONT_IMPORT}

:root {{
  --pw-bg: {COLORS["obsidian"]};
  --pw-bg-deep: {COLORS["obsidian_deep"]};
  --pw-surface: {COLORS["graphite"]};
  --pw-surface-elevated: {COLORS["graphite_elevated"]};
  --pw-red: {COLORS["racing_red"]};
  --pw-red-aa: {COLORS["racing_red_aa"]};
  --pw-red-soft: {COLORS["racing_red_soft"]};
  --pw-red-glow: {COLORS["racing_red_glow"]};
  --pw-silver: {COLORS["silver"]};
  --pw-muted: {COLORS["silver_muted"]};
  --pw-text: {COLORS["crisp_white"]};
  --pw-border: {COLORS["border_subtle"]};
  --pw-border-hover: {COLORS["border_hover"]};
  --pw-specular: {COLORS["specular_top"]};
  --pw-emerald: {COLORS["emerald"]};
  --pw-crimson: {COLORS["crimson"]};
  --pw-amber: {COLORS["amber"]};
  --pw-blue: {COLORS["telemetry_blue"]};
  --pw-gold: {COLORS["podium_gold"]};
  --pw-radius-xs: {RADII["xs"]};
  --pw-radius-sm: {RADII["sm"]};
  --pw-radius-md: {RADII["md"]};
  --pw-radius-lg: {RADII["lg"]};
  --pw-radius-xl: {RADII["xl"]};
  --pw-radius-pill: {RADII["pill"]};
  --pw-shadow-sm: {SHADOWS["sm"]};
  --pw-shadow-md: {SHADOWS["md"]};
  --pw-shadow-lg: {SHADOWS["lg"]};
  --pw-font-body: {TYPOGRAPHY["body"]};
  --pw-font-display: {TYPOGRAPHY["display"]};
  --pw-font-mono: {TYPOGRAPHY["mono"]};
  --pw-ease: {MOTION["ease_fluid"]};
  --pw-dur-fast: {MOTION["fast"]};
  --pw-dur-base: {MOTION["base"]};
}}

/* Global typography, browser surfaces & selection */
html, body, [class*="css"] {{
  font-family: var(--pw-font-body);
  color: var(--pw-text);
  caret-color: var(--pw-red);
}}

::selection {{
  background: rgba(225, 6, 0, 0.34);
  color: #FFFFFF;
}}

::-webkit-scrollbar {{
  width: 7px;
  height: 7px;
}}
::-webkit-scrollbar-track {{
  background: rgba(8, 10, 15, 0.7);
}}
::-webkit-scrollbar-thumb {{
  background: rgba(148, 163, 184, 0.28);
  border-radius: 999px;
}}
::-webkit-scrollbar-thumb:hover {{
  background: rgba(203, 213, 225, 0.45);
}}

/* Quiet ambient obsidian canvas with crimson & silver depth pools */
[data-testid="stAppViewContainer"] {{
  background-color: var(--pw-bg);
  background-image:
    radial-gradient(58rem 32rem at 92% -4%, rgba(225, 6, 0, 0.18), transparent 60%),
    radial-gradient(40rem 24rem at 88% 98%, rgba(225, 6, 0, 0.10), transparent 62%),
    radial-gradient(48rem 28rem at 6% 96%, rgba(203, 213, 225, 0.075), transparent 58%);
}}

/* Floating liquid-glass header bar */
[data-testid="stHeader"] {{
  background: rgba(6, 8, 13, 0.62) !important;
  backdrop-filter: blur(22px) saturate(170%);
  -webkit-backdrop-filter: blur(22px) saturate(170%);
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
}}
[data-testid="stHeader"]::before {{
  content: "";
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 2px;
  background: linear-gradient(90deg, #E10600 0%, rgba(225, 6, 0, 0.45) 18%, rgba(203, 213, 225, 0.16) 52%, transparent 100%);
  pointer-events: none;
}}

/* Floating optical glass sidebar with restrained bottom crimson glow */
[data-testid="stSidebar"] > div:first-child {{
  background:
    radial-gradient(24rem 18rem at 12% 96%, rgba(225, 6, 0, 0.14), transparent 62%),
    {GLASS["chrome_heavy"]["bg"]} !important;
  backdrop-filter: {GLASS["chrome_heavy"]["blur"]};
  -webkit-backdrop-filter: {GLASS["chrome_heavy"]["blur"]};
  border-right: 1px solid {GLASS["chrome_heavy"]["border"]} !important;
  box-shadow: inset -1px 0 0 rgba(255, 255, 255, 0.06), 12px 0 38px rgba(0, 0, 0, 0.48);
}}

[data-testid="stSidebar"] button[kind="tertiary"] {{
  border-radius: var(--pw-radius-sm) !important;
  border: 1px solid transparent !important;
  transition: background var(--pw-dur-fast) var(--pw-ease), border-color var(--pw-dur-fast) var(--pw-ease), transform var(--pw-dur-fast) var(--pw-ease) !important;
}}
[data-testid="stSidebar"] button[kind="tertiary"]:hover {{
  background: rgba(255, 255, 255, 0.065) !important;
  border-color: rgba(255, 255, 255, 0.12) !important;
  transform: translateX(2px);
}}

/* Condensed optical display headings */
h1, h2, h3 {{
  font-family: var(--pw-font-display) !important;
  letter-spacing: {TYPOGRAPHY["display_tracking"]};
}}

/* Optical liquid glass container surface (nested wrappers flattened to avoid double blur) */
[data-testid="stVerticalBlockBorderWrapper"] {{
  background: {GLASS["panel_mid"]["bg"]} !important;
  backdrop-filter: {GLASS["panel_mid"]["blur"]};
  -webkit-backdrop-filter: {GLASS["panel_mid"]["blur"]};
  border: 1px solid var(--pw-border) !important;
  border-radius: var(--pw-radius-lg) !important;
  box-shadow: inset 0 1px 1px var(--pw-specular), inset 0 -1px 0 rgba(255, 255, 255, 0.05), var(--pw-shadow-md);
  transition: border-color var(--pw-dur-base) var(--pw-ease);
}}
[data-testid="stVerticalBlockBorderWrapper"]:hover {{
  border-color: rgba(255, 255, 255, 0.19) !important;
}}
[data-testid="stVerticalBlockBorderWrapper"] [data-testid="stVerticalBlockBorderWrapper"] {{
  background: rgba(6, 8, 13, 0.45) !important;
  backdrop-filter: none !important;
  -webkit-backdrop-filter: none !important;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.07) !important;
}}

/* Liquid glass KPI metrics */
[data-testid="stMetric"] {{
  background: linear-gradient(155deg, rgba(255, 255, 255, 0.064) 0%, rgba(255, 255, 255, 0.025) 100%) !important;
  backdrop-filter: blur(22px) saturate(175%);
  -webkit-backdrop-filter: blur(22px) saturate(175%);
  border: 1px solid var(--pw-border) !important;
  border-radius: var(--pw-radius-md) !important;
  padding: 0.78rem 0.92rem !important;
  box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.20), var(--pw-shadow-sm);
}}
[data-testid="stMetricValue"] {{
  font-family: var(--pw-font-display) !important;
  font-variant-numeric: tabular-nums !important;
  letter-spacing: {TYPOGRAPHY["metric_tracking"]} !important;
  color: var(--pw-text) !important;
}}
[data-testid="stMetricLabel"] {{
  font-family: var(--pw-font-body) !important;
  color: var(--pw-muted) !important;
  font-weight: 500 !important;
}}

/* Buttons, pills, segmented controls & accessible focus rings */
button {{
  transition: transform var(--pw-dur-fast) var(--pw-ease), box-shadow var(--pw-dur-fast) var(--pw-ease), border-color var(--pw-dur-fast) var(--pw-ease), background var(--pw-dur-fast) var(--pw-ease) !important;
}}
button:focus-visible,
input:focus-visible,
textarea:focus-visible,
[role="tab"]:focus-visible,
[role="combobox"]:focus-visible {{
  outline: 2px solid var(--pw-red) !important;
  outline-offset: 2px !important;
}}

button[kind="primary"] {{
  background: linear-gradient(125deg, #D90700 0%, #B40500 50%, #DF261D 100%) !important;
  background-size: 200% 100% !important;
  background-position: 0% 50% !important;
  border: 1px solid rgba(255, 130, 125, 0.42) !important;
  color: #FFFFFF !important;
  font-weight: 600 !important;
  box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.28), 0 8px 22px rgba(204, 6, 0, 0.28) !important;
}}
button[kind="primary"]:hover:not(:disabled) {{
  background-position: 100% 50% !important;
  transform: translateY(-1px);
  box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.34), 0 12px 26px rgba(225, 6, 0, 0.38) !important;
}}
button[kind="primary"]:active:not(:disabled) {{
  transform: scale(0.98);
}}
button:disabled {{
  opacity: 0.45 !important;
  cursor: not-allowed !important;
  transform: none !important;
}}

button[kind="secondary"] {{
  background: rgba(255, 255, 255, 0.055) !important;
  backdrop-filter: blur(14px) saturate(150%);
  border: 1px solid var(--pw-border) !important;
  color: var(--pw-text) !important;
  box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.14);
}}
button[kind="secondary"]:hover:not(:disabled) {{
  background: rgba(255, 255, 255, 0.105) !important;
  border-color: var(--pw-border-hover) !important;
  transform: translateY(-1px);
}}
button[kind="secondary"]:active:not(:disabled) {{
  transform: scale(0.98);
}}

[data-testid="stButtonGroup"][data-is-pills="true"],
[class*="st-key-starters_"] [data-testid="stButtonGroup"] > div {{
  flex-wrap: wrap !important;
  justify-content: center !important;
}}
[data-testid="stButtonGroup"] button[data-variant="pills"] {{
  border-radius: var(--pw-radius-pill) !important;
}}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"],
[data-testid="stButtonGroup"][data-is-pills="true"],
[class*="st-key-starters_"] [data-testid="stButtonGroup"] > div {{
  flex-wrap: wrap !important;
  justify-content: center !important;
}}
[data-testid="stButtonGroup"] button[data-variant="pills"] {{
  background: rgba(255, 255, 255, 0.045) !important;
  border-color: rgba(255, 255, 255, 0.11) !important;
  color: #CBD5E1 !important;
}}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"] *,
[data-testid="stButtonGroup"] button[data-variant="pills"] * {{
  color: inherit !important;
}}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"]:hover:not([data-disabled]),
[data-testid="stButtonGroup"] button[data-variant="segmented_control"][data-hovered]:not([data-disabled]),
[data-testid="stButtonGroup"] button[data-variant="pills"]:hover:not([data-disabled]),
[data-testid="stButtonGroup"] button[data-variant="pills"][data-hovered]:not([data-disabled]) {{
  background: rgba(255, 255, 255, 0.10) !important;
  border-color: rgba(255, 255, 255, 0.24) !important;
  color: #FFFFFF !important;
}}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"][data-selected]:not([data-disabled]),
[data-testid="stButtonGroup"] button[data-variant="pills"][data-selected]:not([data-disabled]) {{
  background: linear-gradient(180deg, rgba(225, 6, 0, 0.48) 0%, rgba(168, 5, 0, 0.36) 100%) !important;
  border-color: rgba(255, 92, 86, 0.88) !important;
  color: #FFFFFF !important;
  font-weight: 600 !important;
  box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.26), 0 6px 20px rgba(225, 6, 0, 0.34) !important;
}}
[data-testid="stButtonGroup"] button[data-variant="segmented_control"][data-selected]:not([data-disabled]) *,
[data-testid="stButtonGroup"] button[data-variant="pills"][data-selected]:not([data-disabled]) * {{
  color: #FFFFFF !important;
}}

/* Form inputs, selectboxes & Liquid Glass opened dropdown menus */
[data-baseweb="input"] > div,
[data-baseweb="select"] > div {{
  background: rgba(9, 12, 19, 0.80) !important;
  border-color: rgba(255, 255, 255, 0.11) !important;
  border-radius: var(--pw-radius-sm) !important;
}}
[data-baseweb="input"] > div:focus-within,
[data-baseweb="select"] > div:focus-within {{
  border-color: rgba(225, 6, 0, 0.72) !important;
  box-shadow: 0 4px 16px rgba(225, 6, 0, 0.16) !important;
}}
[data-baseweb="popover"] > div,
[data-baseweb="menu"],
ul[role="listbox"] {{
  background: rgba(11, 15, 24, 0.84) !important;
  backdrop-filter: blur(28px) saturate(190%);
  -webkit-backdrop-filter: blur(28px) saturate(190%);
  border: 1px solid rgba(255, 255, 255, 0.16) !important;
  border-radius: 14px !important;
  box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.22), 0 18px 46px rgba(0, 0, 0, 0.58) !important;
}}
li[role="option"] {{
  border-radius: 8px !important;
  margin: 2px 6px !important;
}}
li[role="option"]:hover {{
  background: rgba(255, 255, 255, 0.08) !important;
}}
li[role="option"][aria-selected="true"] {{
  background: rgba(225, 6, 0, 0.24) !important;
  color: #FFFFFF !important;
}}

/* Floating liquid-glass bottom dock & chat capsule */
[data-testid="stBottomBlockContainer"] {{
  background: linear-gradient(180deg, rgba(6, 8, 13, 0.0) 0%, rgba(6, 8, 13, 0.72) 34%, rgba(6, 8, 13, 0.88) 100%) !important;
  backdrop-filter: blur(24px) saturate(165%);
  -webkit-backdrop-filter: blur(24px) saturate(165%);
  border-top: 1px solid rgba(255, 255, 255, 0.08);
  padding-top: 0.6rem !important;
}}
[data-testid="stChatInput"] > div {{
  background: rgba(255, 255, 255, 0.062) !important;
  backdrop-filter: blur(26px) saturate(185%) brightness(1.05);
  -webkit-backdrop-filter: blur(26px) saturate(185%) brightness(1.05);
  border: 1px solid rgba(255, 255, 255, 0.16) !important;
  border-radius: 22px !important;
  box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.26), inset 0 -1px 0 rgba(255, 255, 255, 0.05), 0 12px 34px rgba(0, 0, 0, 0.44);
  transition: border-color var(--pw-dur-fast) var(--pw-ease), box-shadow var(--pw-dur-fast) var(--pw-ease), transform var(--pw-dur-fast) var(--pw-ease);
}}
[data-testid="stChatInput"] > div:focus-within {{
  border-color: rgba(225, 6, 0, 0.76) !important;
  box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.28), 0 10px 30px rgba(225, 6, 0, 0.22);
}}
[data-testid="stChatMessage"] {{
  background: rgba(255, 255, 255, 0.036);
  backdrop-filter: blur(18px) saturate(155%);
  -webkit-backdrop-filter: blur(18px) saturate(155%);
  border: 1px solid rgba(255, 255, 255, 0.09);
  border-radius: var(--pw-radius-lg);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.12);
  padding: 0.9rem 1.05rem;
}}

/* Quiet frameless empty-chat greeting */
.pw-open-hero {{
  text-align: center;
  max-width: 660px;
  margin: 2.2rem auto 1.25rem auto;
  padding: 0 12px;
}}
.pw-open-title {{
  font-family: var(--pw-font-display);
  font-size: 2.45rem;
  font-weight: 700;
  line-height: 1.08;
  letter-spacing: -0.025em;
  color: #FFFFFF;
  margin: 0 0 10px 0;
}}
.pw-open-sub {{
  font-size: 0.95rem;
  line-height: 1.55;
  color: var(--pw-silver);
  margin: 0 auto;
}}

/* Right-side trace dialog frosted chrome */
[data-testid="stDialog"] [role="dialog"] {{
  background: rgba(8, 11, 17, 0.93) !important;
  backdrop-filter: blur(24px) saturate(145%);
  -webkit-backdrop-filter: blur(24px) saturate(145%);
  border-left: 1px solid rgba(255, 255, 255, 0.11) !important;
  box-shadow: -16px 0 48px rgba(0, 0, 0, 0.62) !important;
}}

/* Tabs & Expanders */
[data-baseweb="tab-highlight"] {{
  background-color: var(--pw-red) !important;
  height: 2px !important;
}}
[data-testid="stExpander"] details {{
  background: rgba(15, 19, 29, 0.58) !important;
  border: 1px solid var(--pw-border) !important;
  border-radius: var(--pw-radius-md) !important;
}}

/* Code blocks & numeric tables */
pre, code {{
  font-family: var(--pw-font-mono) !important;
}}
[data-testid="stDataFrame"] {{
  font-variant-numeric: tabular-nums;
}}

/* Custom Brand Header */
.pw-brand {{
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 6px 4px 12px 4px;
  margin-bottom: 10px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}}
.pw-brand-emblem {{
  position: relative;
  width: 34px;
  height: 34px;
  border-radius: 9px;
  background: linear-gradient(155deg, #1A2130 0%, #0C1018 100%);
  border: 1px solid rgba(255, 255, 255, 0.15);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.14);
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 3px;
  flex-shrink: 0;
}}
.pw-emblem-bar {{
  display: block;
  width: 5px;
  height: 15px;
  border-radius: 1.5px;
  transform: skewX(-20deg);
}}
.pw-emblem-bar.silver {{
  background: #E2E8F0;
}}
.pw-emblem-bar.red {{
  background: #E10600;
  height: 18px;
}}
.pw-brand-title {{
  font-family: var(--pw-font-display);
  font-size: 1.25rem;
  font-weight: 700;
  letter-spacing: -0.01em;
  line-height: 1.05;
  color: var(--pw-text);
}}
.pw-brand-sub {{
  font-size: 0.74rem;
  color: var(--pw-muted);
  margin-top: 2px;
  letter-spacing: 0.01em;
}}

/* Custom Hero Glass Stage */
.pw-hero {{
  position: relative;
  overflow: hidden;
  border-radius: var(--pw-radius-xl);
  padding: 28px 30px 24px 30px;
  margin: 6px 0 14px 0;
  background:
    radial-gradient(38rem 20rem at 92% 12%, rgba(225, 6, 0, 0.16), transparent 64%),
    linear-gradient(155deg, rgba(25, 31, 46, 0.78) 0%, rgba(12, 16, 25, 0.74) 100%);
  backdrop-filter: blur(18px) saturate(145%);
  -webkit-backdrop-filter: blur(18px) saturate(145%);
  border: 1px solid rgba(255, 255, 255, 0.105);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.16), var(--pw-shadow-lg);
}}
.pw-hero-track {{
  position: absolute;
  right: 26px;
  top: 24px;
  width: 240px;
  height: 150px;
  border-radius: 999px;
  border: 2px solid rgba(203, 213, 225, 0.10);
  border-top-color: rgba(225, 6, 0, 0.72);
  border-right-color: rgba(225, 6, 0, 0.36);
  transform: rotate(-14deg);
  pointer-events: none;
}}
.pw-hero-track::before {{
  content: "";
  position: absolute;
  inset: 16px;
  border-radius: 999px;
  border: 1.5px dashed rgba(203, 213, 225, 0.12);
}}
.pw-hero-track::after {{
  content: "";
  position: absolute;
  top: 10px;
  right: 34px;
  width: 8px;
  height: 8px;
  border-radius: 999px;
  background: #E10600;
  border: 2px solid #080A0F;
}}
.pw-hero-content {{
  position: relative;
  z-index: 2;
  max-width: 720px;
}}
.pw-hero-status {{
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 4px 10px;
  border-radius: var(--pw-radius-pill);
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.10);
  font-size: 0.76rem;
  font-weight: 500;
  color: var(--pw-silver);
  margin-bottom: 14px;
}}
.pw-live-dot {{
  width: 7px;
  height: 7px;
  border-radius: 999px;
  background: var(--pw-red);
  box-shadow: 0 0 8px rgba(225, 6, 0, 0.65);
  animation: pwPulse 2.4s ease-in-out infinite;
}}
@keyframes pwPulse {{
  0%, 100% {{ opacity: 1; }}
  50% {{ opacity: 0.45; }}
}}
.pw-hero-title {{
  font-family: var(--pw-font-display);
  font-size: 2.35rem;
  font-weight: 700;
  line-height: 1.08;
  letter-spacing: -0.025em;
  color: #FFFFFF;
  margin: 0 0 10px 0;
}}
.pw-hero-desc {{
  font-size: 0.96rem;
  line-height: 1.55;
  color: var(--pw-silver);
  max-width: 62ch;
  margin: 0 0 20px 0;
}}
.pw-cap-rail {{
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  max-width: 620px;
}}
.pw-cap-item {{
  background: rgba(8, 10, 15, 0.58);
  border: 1px solid rgba(255, 255, 255, 0.085);
  border-radius: var(--pw-radius-md);
  padding: 10px 14px;
}}
.pw-cap-val {{
  font-family: var(--pw-font-display);
  font-size: 1.45rem;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  line-height: 1.1;
  color: #FFFFFF;
}}
.pw-cap-val.pw-accent {{
  color: #FF4D47;
}}
.pw-cap-lbl {{
  font-size: 0.76rem;
  color: var(--pw-muted);
  margin-top: 3px;
}}

/* Section headers */
.pw-section-head {{
  display: flex;
  align-items: center;
  gap: 12px;
  margin: 4px 0 10px 0;
}}
.pw-section-mark {{
  display: flex;
  align-items: center;
  gap: 3px;
  flex-shrink: 0;
}}
.pw-slash {{
  display: block;
  width: 5px;
  height: 22px;
  border-radius: 1.5px;
  transform: skewX(-20deg);
}}
.pw-slash.red {{ background: #E10600; }}
.pw-slash.silver {{ background: rgba(203, 213, 225, 0.78); height: 16px; }}
.pw-section-title {{
  font-family: var(--pw-font-display);
  font-size: 1.5rem;
  font-weight: 700;
  line-height: 1.12;
  letter-spacing: -0.02em;
  color: #FFFFFF;
  margin: 0;
}}
.pw-section-sub {{
  font-size: 0.86rem;
  color: var(--pw-muted);
  margin: 2px 0 0 0;
}}

/* Broadcast Telemetry Timing Tower */
.pw-tower {{
  background: linear-gradient(165deg, rgba(20, 25, 37, 0.80) 0%, rgba(10, 13, 21, 0.78) 100%);
  border: 1px solid rgba(255, 255, 255, 0.095);
  border-radius: var(--pw-radius-lg);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.11), var(--pw-shadow-md);
  overflow: hidden;
  margin: 10px 0 6px 0;
}}
.pw-tower-head {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 14px;
  background: rgba(255, 255, 255, 0.03);
  border-bottom: 1px solid rgba(255, 255, 255, 0.075);
}}
.pw-tower-title {{
  font-family: var(--pw-font-display);
  font-size: 1rem;
  font-weight: 700;
  letter-spacing: -0.01em;
  color: var(--pw-text);
}}
.pw-tower-meta {{
  font-family: var(--pw-font-mono);
  font-size: 0.74rem;
  color: var(--pw-muted);
}}
.pw-tower-scroll {{
  max-height: 360px;
  overflow-y: auto;
  overflow-x: auto;
}}
.pw-tower-table {{
  width: 100%;
  border-collapse: collapse;
  font-variant-numeric: tabular-nums;
}}
.pw-tower-table th {{
  text-align: left;
  font-size: 0.72rem;
  font-weight: 600;
  color: var(--pw-muted);
  padding: 7px 12px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.07);
  background: rgba(8, 10, 15, 0.45);
}}
.pw-tower-table td {{
  padding: 8px 12px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.045);
  font-size: 0.85rem;
  color: var(--pw-text);
  vertical-align: middle;
}}
.pw-tower-table tr:last-child td {{
  border-bottom: none;
}}
.pw-tower-table tr:hover td {{
  background: rgba(255, 255, 255, 0.03);
}}
.pw-pos-chip {{
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 34px;
  padding: 2px 7px;
  border-radius: 6px;
  font-family: var(--pw-font-display);
  font-size: 0.85rem;
  font-weight: 700;
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.10);
  color: var(--pw-silver);
}}
.pw-pos-p1 {{
  background: rgba(225, 6, 0, 0.22);
  border-color: rgba(225, 6, 0, 0.65);
  color: #FFFFFF;
}}
.pw-pos-p2 {{
  background: rgba(203, 213, 225, 0.16);
  border-color: rgba(203, 213, 225, 0.42);
  color: #F8FAFC;
}}
.pw-pos-p3 {{
  background: rgba(217, 119, 6, 0.18);
  border-color: rgba(217, 119, 6, 0.48);
  color: #FDE68A;
}}
.pw-mono {{
  font-family: var(--pw-font-mono);
  font-size: 0.80rem;
}}
.pw-delta-up {{ color: #34D399; }}
.pw-delta-down {{ color: #FB7185; }}
.pw-delta-flat {{ color: #94A3B8; }}
.pw-tower-foot {{
  padding: 6px 14px;
  font-size: 0.75rem;
  color: var(--pw-muted);
  border-top: 1px solid rgba(255, 255, 255, 0.06);
  background: rgba(8, 10, 15, 0.4);
}}

/* Head-to-head telemetry duel card */
.pw-duel {{
  background: linear-gradient(165deg, rgba(20, 25, 37, 0.80) 0%, rgba(10, 13, 21, 0.78) 100%);
  border: 1px solid rgba(255, 255, 255, 0.095);
  border-radius: var(--pw-radius-lg);
  padding: 14px 16px;
  margin: 10px 0 6px 0;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.11), var(--pw-shadow-md);
}}
.pw-duel-top {{
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}}
.pw-duel-side {{
  display: flex;
  flex-direction: column;
  gap: 2px;
}}
.pw-duel-side.right {{
  text-align: right;
}}
.pw-duel-name {{
  font-weight: 600;
  font-size: 0.92rem;
  color: var(--pw-text);
}}
.pw-duel-score {{
  font-family: var(--pw-font-display);
  font-size: 1.85rem;
  font-weight: 700;
  line-height: 1;
  font-variant-numeric: tabular-nums;
}}
.pw-duel-score.a {{ color: #FF4D47; }}
.pw-duel-score.b {{ color: #E2E8F0; }}
.pw-duel-mid {{
  text-align: center;
  font-family: var(--pw-font-mono);
  font-size: 0.74rem;
  color: var(--pw-muted);
}}
.pw-duel-bar {{
  display: flex;
  height: 10px;
  width: 100%;
  border-radius: 999px;
  overflow: hidden;
  background: rgba(255, 255, 255, 0.07);
  border: 1px solid rgba(255, 255, 255, 0.08);
}}
.pw-duel-seg-a {{ background: linear-gradient(90deg, #CC0600, #E10600); }}
.pw-duel-seg-tie {{ background: #64748B; }}
.pw-duel-seg-b {{ background: linear-gradient(90deg, #94A3B8, #E2E8F0); }}

/* Racing status telemetry pill & 3-sector loader & open-canvas chart header */
.pw-status-pill {{
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 5px 11px;
  border-radius: var(--pw-radius-pill);
  background: rgba(255, 255, 255, 0.05);
  backdrop-filter: blur(18px) saturate(165%);
  -webkit-backdrop-filter: blur(18px) saturate(165%);
  border: 1px solid rgba(255, 255, 255, 0.13);
  box-shadow: inset 0 1px 1px rgba(255, 255, 255, 0.18);
  font-size: 0.74rem;
  font-weight: 600;
  color: #F4F6FA;
  white-space: nowrap;
}}
.pw-led {{
  width: 7px;
  height: 7px;
  border-radius: 999px;
  flex-shrink: 0;
}}
.pw-led.ok {{
  background: #10B981;
  box-shadow: 0 0 8px rgba(16, 185, 129, 0.72);
  animation: pwPulse 2.2s ease-in-out infinite;
}}
.pw-led.warn {{
  background: #F59E0B;
  box-shadow: 0 0 8px rgba(245, 158, 11, 0.70);
}}
.pw-led.err {{
  background: #E10600;
  box-shadow: 0 0 8px rgba(225, 6, 0, 0.75);
}}
.pw-status-sep {{
  color: rgba(255, 255, 255, 0.24);
}}
.pw-status-meta {{
  font-family: var(--pw-font-mono);
  font-size: 0.70rem;
  font-weight: 500;
  color: var(--pw-silver);
}}

.pw-sector-loader {{
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding: 8px 10px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.04);
  border: 1px solid rgba(255, 255, 255, 0.10);
}}
.pw-sector-lbl {{
  font-size: 0.78rem;
  font-weight: 500;
  color: var(--pw-silver);
}}
.pw-sector-bars {{
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 6px;
}}
.pw-sector-track {{
  position: relative;
  height: 5px;
  border-radius: 999px;
  overflow: hidden;
  background: rgba(255, 255, 255, 0.08);
}}
.pw-sector-fill {{
  position: absolute;
  inset: 0;
  width: 55%;
  border-radius: 999px;
  animation: pwSectorSweep 1.35s ease-in-out infinite;
}}
.pw-sector-fill.s1 {{ background: linear-gradient(90deg, transparent, #E10600, transparent); animation-delay: 0ms; }}
.pw-sector-fill.s2 {{ background: linear-gradient(90deg, transparent, #E2E8F0, transparent); animation-delay: 180ms; }}
.pw-sector-fill.s3 {{ background: linear-gradient(90deg, transparent, #10B981, transparent); animation-delay: 360ms; }}
@keyframes pwSectorSweep {{
  0% {{ transform: translateX(-110%); }}
  100% {{ transform: translateX(210%); }}
}}

.pw-chart-head {{
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  padding: 2px 0 8px 0;
  margin: 4px 0 8px 0;
  border-bottom: 1px solid rgba(255, 255, 255, 0.09);
}}
.pw-chart-title {{
  font-family: var(--pw-font-display);
  font-size: 1.05rem;
  font-weight: 700;
  color: #FFFFFF;
  letter-spacing: -0.01em;
}}
.pw-chart-sub {{
  font-family: var(--pw-font-mono);
  font-size: 0.74rem;
  color: var(--pw-muted);
}}

/* Compact sidebar models summary pill */
.pw-sidebar-models-pill {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 11px;
  margin-bottom: 8px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.045);
  border: 1px solid rgba(255, 255, 255, 0.11);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.14);
  font-size: 0.78rem;
  color: #F4F6FA;
}}
.pw-sidebar-models-names {{
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 500;
}}
.pw-sidebar-models-state {{
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 0.72rem;
  color: #CBD5E1;
  flex-shrink: 0;
}}

/* Responsive breakpoints: 1024px / 768px / 480px */
@media (max-width: 1024px) {{
  .pw-hero {{ padding: 22px 22px 20px 22px; }}
  .pw-hero-title {{ font-size: 2.0rem; }}
  .pw-hero-track {{ width: 260px; opacity: 0.55; }}
  [data-testid="stMetricValue"] {{ font-size: 1.55rem !important; }}
}}
@media (max-width: 768px) {{
  .pw-hero {{ padding: 18px 16px; border-radius: 14px; }}
  .pw-hero-title {{ font-size: 1.72rem; }}
  .pw-open-hero {{ margin: 1.2rem auto 0.9rem auto; }}
  .pw-open-title {{ font-size: 1.85rem; }}
  .pw-hero-track {{ display: none; }}
  .pw-cap-rail {{ grid-template-columns: 1fr; gap: 8px; }}
  [data-testid="stChatMessage"] {{ padding: 0.7rem 0.75rem; }}
  .pw-tower-table th, .pw-tower-table td {{ padding: 7px 8px; font-size: 0.80rem; }}
}}
@media (max-width: 480px) {{
  .pw-hero-title {{ font-size: 1.48rem; }}
  .pw-open-title {{ font-size: 1.56rem; }}
  .pw-tower-col-sec {{ display: none; }}
  .pw-duel-score {{ font-size: 1.45rem; }}
}}

/* Accessibility preferences */
@media (prefers-reduced-motion: reduce) {{
  *, *::before, *::after {{
    animation: none !important;
    transition: none !important;
  }}
  button:hover:not(:disabled) {{
    transform: none !important;
  }}
}}
@media (prefers-reduced-transparency: reduce) {{
  [data-testid="stHeader"],
  [data-testid="stSidebar"] > div:first-child,
  [data-testid="stVerticalBlockBorderWrapper"],
  [data-testid="stMetric"],
  [data-testid="stBottomBlockContainer"],
  [data-testid="stDialog"] [role="dialog"],
  [data-baseweb="popover"] > div,
  [data-baseweb="menu"],
  ul[role="listbox"],
  .pw-status-pill,
  .pw-hero,
  .pw-tower,
  .pw-duel {{
    backdrop-filter: none !important;
    -webkit-backdrop-filter: none !important;
  }}
  [data-testid="stSidebar"] > div:first-child {{ background: #06080D !important; }}
  [data-baseweb="popover"] > div,
  [data-baseweb="menu"],
  ul[role="listbox"] {{ background: #10141E !important; }}
  [data-testid="stVerticalBlockBorderWrapper"],
  [data-testid="stMetric"],
  .pw-status-pill,
  .pw-sidebar-models-pill,
  .pw-hero,
  .pw-tower,
  .pw-duel {{ background: #121620 !important; }}
  [data-testid="stBottomBlockContainer"] {{ background: #080A0F !important; }}
}}
@media (prefers-contrast: more) {{
  :root {{
    --pw-border: rgba(255, 255, 255, 0.34);
    --pw-muted: #CBD5E1;
  }}
  [data-testid="stVerticalBlockBorderWrapper"],
  [data-testid="stMetric"],
  .pw-hero,
  .pw-tower,
  .pw-duel {{
    border-color: rgba(255, 255, 255, 0.36) !important;
  }}
}}
</style>
{manual_css}"""
    return css


def render_brand_header_html() -> str:
    """Return an original copyright-free geometric motorsport monogram + brand lockup."""
    return (
        "<div class='pw-brand'>"
        "<div class='pw-brand-emblem' aria-hidden='true'>"
        "<span class='pw-emblem-bar silver'></span>"
        "<span class='pw-emblem-bar red'></span>"
        "</div>"
        "<div>"
        "<div class='pw-brand-title'>PIT-WALL</div>"
        "<div class='pw-brand-sub'>Graph-RAG · M1 Predictor</div>"
        "</div>"
        "</div>"
    )


def render_section_header_html(title: str, subtitle: str = "") -> str:
    """Return a clean technical section header with geometric apex marker."""
    sub_html = f"<div class='pw-section-sub'>{_esc(subtitle)}</div>" if subtitle else ""
    return (
        "<div class='pw-section-head'>"
        "<div class='pw-section-mark' aria-hidden='true'>"
        "<span class='pw-slash red'></span>"
        "<span class='pw-slash silver'></span>"
        "</div>"
        "<div>"
        f"<h2 class='pw-section-title'>{_esc(title)}</h2>"
        f"{sub_html}"
        "</div>"
        "</div>"
    )


def render_hero_stage_html(template_count: int, intent_count: int, threshold: float) -> str:
    """Return the frosted glass hero stage with an abstract geometric telemetry arc."""
    return (
        "<section class='pw-hero' aria-label='Pit-Wall Graph-RAG overview'>"
        "<div class='pw-hero-track' aria-hidden='true'></div>"
        "<div class='pw-hero-content'>"
        "<div class='pw-hero-status'><span class='pw-live-dot'></span>"
        "<span>Deterministic Cypher · Grounded Comparison · Pre-Race LightGBM</span></div>"
        "<h1 class='pw-hero-title'>Ask the Formula 1 knowledge graph</h1>"
        "<p class='pw-hero-desc'>Query race results, qualifying grids, pit stops, and head-to-head teammate duels "
        "over verified Neo4j templates, inspect the evidence subgraph, or launch the 0.29-threshold podium predictor.</p>"
        "<div class='pw-cap-rail'>"
        f"<div class='pw-cap-item'><div class='pw-cap-val'>{int(template_count)}</div>"
        "<div class='pw-cap-lbl'>Approved Cypher templates</div></div>"
        f"<div class='pw-cap-item'><div class='pw-cap-val'>{int(intent_count)}</div>"
        "<div class='pw-cap-lbl'>Deterministic intent classes</div></div>"
        f"<div class='pw-cap-item'><div class='pw-cap-val pw-accent'>{float(threshold):.2f}</div>"
        "<div class='pw-cap-lbl'>M1 podium decision cutoff</div></div>"
        "</div></div></section>"
    )


def _pos_badge_html(pos_val: Any, prefix: str = "P") -> str:
    raw = _clean_cell(pos_val)
    try:
        pos_num = int(raw)
        cls = "pw-pos-p1" if pos_num == 1 else ("pw-pos-p2" if pos_num == 2 else ("pw-pos-p3" if pos_num == 3 else ""))
        label = f"{prefix}{pos_num}"
    except ValueError:
        cls = ""
        label = raw
    return f"<span class='pw-pos-chip {cls}'>{_esc(label)}</span>"


def _grid_delta_html(grid_val: Any, finish_val: Any) -> str:
    try:
        grid_i = int(grid_val)
        fin_i = int(finish_val)
        if grid_i <= 0 or fin_i <= 0:
            return "<span class='pw-mono pw-delta-flat'>—</span>"
        delta = grid_i - fin_i
        if delta > 0:
            return f"<span class='pw-mono pw-delta-up'>+{delta}</span>"
        if delta < 0:
            return f"<span class='pw-mono pw-delta-down'>{delta}</span>"
        return "<span class='pw-mono pw-delta-flat'>0</span>"
    except (TypeError, ValueError):
        return "<span class='pw-mono pw-delta-flat'>—</span>"


def render_timing_tower_html(
    rows: Sequence[Mapping[str, Any]],
    template_name: str,
    *,
    max_visible: int = 12,
) -> str | None:
    """Render an escaped broadcast-style telemetry timing tower for race/qualifying/pit rows."""
    if not rows:
        return None
    tpl = str(template_name or "")
    race_name = _clean_cell(rows[0].get("race_name"))
    race_date = _clean_cell(rows[0].get("race_date"))
    header_meta = f"{len(rows)} row{'s' if len(rows) != 1 else ''}"
    if race_date != "—":
        header_meta = f"{race_date} · {header_meta}"

    body_rows: list[str] = []
    if tpl in _TOWER_RACE_TEMPLATES or ("position_order" in rows[0] and "driver_name" in rows[0]):
        has_grid = "grid" in rows[0]
        title = f"{race_name} — Classification" if race_name != "—" else "Race Telemetry Tower"
        grid_th = "<th>Grid / Δ</th>" if has_grid else ""
        head_html = (
            f"<thead><tr><th>Pos</th><th>Driver</th><th class='pw-tower-col-sec'>Constructor</th>"
            f"{grid_th}<th>Pts</th><th class='pw-tower-col-sec'>Status</th></tr></thead>"
        )
        for r in rows[:max_visible]:
            pos = r.get("position_order", r.get("position"))
            pts = r.get("points")
            pts_str = f"{int(pts)}" if isinstance(pts, (int, float)) and float(pts).is_integer() else _clean_cell(pts)
            grid_td = (
                f"<td class='pw-mono'>G{_esc(_clean_cell(r.get('grid')))} {_grid_delta_html(r.get('grid'), pos)}</td>"
                if has_grid
                else ""
            )
            body_rows.append(
                "<tr>"
                f"<td>{_pos_badge_html(pos)}</td>"
                f"<td><strong>{_esc(_clean_cell(r.get('driver_name')))}</strong></td>"
                f"<td class='pw-tower-col-sec'>{_esc(_clean_cell(r.get('constructor_name')))}</td>"
                f"{grid_td}"
                f"<td class='pw-mono'>{_esc(pts_str)}</td>"
                f"<td class='pw-tower-col-sec'>{_esc(_clean_cell(r.get('status')))}</td>"
                "</tr>"
            )
    elif tpl in _TOWER_QUAL_TEMPLATES or "qualifying_position" in rows[0]:
        has_times = any(_clean_cell(rows[0].get(q)) != "—" for q in ("q1", "q2", "q3"))
        title = f"{race_name} — Qualifying Grid" if race_name != "—" else "Qualifying Telemetry Tower"
        q_th = "<th>Best / Q1 · Q2 · Q3</th>" if has_times else ""
        head_html = (
            f"<thead><tr><th>Grid</th><th>Driver</th><th class='pw-tower-col-sec'>Constructor</th>"
            f"{q_th}</tr></thead>"
        )
        for r in rows[:max_visible]:
            q_parts = [f"Q{idx}:{_clean_cell(r.get(f'q{idx}'))}" for idx in (1, 2, 3) if _clean_cell(r.get(f"q{idx}")) != "—"]
            q_td = f"<td class='pw-mono'>{_esc(' · '.join(q_parts) or '—')}</td>" if has_times else ""
            body_rows.append(
                "<tr>"
                f"<td>{_pos_badge_html(r.get('qualifying_position'))}</td>"
                f"<td><strong>{_esc(_clean_cell(r.get('driver_name')))}</strong></td>"
                f"<td class='pw-tower-col-sec'>{_esc(_clean_cell(r.get('constructor_name')))}</td>"
                f"{q_td}"
                "</tr>"
            )
    elif tpl in _TOWER_PIT_TEMPLATES or ("stop_number" in rows[0] and "milliseconds" in rows[0]):
        title = f"{race_name} — Pit Lane Telemetry" if race_name != "—" else "Pit Lane Telemetry"
        head_html = "<thead><tr><th>Stop</th><th>Driver</th><th>Lap</th><th>Duration</th></tr></thead>"
        for idx, r in enumerate(rows[:max_visible], start=1):
            ms = r.get("milliseconds")
            dur = f"{float(ms) / 1000.0:.3f}s" if ms is not None else _clean_cell(r.get("duration"))
            stop_val = r.get("stop_number", idx)
            body_rows.append(
                "<tr>"
                f"<td>{_pos_badge_html(stop_val, prefix='S')}</td>"
                f"<td><strong>{_esc(_clean_cell(r.get('driver_name')))}</strong></td>"
                f"<td class='pw-mono'>L{_esc(_clean_cell(r.get('lap')))}</td>"
                f"<td class='pw-mono'>{_esc(dur)}</td>"
                "</tr>"
            )
    else:
        return None

    foot_html = ""
    if len(rows) > max_visible:
        foot_html = (
            f"<div class='pw-tower-foot'>Showing top {max_visible} of {len(rows)} retrieved rows · "
            "open Trace &amp; Graph drawer for the complete table.</div>"
        )

    return (
        "<div class='pw-tower'>"
        "<div class='pw-tower-head'>"
        f"<div class='pw-tower-title'>{_esc(title)}</div>"
        f"<div class='pw-tower-meta'>{_esc(header_meta)}</div>"
        "</div>"
        "<div class='pw-tower-scroll'>"
        f"<table class='pw-tower-table'>{head_html}<tbody>{''.join(body_rows)}</tbody></table>"
        "</div>"
        f"{foot_html}"
        "</div>"
    )


def render_h2h_bar_html(row: Mapping[str, Any], template_name: str = "") -> str | None:
    """Render an escaped head-to-head telemetry tug-of-war duel card."""
    if not isinstance(row, Mapping) or "driver_a_ahead" not in row or "driver_b_ahead" not in row:
        return None
    name_a = _clean_cell(row.get("driver_a_name") or "Driver A")
    name_b = _clean_cell(row.get("driver_b_name") or "Driver B")
    a_ahead = max(0, int(row.get("driver_a_ahead") or 0))
    b_ahead = max(0, int(row.get("driver_b_ahead") or 0))
    ties = max(0, int(row.get("ties") or 0))
    total = max(1, a_ahead + b_ahead + ties)

    pct_a = round((a_ahead / total) * 100.0, 2)
    pct_tie = round((ties / total) * 100.0, 2)
    pct_b = round(max(0.0, 100.0 - pct_a - pct_tie), 2)

    if "shared_qualifying_sessions" in row:
        shared_lbl = f"{int(row.get('shared_qualifying_sessions') or total)} shared qualifying sessions"
    else:
        shared_lbl = f"{int(row.get('shared_races') or total)} shared races"
    mode_lbl = "Qualifying duel" if "qualifying" in str(template_name) else "Race finish duel"

    return (
        "<div class='pw-duel'>"
        "<div class='pw-duel-top'>"
        "<div class='pw-duel-side'>"
        f"<div class='pw-duel-name'>{_esc(name_a)}</div>"
        f"<div class='pw-duel-score a'>{a_ahead}</div>"
        "</div>"
        "<div class='pw-duel-mid'>"
        f"<div>{_esc(mode_lbl)}</div>"
        f"<div>{_esc(shared_lbl)} · {ties} tie{'s' if ties != 1 else ''}</div>"
        "</div>"
        "<div class='pw-duel-side right'>"
        f"<div class='pw-duel-name'>{_esc(name_b)}</div>"
        f"<div class='pw-duel-score b'>{b_ahead}</div>"
        "</div>"
        "</div>"
        "<div class='pw-duel-bar' role='img' "
        f"aria-label='{_esc(f'{name_a} {a_ahead}, ties {ties}, {name_b} {b_ahead}')}'>"
        f"<div class='pw-duel-seg-a' style='width:{pct_a}%;'></div>"
        f"<div class='pw-duel-seg-tie' style='width:{pct_tie}%;'></div>"
        f"<div class='pw-duel-seg-b' style='width:{pct_b}%;'></div>"
        "</div>"
        "</div>"
    )


def compute_fact_match_badge(
    answer_text: str,
    rows: Sequence[Mapping[str, Any]],
) -> tuple[int, int] | None:
    """Count retrieved non-ID numeric values echoed verbatim in an answer (read-only indicator)."""
    if not answer_text or not rows:
        return None
    tokens: list[str] = []
    seen: set[str] = set()
    for row in rows[:5]:
        if not isinstance(row, Mapping):
            continue
        for key, val in row.items():
            key_str = str(key).lower()
            if key_str in _ID_KEY_SKIP or key_str.endswith("_id"):
                continue
            if isinstance(val, bool) or val is None:
                continue
            if isinstance(val, (int, float)):
                fval = float(val)
                formatted = str(int(fval)) if fval.is_integer() else f"{fval:.2f}".rstrip("0").rstrip(".")
                if formatted not in seen:
                    seen.add(formatted)
                    tokens.append(formatted)
                    if len(tokens) >= 8:
                        break
        if len(tokens) >= 8:
            break
    if not tokens:
        return None
    matched = sum(
        1
        for tok in tokens
        if re.search(rf"(?<!\d)(?<!\d\.){re.escape(tok)}(?!\d|\.\d)", answer_text)
    )
    return matched, len(tokens)


def render_pitwall_status_html(neo4j_ready: bool, llm_ready: bool) -> str:
    """Return a compact racing-inspired telemetry status indicator pill."""
    if neo4j_ready and llm_ready:
        led_cls, state_txt, meta_txt = "ok", "PIT-WALL LIVE", "GRAPH · LLM"
    elif neo4j_ready:
        led_cls, state_txt, meta_txt = "warn", "FALLBACK MODE", "GRAPH READY · NO LLM KEY"
    else:
        led_cls, state_txt, meta_txt = "err", "GRAPH OFFLINE", "CHECK NEO4J"
    return (
        "<div class='pw-status-pill' role='status'>"
        f"<span class='pw-led {led_cls}' aria-hidden='true'></span>"
        f"<span>{_esc(state_txt)}</span>"
        "<span class='pw-status-sep' aria-hidden='true'>|</span>"
        f"<span class='pw-status-meta'>{_esc(meta_txt)}</span>"
        "</div>"
    )


def render_sidebar_models_pill_html(
    model_a_name: str,
    model_b_name: str,
    llm_ready: bool,
) -> str:
    """Return a compact glass status pill showing active A+B models above sidebar controls."""
    led_cls = "ok" if llm_ready else "warn"
    state_txt = "Active" if llm_ready else "Fallback"
    return (
        "<div class='pw-sidebar-models-pill' role='status'>"
        f"<span class='pw-sidebar-models-names'>Models: {_esc(model_a_name)} + {_esc(model_b_name)}</span>"
        f"<span class='pw-sidebar-models-state'><span class='pw-led {led_cls}' aria-hidden='true'></span>"
        f"<span>{_esc(state_txt)}</span></span>"
        "</div>"
    )


def render_telemetry_loader_html(label: str = "Running telemetry pipeline") -> str:
    """Return a 3-sector Formula telemetry sweep loader."""
    return (
        "<div class='pw-sector-loader' role='status'>"
        f"<div class='pw-sector-lbl'>{_esc(label)}</div>"
        "<div class='pw-sector-bars' aria-hidden='true'>"
        "<div class='pw-sector-track'><div class='pw-sector-fill s1'></div></div>"
        "<div class='pw-sector-track'><div class='pw-sector-fill s2'></div></div>"
        "<div class='pw-sector-track'><div class='pw-sector-fill s3'></div></div>"
        "</div></div>"
    )


__all__ = [
    "BREAKPOINTS",
    "COLORS",
    "GLASS",
    "MOTION",
    "RADII",
    "SHADOWS",
    "SPACING",
    "TYPOGRAPHY",
    "build_glassmorphism_css",
    "build_manual_field_state_css",
    "compute_fact_match_badge",
    "render_brand_header_html",
    "render_h2h_bar_html",
    "render_hero_stage_html",
    "render_pitwall_status_html",
    "render_section_header_html",
    "render_sidebar_models_pill_html",
    "render_telemetry_loader_html",
    "render_timing_tower_html",
]
