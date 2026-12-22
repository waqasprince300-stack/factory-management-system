"""
Threadworks — Dhaaga (Thread) Calculator
Simple, fast & 100% accurate thread/cone calculator for embroidery factories.
"""

import hashlib
import html
import json
import math
import re
import urllib.parse
import uuid
import importlib

import streamlit as st
import streamlit.components.v1 as components

# Reload core modules so updates in core/ are always fresh without restarting server
import core.config
import core.security
import core.parser
import core.calculator

importlib.reload(core.config)
importlib.reload(core.security)
importlib.reload(core.parser)
importlib.reload(core.calculator)

from core.config import (
    DEFAULT_MACHINE_HEADS,
    DEFAULT_BASE_COLORS,
    DEFAULT_CONE_CAPACITY_METERS,
    DEFAULT_CONE_CAPACITY_YARDS,
    DOUBLE_HEAD_WIDTH_THRESHOLD_MM,
    YARDS_TO_METERS,
)
from core.security import validate_uploaded_file
from core.parser import (
    parse_wilcom_pdf,
    parse_image_part,
    update_image_thread_colors,
    rescale_part_thread_colors,
    extract_repeat_from_text,
)
from core.calculator import (
    aggregate_suit_parts,
    calculate_full_production,
    compute_part_heads_config,
    get_part_mode_options,
    is_boring_tool,
)

# ═══════════════════════════════════════════════════════════════════════════
# PAGE SETUP & STATE
# ═══════════════════════════════════════════════════════════════════════════
st.set_page_config(
    page_title="Threadworks • Dhaaga Calculator",
    page_icon="🧵",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def _safe_int_param(key, default_val, min_v, max_v):
    try:
        if key in st.query_params:
            return max(min_v, min(max_v, int(st.query_params[key])))
    except Exception:
        pass
    return default_val


def _safe_float_param(key, default_val, min_v, max_v):
    try:
        if key in st.query_params:
            return max(min_v, min(max_v, float(st.query_params[key])))
    except Exception:
        pass
    return default_val


url_theme = st.query_params.get("theme", "").strip().lower()
_defaults = {
    "theme_mode": "Dark" if url_theme == "dark" else "Light",
    "saved_heads": _safe_int_param("heads", DEFAULT_MACHINE_HEADS, 1, 120),
    "saved_shades": _safe_int_param("shades", DEFAULT_BASE_COLORS, 1, 30),
    "saved_lots": _safe_float_param("lots", 1.0, 0.5, 50.0),
    "saved_waste": _safe_float_param("waste", 0.0, 0.0, 30.0),
    "suit_design_name": "",
    "parts": {},
    "uploader_key": 0,
    "deleted_parts": set(),
}
for _k, _v in _defaults.items():
    if _k not in st.session_state:
        st.session_state[_k] = _v

is_dark = (st.session_state.theme_mode == "Dark")

# ═══════════════════════════════════════════════════════════════════════════
# MODERN DESIGN SYSTEM (LIGHT & DARK THEME)
# ═══════════════════════════════════════════════════════════════════════════
if is_dark:
    theme_vars = """
    :root {
        --bg-main: #090e1a;
        --bg-surface: #111827;
        --bg-elevated: #1a2436;
        --bg-subtle: #141d2e;
        --border: #25334a;
        --border-strong: #334766;
        --text: #f8fafc;
        --text-sec: #cbd5e1;
        --text-muted: #94a3b8;
        --accent: #f59e0b;
        --accent-soft: rgba(245, 158, 11, 0.14);
        --accent-border: rgba(245, 158, 11, 0.42);
        --blue: #38bdf8;
        --blue-soft: rgba(56, 189, 248, 0.12);
        --blue-border: rgba(56, 189, 248, 0.35);
        --purple: #c084fc;
        --purple-soft: rgba(192, 132, 252, 0.14);
        --purple-border: rgba(192, 132, 252, 0.38);
        --green: #34d399;
        --green-soft: rgba(52, 211, 153, 0.13);
        --green-border: rgba(52, 211, 153, 0.36);
        --red: #f87171;
        --red-soft: rgba(248, 113, 113, 0.14);
        --red-border: rgba(248, 113, 113, 0.40);
        --hero-grad: linear-gradient(135deg, #131e33 0%, #0f172a 60%, #1c1917 100%);
        --kpi-featured-bg: linear-gradient(135deg, rgba(245, 158, 11, 0.18) 0%, rgba(217, 119, 6, 0.06) 100%);
        --shadow: 0 8px 24px rgba(0, 0, 0, 0.42);
        --shadow-sm: 0 2px 10px rgba(0, 0, 0, 0.28);
        --input-bg: #0c1322;
        --row-hover: #1a263b;
        --table-head: #151f33;
        --total-row: rgba(245, 158, 11, 0.12);
    }
    """
else:
    theme_vars = """
    :root {
        --bg-main: #f3f6fb;
        --bg-surface: #ffffff;
        --bg-elevated: #f8fafc;
        --bg-subtle: #f1f5f9;
        --border: #e2e8f0;
        --border-strong: #cbd5e1;
        --text: #0f172a;
        --text-sec: #334155;
        --text-muted: #64748b;
        --accent: #d97706;
        --accent-soft: #fef3c7;
        --accent-border: #fcd34d;
        --blue: #0284c7;
        --blue-soft: #e0f2fe;
        --blue-border: #7dd3fc;
        --purple: #7c3aed;
        --purple-soft: #f3e8ff;
        --purple-border: #d8b4fe;
        --green: #059669;
        --green-soft: #d1fae5;
        --green-border: #6ee7b7;
        --red: #dc2626;
        --red-soft: #fee2e2;
        --red-border: #fca5a5;
        --hero-grad: linear-gradient(135deg, #0f172a 0%, #1e293b 65%, #312e81 100%);
        --kpi-featured-bg: linear-gradient(135deg, #fffbeb 0%, #fef3c7 100%);
        --shadow: 0 10px 30px rgba(15, 23, 42, 0.06);
        --shadow-sm: 0 2px 10px rgba(15, 23, 42, 0.04);
        --input-bg: #ffffff;
        --row-hover: #f8fafc;
        --table-head: #f1f5f9;
        --total-row: #fffbeb;
    }
    """

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;600;700;800&display=swap');

{theme_vars}

html, body, .stApp, [data-testid="stAppViewContainer"], [class*="css"] {{
    background-color: var(--bg-main) !important;
    color: var(--text) !important;
    font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important;
}}
#MainMenu, footer, header[data-testid="stHeader"] {{ visibility: hidden; height: 0; }}
.block-container {{
    padding-top: 1.1rem !important;
    padding-bottom: 2.5rem !important;
    max-width: 1180px !important;
}}

/* Brand Hero Bar */
.hero-bar {{
    background: var(--hero-grad);
    border: 1px solid rgba(255, 255, 255, 0.1);
    border-radius: 16px;
    padding: 16px 22px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    box-shadow: var(--shadow);
}}
.hero-left {{ display: flex; align-items: center; gap: 14px; min-width: 0; }}
.hero-icon {{
    width: 46px; height: 46px; border-radius: 12px;
    background: linear-gradient(135deg, #f59e0b 0%, #ea580c 100%);
    display: flex; align-items: center; justify-content: center;
    font-size: 1.5rem; box-shadow: 0 6px 16px rgba(245, 158, 11, 0.35);
    flex-shrink: 0;
}}
.hero-title {{
    font-size: 1.35rem; font-weight: 800; color: #ffffff !important;
    letter-spacing: -0.02em; line-height: 1.15;
}}
.hero-sub {{
    font-size: 0.83rem; color: #cbd5e1 !important; margin-top: 3px; font-weight: 500;
}}
.hero-pill {{
    background: rgba(245, 158, 11, 0.16);
    border: 1px solid rgba(245, 158, 11, 0.42);
    color: #fbbf24 !important;
    font-size: 0.72rem; font-weight: 800; letter-spacing: 0.04em;
    text-transform: uppercase; padding: 5px 12px; border-radius: 999px;
    white-space: nowrap; flex-shrink: 0;
}}

/* Section Headings */
.sec-head {{
    display: flex; align-items: center; gap: 10px;
    margin: 20px 0 10px 0;
}}
.sec-num {{
    width: 26px; height: 26px; border-radius: 8px;
    background: var(--accent); color: #ffffff !important;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.82rem; font-weight: 800;
    display: inline-flex; align-items: center; justify-content: center;
    flex-shrink: 0;
}}
.sec-title {{
    font-size: 1.02rem; font-weight: 800; color: var(--text);
    letter-spacing: -0.01em;
}}

/* Complete Light & Dark Widget Styling */
label, [data-testid="stWidgetLabel"] p,
[data-testid="stRadio"] label p,
[data-testid="stCheckbox"] label p {{
    color: var(--text-sec) !important;
    font-size: 0.82rem !important;
    font-weight: 700 !important;
}}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {{
    color: var(--text-muted) !important;
}}
[data-testid="stNumberInputContainer"] {{
    background-color: var(--input-bg) !important;
    border: 1.5px solid var(--border-strong) !important;
    border-radius: 10px !important;
    overflow: hidden;
}}
[data-testid="stNumberInputContainer"]:focus-within {{
    border-color: var(--accent) !important;
    box-shadow: 0 0 0 3px var(--accent-soft) !important;
}}
[data-testid="stNumberInput"] input {{
    background-color: transparent !important;
    color: var(--text) !important;
    border: none !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-weight: 700 !important;
}}
button[data-testid="stNumberInputStepDown"],
button[data-testid="stNumberInputStepUp"] {{
    background-color: var(--bg-subtle) !important;
    color: var(--text) !important;
    border: none !important;
    border-left: 1px solid var(--border) !important;
}}
button[data-testid="stNumberInputStepDown"]:hover,
button[data-testid="stNumberInputStepUp"]:hover {{
    background-color: var(--accent-soft) !important;
    color: var(--accent) !important;
}}
button[data-testid="stNumberInputStepDown"] svg,
button[data-testid="stNumberInputStepUp"] svg {{
    fill: var(--text-sec) !important;
}}
[data-testid="stTextInput"] input,
[data-testid="stTextArea"] textarea {{
    background-color: var(--input-bg) !important;
    color: var(--text) !important;
    border: 1.5px solid var(--border-strong) !important;
    border-radius: 10px !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-weight: 600 !important;
}}
[data-testid="stTextInput"] input:focus,
[data-testid="stTextArea"] textarea:focus {{
    border-color: var(--accent) !important;
    box-shadow: 0 0 0 3px var(--accent-soft) !important;
}}
[data-baseweb="select"] > div {{
    background-color: var(--input-bg) !important;
    color: var(--text) !important;
    border: 1.5px solid var(--border-strong) !important;
    border-radius: 10px !important;
    font-weight: 600 !important;
}}
[data-baseweb="select"] span, [data-baseweb="select"] svg {{
    color: var(--text) !important;
    fill: var(--text-sec) !important;
}}
/* Selectbox Dropdown Menu (Critical for Dark Mode) */
[data-baseweb="popover"],
[data-baseweb="popover"] > div,
[data-baseweb="menu"],
ul[role="listbox"] {{
    background-color: var(--bg-surface) !important;
    color: var(--text) !important;
    border: 1px solid var(--border-strong) !important;
    border-radius: 10px !important;
    box-shadow: var(--shadow) !important;
}}
li[role="option"] {{
    background-color: var(--bg-surface) !important;
    color: var(--text) !important;
    font-weight: 600 !important;
}}
li[role="option"]:hover, li[role="option"][aria-selected="true"] {{
    background-color: var(--accent-soft) !important;
    color: var(--accent) !important;
}}
/* File Uploader Dropzone & Uploaded Files */
[data-testid="stFileUploaderDropzone"] {{
    background: var(--bg-surface) !important;
    border: 2px dashed var(--border-strong) !important;
    border-radius: 14px !important;
    padding: 14px 18px !important;
    transition: border-color 0.2s ease, background 0.2s ease;
}}
[data-testid="stFileUploaderDropzone"]:hover {{
    border-color: var(--accent) !important;
    background: var(--bg-elevated) !important;
}}
[data-testid="stFileUploaderDropzoneInstructions"],
[data-testid="stFileUploaderDropzoneInstructions"] span,
[data-testid="stFileUploaderDropzoneInstructions"] small {{
    color: var(--text-sec) !important;
}}
[data-testid="stFileUploaderDropzone"] svg {{
    fill: var(--accent) !important;
    color: var(--accent) !important;
}}
[data-testid="stFileUploaderFile"],
[data-testid="stFileUploaderFileName"],
[data-testid="stFileUploaderFileData"] small {{
    color: var(--text-sec) !important;
}}
[data-testid="stFileUploaderDeleteBtn"] svg {{
    fill: var(--text-muted) !important;
}}
/* Bordered Containers & Expanders */
[data-testid="stVerticalBlockBorderWrapper"] {{
    background: var(--bg-surface) !important;
    border: 1px solid var(--border) !important;
    border-radius: 14px !important;
    box-shadow: var(--shadow-sm) !important;
    padding: 6px 10px !important;
}}
.stButton > button {{
    background: var(--bg-surface) !important;
    color: var(--text) !important;
    border: 1.5px solid var(--border-strong) !important;
    border-radius: 10px !important;
    font-weight: 700 !important;
    transition: all 0.16s ease !important;
}}
.stButton > button:hover {{
    border-color: var(--accent) !important;
    color: var(--accent) !important;
    transform: translateY(-1px);
}}
[data-testid="stExpander"] {{
    background: var(--bg-surface) !important;
    border: 1px solid var(--border) !important;
    border-radius: 12px !important;
}}
[data-testid="stExpander"] summary,
[data-testid="stExpander"] summary p {{
    color: var(--text) !important;
    font-weight: 700 !important;
}}
[data-testid="stExpander"] summary svg {{
    fill: var(--text-sec) !important;
    color: var(--text-sec) !important;
}}
/* Code Block (WhatsApp Preview) in Both Themes */
[data-testid="stCode"],
[data-testid="stCode"] pre {{
    background: var(--bg-elevated) !important;
    border: 1px solid var(--border) !important;
    border-radius: 11px !important;
}}
[data-testid="stCode"] code {{
    color: var(--text) !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 0.86rem !important;
}}
[data-testid="stCode"] button {{
    color: var(--text-sec) !important;
}}

/* KPI Grid (Desktop: 3 cols | Mobile: Featured full-width + 2 side-by-side) */
.kpi-grid {{
    display: grid;
    grid-template-columns: 1.35fr 1fr 1fr;
    gap: 14px;
    margin-bottom: 4px;
}}
.mob-sub {{
    display: none;
    font-size: 0.74rem;
    color: var(--text-muted);
    margin-top: 3px;
    line-height: 1.35;
}}

/* Keep radio aligned cleanly with adjacent number inputs */
[data-testid="stRadio"] > div[role="radiogroup"] {{
    min-height: 40px;
    align-items: center;
    gap: 10px !important;
}}
/* Hidden layout hook containers (zero visual height/gap) */
[data-testid="stElementContainer"]:has(.mob-hook) {{
    display: none !important;
    height: 0 !important;
    margin: 0 !important;
    padding: 0 !important;
}}
/* Inline Order Summary Tile inside Settings Card */
.order-mini-box {{
    background: var(--accent-soft);
    border: 1px solid var(--accent-border);
    border-radius: 10px;
    padding: 7px 10px;
    min-height: 42px;
    display: flex;
    flex-direction: column;
    justify-content: center;
    margin-top: 24px;
    line-height: 1.25;
}}
.order-mini-top {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.88rem; font-weight: 800; color: var(--accent);
    white-space: nowrap;
}}
.order-mini-sub {{
    font-size: 0.72rem; font-weight: 700; color: var(--text-sec);
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}}

/* Mobile Responsive Adjustments (Phone & Tablet Optimized) */
@media (max-width: 768px) {{
    .block-container {{
        padding: 0.45rem 0.45rem 1.8rem 0.45rem !important;
        max-width: 100% !important;
    }}
    [data-testid="stVerticalBlock"] {{
        gap: 0.5rem !important;
    }}
    [data-testid="stVerticalBlockBorderWrapper"] {{
        padding: 8px 9px !important;
        border-radius: 12px !important;
    }}
    .hero-bar {{ padding: 10px 12px; gap: 9px; border-radius: 12px; }}
    .hero-icon {{ width: 34px; height: 34px; font-size: 1.15rem; border-radius: 9px; }}
    .hero-title {{ font-size: 1.0rem; }}
    .hero-sub {{ font-size: 0.72rem; }}
    .hero-pill {{ display: none; }}
    .sec-head {{ margin: 12px 0 6px 0; }}
    .sec-title {{ font-size: 0.92rem; }}
    .part-head {{ gap: 5px; padding-bottom: 6px; margin-bottom: 6px; }}
    .part-name {{ font-size: 0.92rem; }}
    .chip {{ font-size: 0.69rem; padding: 2px 7px; }}
    [data-testid="stNumberInput"] input,
    [data-testid="stTextInput"] input,
    [data-testid="stTextArea"] textarea {{
        font-size: 16px !important;
        padding: 6px 8px !important;
    }}
    button[data-testid="stNumberInputStepDown"],
    button[data-testid="stNumberInputStepUp"] {{
        width: 30px !important;
        min-width: 30px !important;
        padding: 0 !important;
    }}
    [data-testid="stFileUploaderDropzone"] {{
        padding: 10px 12px !important;
    }}
    .stButton > button {{
        min-height: 42px !important;
        padding: 4px 10px !important;
    }}
    .order-mini-box {{
        margin-top: 22px;
        padding: 5px 8px;
    }}
}}
@media (max-width: 640px) {{
    /* Keep Hero + Theme Toggle cleanly side-by-side on mobile */
    [data-testid="stHorizontalBlock"]:has(.mob-hero-row) {{
        display: grid !important;
        grid-template-columns: minmax(0, 1fr) 92px !important;
        gap: 6px !important;
        align-items: center !important;
    }}
    [data-testid="stHorizontalBlock"]:has(.mob-hero-row) > [data-testid="stColumn"] {{
        width: auto !important; min-width: 0 !important; flex: none !important;
    }}
    /* 2-Column Symmetric Grid for Settings (eliminates 7-row vertical bloat!) */
    [data-testid="stHorizontalBlock"]:has(.mob-2col-row) {{
        display: grid !important;
        grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
        gap: 8px 10px !important;
        align-items: end !important;
    }}
    [data-testid="stHorizontalBlock"]:has(.mob-2col-row) > [data-testid="stColumn"] {{
        width: auto !important; min-width: 0 !important; flex: none !important;
    }}
    /* Compact Part Card Controls: Head Setting full width -> Repeat + ✕ side-by-side -> Stats full width */
    [data-testid="stHorizontalBlock"]:has(.mob-part-ctrl) {{
        display: grid !important;
        grid-template-columns: minmax(0, 1fr) 48px !important;
        gap: 8px !important;
        align-items: end !important;
    }}
    [data-testid="stHorizontalBlock"]:has(.mob-part-ctrl) > [data-testid="stColumn"] {{
        width: auto !important; min-width: 0 !important; flex: none !important;
    }}
    [data-testid="stHorizontalBlock"]:has(.mob-part-ctrl) > [data-testid="stColumn"]:nth-child(1) {{
        grid-column: 1 / -1 !important; order: 1;
    }}
    [data-testid="stHorizontalBlock"]:has(.mob-part-ctrl) > [data-testid="stColumn"]:nth-child(2) {{
        grid-column: 1 / 2 !important; order: 2;
    }}
    [data-testid="stHorizontalBlock"]:has(.mob-part-ctrl) > [data-testid="stColumn"]:nth-child(4) {{
        grid-column: 2 / 3 !important; order: 3;
    }}
    [data-testid="stHorizontalBlock"]:has(.mob-part-ctrl) > [data-testid="stColumn"]:nth-child(3) {{
        grid-column: 1 / -1 !important; order: 4;
    }}
    .kpi-grid {{
        grid-template-columns: 1fr 1fr;
        gap: 8px;
    }}
    .kpi-card {{ padding: 12px 13px; border-radius: 12px; }}
    .kpi-card.featured {{ grid-column: 1 / -1; }}
    .kpi-card .lbl {{ font-size: 0.68rem; }}
    .kpi-card .val {{ font-size: 1.5rem; }}
    .kpi-card.featured .val {{ font-size: 1.85rem; }}
    .kpi-card .sub {{ font-size: 0.74rem; }}
    .col-hide-sm {{ display: none !important; }}
    .mob-sub {{ display: block; }}
    table.dt {{ font-size: 0.85rem; }}
    table.dt thead th, table.dt tbody td {{ padding: 8px 7px; }}
    .cone-pill {{ font-size: 0.90rem; padding: 3px 9px; }}
    .order-mini-box {{ margin-top: 0; }}
}}

/* Summary Strip below Settings */
.order-strip {{
    background: var(--bg-surface);
    border: 1px solid var(--border);
    border-radius: 11px;
    padding: 9px 14px;
    display: flex; flex-wrap: wrap; gap: 14px; align-items: center;
    font-size: 0.83rem; color: var(--text-sec);
    margin-top: 4px;
    box-shadow: var(--shadow-sm);
}}
.order-strip b {{
    color: var(--text); font-family: 'JetBrains Mono', monospace;
}}
.strip-dot {{ color: var(--border-strong); }}

/* Empty Upload Card */
.empty-card {{
    background: var(--bg-surface);
    border: 2px dashed var(--border-strong);
    border-radius: 16px;
    padding: 42px 24px;
    text-align: center;
    margin-top: 14px;
    box-shadow: var(--shadow-sm);
}}
.empty-icon {{ font-size: 2.8rem; margin-bottom: 10px; }}
.empty-title {{ font-size: 1.15rem; font-weight: 800; color: var(--text); margin-bottom: 6px; }}
.empty-sub {{ font-size: 0.88rem; color: var(--text-muted); max-width: 520px; margin: 0 auto; line-height: 1.6; }}

/* Part Cards */
.part-head {{
    display: flex; flex-wrap: wrap; gap: 8px; align-items: center;
    padding-bottom: 8px; margin-bottom: 8px;
    border-bottom: 1px solid var(--border);
}}
.part-name {{ font-weight: 800; font-size: 1.02rem; color: var(--text); margin-right: 4px; }}
.chip {{
    display: inline-flex; align-items: center; gap: 4px;
    background: var(--bg-subtle); border: 1px solid var(--border);
    border-radius: 999px; padding: 2px 10px;
    font-size: 0.76rem; font-weight: 700; color: var(--text-sec);
    font-family: 'JetBrains Mono', monospace;
}}
.chip-amber {{ background: var(--accent-soft); border-color: var(--accent-border); color: var(--accent); }}
.chip-blue {{ background: var(--blue-soft); border-color: var(--blue-border); color: var(--blue); }}
.chip-red {{ background: var(--red-soft); border-color: var(--red-border); color: var(--red); }}
.chip-green {{ background: var(--green-soft); border-color: var(--green-border); color: var(--green); }}
.chip-purple {{ background: var(--purple-soft); border-color: var(--purple-border); color: var(--purple); }}

.part-stats {{
    background: var(--bg-elevated);
    border: 1px solid var(--border);
    border-radius: 11px;
    padding: 9px 13px;
    display: flex; flex-direction: column; gap: 4px;
    font-size: 0.82rem; color: var(--text-sec);
}}
.part-stats-row {{
    display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap;
}}
.mono {{ font-family: 'JetBrains Mono', monospace; font-weight: 700; color: var(--text); }}
.mono-green {{ font-family: 'JetBrains Mono', monospace; font-weight: 800; color: var(--green); }}
.mono-amber {{ font-family: 'JetBrains Mono', monospace; font-weight: 800; color: var(--accent); }}

/* KPI Result Grid */
.kpi-card {{
    background: var(--bg-surface);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 18px 20px;
    box-shadow: var(--shadow);
    position: relative;
    overflow: hidden;
}}
.kpi-card.featured {{
    background: var(--kpi-featured-bg);
    border: 1.5px solid var(--accent-border);
}}
.kpi-card.emerald {{
    border-top: 3px solid var(--green);
}}
.kpi-card.blue {{
    border-top: 3px solid var(--blue);
}}
.kpi-card .lbl {{
    font-size: 0.76rem; font-weight: 800; letter-spacing: 0.06em;
    text-transform: uppercase; color: var(--text-muted); margin-bottom: 6px;
}}
.kpi-card.featured .lbl {{ color: var(--accent); }}
.kpi-card .val {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 2.15rem; font-weight: 800; color: var(--text);
    line-height: 1.1; letter-spacing: -0.02em;
}}
.kpi-card.featured .val {{ color: var(--accent); }}
.kpi-card.emerald .val {{ color: var(--green); }}
.kpi-card .sub {{
    font-size: 0.82rem; color: var(--text-sec); margin-top: 6px; font-weight: 600;
}}

/* Modern Data Table */
.table-wrap {{
    background: var(--bg-surface);
    border: 1px solid var(--border);
    border-radius: 14px;
    overflow-x: auto;
    box-shadow: var(--shadow-sm);
    margin-top: 12px;
}}
table.dt {{
    width: 100%; border-collapse: collapse; font-size: 0.89rem;
}}
table.dt thead th {{
    background: var(--table-head);
    color: var(--text-muted);
    font-size: 0.74rem; font-weight: 800;
    text-transform: uppercase; letter-spacing: 0.05em;
    padding: 11px 12px; text-align: left;
    border-bottom: 1.5px solid var(--border-strong);
    white-space: nowrap;
}}
table.dt tbody td {{
    padding: 11px 12px;
    border-bottom: 1px solid var(--border);
    color: var(--text);
    vertical-align: middle;
}}
table.dt tbody tr:hover td {{ background: var(--row-hover); }}
table.dt td.num, table.dt th.num {{
    text-align: right;
    font-family: 'JetBrains Mono', monospace;
    font-variant-numeric: tabular-nums;
}}
table.dt tr.total td {{
    font-weight: 900;
    background: var(--total-row);
    border-top: 2px solid var(--accent);
    border-bottom: none;
    font-size: 0.96rem;
    padding: 13px 12px;
}}
.cone-pill {{
    display: inline-block;
    background: var(--accent-soft);
    border: 1px solid var(--accent-border);
    color: var(--accent);
    font-family: 'JetBrains Mono', monospace;
    font-weight: 800; font-size: 0.95rem;
    padding: 2px 10px; border-radius: 8px;
    min-width: 42px; text-align: center;
}}
.tag-same {{
    background: var(--purple-soft); color: var(--purple);
    border: 1px solid var(--purple-border);
    border-radius: 999px; padding: 2px 10px;
    font-size: 0.74rem; font-weight: 800; white-space: nowrap;
}}
.tag-common {{
    background: var(--blue-soft); color: var(--blue);
    border: 1px solid var(--blue-border);
    border-radius: 999px; padding: 2px 10px;
    font-size: 0.74rem; font-weight: 800; white-space: nowrap;
}}

/* WhatsApp Action Button */
.wa-btn {{
    display: flex; align-items: center; justify-content: center; gap: 8px;
    background: linear-gradient(135deg, #16a34a 0%, #15803d 100%);
    color: #ffffff !important; font-weight: 800; font-size: 0.95rem;
    padding: 13px 18px; border-radius: 12px; text-decoration: none !important;
    box-shadow: 0 6px 18px rgba(22, 163, 74, 0.30);
    transition: transform 0.16s ease, box-shadow 0.16s ease;
    margin-bottom: 10px;
}}
.wa-btn:hover {{
    transform: translateY(-2px);
    box-shadow: 0 10px 24px rgba(22, 163, 74, 0.40);
}}
.wa-tip {{
    background: var(--bg-surface); border: 1px solid var(--border);
    border-radius: 11px; padding: 11px 13px;
    font-size: 0.80rem; color: var(--text-muted); line-height: 1.5;
}}
</style>
""", unsafe_allow_html=True)

# ═══════════════════════════════════════════════════════════════════════════
# TOP HERO HEADER + THEME TOGGLE
# ═══════════════════════════════════════════════════════════════════════════
h_col1, h_col2 = st.columns([8.5, 1.5], vertical_alignment="center")
with h_col1:
    st.markdown("""
    <div class="hero-bar">
        <div class="hero-left">
            <div class="hero-icon">🧵</div>
            <div>
                <div class="hero-title">Threadworks • Dhaaga Calculator</div>
                <div class="hero-sub">Wilcom PDF upload karein → Repeat &amp; Head check karein → Exact Cones &amp; Machine Repeats</div>
            </div>
        </div>
        <div class="hero-pill">100% Thread Precision</div>
    </div>
    """, unsafe_allow_html=True)
with h_col2:
    st.markdown('<span class="mob-hook mob-hero-row"></span>', unsafe_allow_html=True)
    t_btn_lbl = "☀️ Light" if is_dark else "🌙 Dark"
    if st.button(t_btn_lbl, key="theme_toggle", width="stretch"):
        new_t = "Light" if is_dark else "Dark"
        st.session_state.theme_mode = new_t
        st.query_params["theme"] = new_t.lower()
        st.rerun()

# ═══════════════════════════════════════════════════════════════════════════
# STEP 1: UPLOAD
# ═══════════════════════════════════════════════════════════════════════════
st.markdown('<div class="sec-head"><span class="sec-num">1</span><span class="sec-title">Wilcom PDF / Photo Upload</span></div>', unsafe_allow_html=True)
c_up, c_reset = st.columns([8.5, 1.5], vertical_alignment="center")
with c_up:
    uploaded_files = st.file_uploader(
        "Wilcom PDF / Photo",
        type=["pdf", "png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        key=f"file_uploader_{st.session_state.uploader_key}",
        label_visibility="collapsed",
    )
with c_reset:
    if st.button("🗑️ Reset All", width="stretch", help="Tamam files aur settings clear karein"):
        st.session_state.parts = {}
        st.session_state.suit_design_name = ""
        st.session_state.deleted_parts = set()
        st.session_state._user_set_heads = False
        st.session_state.pop("saved_suits", None)
        st.session_state.uploader_key += 1
        st.rerun()

# ═══════════════════════════════════════════════════════════════════════════
# STEP 2: ORDER & MACHINE SETTINGS (4x2 DESKTOP / COMPACT 2x4 MOBILE)
# ═══════════════════════════════════════════════════════════════════════════
st.markdown('<div class="sec-head"><span class="sec-num">2</span><span class="sec-title">Machine &amp; Order Settings</span></div>', unsafe_allow_html=True)
with st.container(border=True):
    r1_c1, r1_c2, r1_c3, r1_c4 = st.columns([1.0, 1.0, 1.0, 1.0], gap="small")

    with r1_c1:
        st.markdown('<span class="mob-hook mob-2col-row"></span>', unsafe_allow_html=True)
        machine_heads = st.number_input(
            "Machine Heads", min_value=1, max_value=120,
            value=int(st.session_state.saved_heads), step=1,
        )
        if machine_heads != st.session_state.saved_heads:
            st.session_state.saved_heads = machine_heads
            st.session_state._user_set_heads = True
            st.query_params["heads"] = str(machine_heads)
            st.rerun()

    with r1_c2:
        base_colors_count = st.number_input(
            "Base Shades", min_value=1, max_value=30,
            value=int(st.session_state.saved_shades), step=1,
        )
        if base_colors_count != st.session_state.saved_shades:
            st.session_state.saved_shades = base_colors_count
            st.query_params["shades"] = str(base_colors_count)

    pieces_per_lot = machine_heads * base_colors_count

    with r1_c3:
        lots_mode = st.radio("Order Unit", ["Lots", "Suits"], index=0, horizontal=True)

    with r1_c4:
        if lots_mode == "Lots":
            lots_count = st.number_input(
                "Kul Lots", min_value=0.5, max_value=50.0,
                value=max(0.5, min(50.0, float(st.session_state.saved_lots))),
                step=0.5, format="%.1f",
                help=f"1 Lot = {pieces_per_lot} Suits ({base_colors_count} Shades × {machine_heads} Heads)",
            )
            if lots_count != st.session_state.saved_lots:
                st.session_state.saved_lots = lots_count
                st.query_params["lots"] = f"{lots_count:g}"
            num_pieces = max(1, int(math.floor(pieces_per_lot * lots_count + 0.5)))
            st.session_state.saved_suits = num_pieces
        else:
            default_suits = int(st.session_state.get("saved_suits") or max(1, pieces_per_lot))
            num_pieces = st.number_input(
                "Kul Suits", min_value=1, max_value=100000,
                value=max(1, min(100000, default_suits)), step=1,
            )
            st.session_state.saved_suits = num_pieces
            lots_count = num_pieces / float(max(1, pieces_per_lot))

    lots_disp = round(lots_count, 2)

    r2_c1, r2_c2, r2_c3, r2_c4 = st.columns([1.0, 1.0, 1.0, 1.0], gap="small")
    with r2_c1:
        st.markdown('<span class="mob-hook mob-2col-row"></span>', unsafe_allow_html=True)
        cone_unit = st.selectbox("Cone Unit", ["Meters", "Yards"], index=0)
    with r2_c2:
        default_cap = DEFAULT_CONE_CAPACITY_METERS if cone_unit == "Meters" else DEFAULT_CONE_CAPACITY_YARDS
        cone_capacity_val = st.number_input(
            f"1 Cone ({'m' if cone_unit == 'Meters' else 'yd'})",
            min_value=100.0, max_value=50000.0,
            value=float(default_cap), step=100.0, format="%.0f",
        )
    with r2_c3:
        waste_pct = st.number_input(
            "Wastage %", min_value=0.0, max_value=30.0,
            value=float(st.session_state.saved_waste), step=1.0, format="%.1f",
        )
        if waste_pct != st.session_state.saved_waste:
            st.session_state.saved_waste = waste_pct
            st.query_params["waste"] = f"{waste_pct:.1f}"
    with r2_c4:
        st.markdown(
            f'<div class="order-mini-box">'
            f'<div class="order-mini-top">📦 {num_pieces} Suits ({lots_disp:g}L)</div>'
            f'<div class="order-mini-sub">1 Lot = {pieces_per_lot} • {round(num_pieces / float(base_colors_count), 2):g}/shade</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

# ═══════════════════════════════════════════════════════════════════════════
# PARSE UPLOADS
# ═══════════════════════════════════════════════════════════════════════════
if uploaded_files:
    for u in uploaded_files:
        c = u.getvalue()
        fname = u.name
        is_valid, err_msg = validate_uploaded_file(c, fname)
        if not is_valid:
            st.error(f"⚠️ {fname}: {err_msg}")
            continue

        h = hashlib.sha256(c).hexdigest()
        ext = fname.lower().rsplit(".", 1)[-1]
        if not st.session_state.get("suit_design_name"):
            raw_nm = fname.rsplit(".", 1)[0]
            clean_raw = re.sub(r'[\(\[\{].*?[\)\]\}]', '', raw_nm).strip() or raw_nm.strip()
            if re.search(r'^(?:whatsapp image|img_|screenshot|image|photo)\b', clean_raw, re.I):
                st.session_state.suit_design_name = "Embroidery Design"
            else:
                st.session_state.suit_design_name = clean_raw

        # Auto-detect machine heads from file name (e.g. "28 Head")
        h_match = re.search(r'(?:[\(\[\{_\s]|^)(20|24|28|30|32|36|40|44|48|56)[\s-]*(?:head|heads|h)\b', fname, re.I)
        if h_match and not st.session_state.get("_user_set_heads"):
            auto_heads_val = int(h_match.group(1))
            if auto_heads_val != st.session_state.saved_heads:
                st.session_state.saved_heads = auto_heads_val
                st.query_params["heads"] = str(auto_heads_val)
                st.rerun()

        if ext == "pdf":
            try:
                parsed_parts = parse_wilcom_pdf(c, fname)
                if isinstance(parsed_parts, dict):
                    parsed_parts = [parsed_parts]
                for idx, part_data in enumerate(parsed_parts):
                    sub_h = f"{h}_{idx}" if len(parsed_parts) > 1 else h
                    if sub_h not in st.session_state.parts and sub_h not in st.session_state.deleted_parts:
                        part_data["hash"] = sub_h
                        part_data["file_name"] = fname
                        st.session_state.parts[sub_h] = part_data
            except Exception as e:
                st.error(f"PDF read error ({fname}): {e}")
        else:
            if h not in st.session_state.parts and h not in st.session_state.deleted_parts:
                try:
                    data = parse_image_part(c, fname)
                    data["hash"] = h
                    data["file_name"] = fname
                    st.session_state.parts[h] = data
                except Exception as e:
                    st.error(f"Photo read error ({fname}): {e}")

if not st.session_state.parts:
    st.markdown("""
    <div class="empty-card">
        <div class="empty-icon">📂</div>
        <div class="empty-title">Wilcom Worksheet Upload Karein</div>
        <div class="empty-sub">
            Upar <strong>Browse files</strong> par click karein ya Wilcom PDF drag-drop karein.<br/>
            Ek suit ke tamam parts (Front, Back, Bazu, Dupatta) ek saath upload kar sakte hain — har color ke exact cones aur machine repeats foran calculate ho jayenge.
        </div>
    </div>
    """, unsafe_allow_html=True)
    st.stop()

# ═══════════════════════════════════════════════════════════════════════════
# STEP 3: PARTS — REPEAT & HEAD SETTING
# ═══════════════════════════════════════════════════════════════════════════
t1, t2 = st.columns([6.8, 3.2], vertical_alignment="bottom")
with t1:
    st.markdown(
        f'<div class="sec-head"><span class="sec-num">3</span>'
        f'<span class="sec-title">Design Parts ({len(st.session_state.parts)}) — Repeat &amp; Head Setting</span></div>',
        unsafe_allow_html=True,
    )
with t2:
    st.session_state.suit_design_name = st.text_input(
        "🏷️ Design / Suit Name",
        value=st.session_state.get("suit_design_name") or "Design",
    )


def _thread_len(p):
    """Thread length of one Wilcom file (boring knife excluded)."""
    return sum(
        float(tc.get("length_m", 0.0))
        for tc in p.get("thread_colors", [])
        if not is_boring_tool(str(tc.get("code", "")), str(tc.get("name", "")))
    )


def _new_phase(num, stitches, block=4, sel=None, start=1, end=1):
    return {
        "phase_num": num, "uid": f"p_{num}_{start}", "stops": [],
        "total_stitches": int(stitches), "block_size": block,
        "selected_heads": sel or [1], "start_stop": start, "end_stop": end,
    }


part_keys = list(st.session_state.parts.keys())
to_delete = None

for p_key in part_keys:
    p = st.session_state.parts[p_key]
    dname = p.get("design_name") or "Part"
    st_raw = int(round(p.get("stitches", 0)))
    target_str = f"{dname} {p.get('file_name', '')}"

    # Auto repeat & mode (unless user changed them manually)
    if not p.get("_manual_repeat"):
        auto_rep = extract_repeat_from_text(target_str)
        if abs(auto_rep - float(p.get("repeat", 1.0))) > 0.001:
            p["repeat"] = auto_rep
    if not p.get("_manual_mode"):
        p["mode"] = None
        p.pop("heads", None)

    cfg = compute_part_heads_config(target_str, float(p.get("repeat", 1.0)), machine_heads, base_colors_count, p)
    p["mode"] = cfg["mode"]
    p["repeat"] = cfg["repeat"]
    p["heads"] = cfg["heads"]

    rep = float(cfg["repeat"])
    c_in_rep = max(1, cfg.get("colors_in_rep", 1))
    mode = cfg["mode"]
    if mode in ("head_9", "head_4", "custom") and c_in_rep > 1:
        lot_rep = round(rep * (base_colors_count / float(c_in_rep)), 1)
    else:
        lot_rep = round(rep * base_colors_count, 1)
    part_runs = max(1, int(math.floor(lot_rep * lots_count + 0.5))) if rep > 0 else 0

    file_m = _thread_len(p)
    suit_m = file_m * cfg["dhaaga_mult"]
    width = float(p.get("width_mm") or 0.0)
    btype = cfg.get("badge_type", "standard")
    badge_cls = "chip-amber" if btype == "double" else ("chip-purple" if btype == "multi" else "chip-blue")

    with st.container(border=True):
        pg_num = int(p.get("page_number") or 1)
        pg_lbl = f" (Page {pg_num})" if pg_num > 1 else ""
        chips = [
            f'<span class="chip {badge_cls}">{html.escape(str(cfg.get("badge", "")))}</span>',
            f'<span class="part-name">{html.escape(str(dname))}{pg_lbl}</span>',
            f'<span class="chip">{"📸 Photo" if p.get("is_image") else "📄 Wilcom"}: {st_raw:,} st</span>',
            f'<span class="chip chip-green">🧵 {file_m:,.1f} m</span>',
        ]
        if width > 0:
            if width > DOUBLE_HEAD_WIDTH_THRESHOLD_MM:
                chips.append(f'<span class="chip chip-red">📏 {width:g}mm → Double Head</span>')
            else:
                chips.append(f'<span class="chip">📏 {width:g}mm</span>')
        st.markdown(f'<div class="part-head">{"".join(chips)}</div>', unsafe_allow_html=True)

        # Thread data quality checks
        tot_m = float(p.get("total_thread_m") or 0.0)
        table_m = sum(float(tc.get("length_m", 0.0)) for tc in p.get("thread_colors", []))
        if p.get("is_image") or not p.get("thread_colors"):
            st.warning("⚠️ Yeh photo / scanned file hai — dhaaga andazay (estimate) se hai, 100% accurate nahi. "
                       "Behtar hai Wilcom ki asal PDF upload karein.")
        elif tot_m > 0 and abs(table_m - tot_m) / tot_m > 0.03:
            st.warning(f"⚠️ Wilcom 'Total thread' {tot_m:,.1f} m hai lekin colors ka total {table_m:,.1f} m read hua. "
                       f"PDF check karein.")

        # Photo / scanned: manual stitches + colors
        if p.get("is_image") or st_raw <= 0 or not p.get("thread_colors"):
            i1, i2 = st.columns([1, 1])
            with i1:
                cur_st = max(1, min(5000000, st_raw or 60000))
                new_st = st.number_input("Stitches (1 Repeat)", min_value=1, max_value=5000000,
                                         value=cur_st, step=1000, key=f"img_st_{p_key}")
                if new_st != st_raw:
                    p["stitches"] = new_st
                    p["thread_colors"] = rescale_part_thread_colors(p.get("thread_colors", []), new_st) \
                        if p.get("thread_colors") else update_image_thread_colors(new_st, "2_colors")
                    p["total_thread_m"] = round(sum(tc["length_m"] for tc in p["thread_colors"]), 1)
                    st.rerun()
            with i2:
                presets = {}
                if p.get("is_ocr_detected"):
                    presets["auto_ocr"] = f"Photo se read ({len(p.get('thread_colors', []))} colors)"
                presets.update({
                    "1_color_same": "1 Color (Matching)",
                    "2_colors": "2 Colors (Matching + Tilla)",
                    "3_colors": "3 Colors",
                    "4_colors": "4 Colors",
                    "5_colors": "5 Colors",
                    "6_colors": "6 Colors",
                })
                cur_pre = p.get("color_preset", "auto_ocr" if p.get("is_ocr_detected") else "2_colors")
                pk = list(presets.keys())
                new_pre = st.selectbox("Colors", pk, index=pk.index(cur_pre) if cur_pre in pk else 0,
                                       format_func=lambda x: presets[x], key=f"img_pre_{p_key}")
                if new_pre != cur_pre:
                    p["color_preset"] = new_pre
                    if new_pre != "auto_ocr":
                        p["thread_colors"] = update_image_thread_colors(int(p.get("stitches", 60000)), new_pre)
                    st.rerun()

        cc1, cc2, cc3, cc4 = st.columns([3.5, 1.25, 3.7, 0.55], vertical_alignment="bottom")
        with cc1:
            st.markdown('<span class="mob-hook mob-part-ctrl"></span>', unsafe_allow_html=True)
            opts = get_part_mode_options(
                machine_heads, base_colors_count,
                has_phases=True,
                phase_heads=cfg.get("thread_heads", 0.0) if p.get("phases") else 0.0,
            )
            okeys = list(opts.keys())
            new_mode = st.selectbox(
                "Head Setting",
                options=okeys,
                format_func=lambda k: opts[k],
                index=okeys.index(mode) if mode in okeys else 0,
                key=f"mode_sel_{p_key}",
            )
            if new_mode != mode:
                if new_mode != "multi_phase" and p.get("phases"):
                    p["_backup_phases"] = list(p["phases"])
                    p["phases"] = []
                elif new_mode == "multi_phase" and not p.get("phases"):
                    p["phases"] = p.get("_backup_phases") or [_new_phase(1, st_raw, end=len(p.get("stops_data", [])) or 1)]
                if new_mode in ("half_rep_all", "half_rep_half"):
                    if abs(float(p.get("repeat", 1.0)) - 1.0) < 0.001 and (not p.get("_manual_repeat") or p.get("_mode_set_repeat")):
                        p["repeat"] = 0.5
                        p["_manual_repeat"] = True
                        p["_mode_set_repeat"] = True
                elif mode in ("half_rep_all", "half_rep_half"):
                    if abs(float(p.get("repeat", 1.0)) - 0.5) < 0.001 and (not p.get("_manual_repeat") or p.get("_mode_set_repeat")):
                        p["repeat"] = 1.0
                        p["_manual_repeat"] = True
                        p["_mode_set_repeat"] = True
                p["mode"] = new_mode
                p["_manual_mode"] = True
                st.rerun()
        with cc2:
            new_rep = st.number_input(
                "Repeat", min_value=0.1, max_value=100.0, value=rep, step=0.5,
                format="%.1f" if rep % 1 else "%.0f", key=f"rep_{p_key}",
            )
            if abs(new_rep - rep) > 0.001:
                p["repeat"] = new_rep
                p["_manual_repeat"] = True
                p.pop("_mode_set_repeat", None)
                st.rerun()
        with cc3:
            st.markdown(
                f'<div class="part-stats">'
                f'<div class="part-stats-row">'
                f'<span>🧵 Heads: <span class="mono">{cfg["thread_heads"]:g}/{machine_heads}H</span></span>'
                f'<span>Factor: <span class="mono-amber">×{cfg["dhaaga_mult"]:.3g}</span></span>'
                f'</div>'
                f'<div class="part-stats-row">'
                f'<span>1 Suit: <span class="mono">{suit_m:,.1f} m</span></span>'
                f'<span>⚙️ Repeat: <span class="mono-green">{part_runs}</span> '
                f'<span style="color:var(--text-muted); font-size:0.75rem;">({lot_rep:g}/Lot)</span></span>'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with cc4:
            if st.button("✕", key=f"del_{p_key}", width="stretch", help="Part hatayein"):
                to_delete = p_key

        if mode == "custom":
            cu1, _ = st.columns([2.0, 7.0])
            with cu1:
                ch = st.number_input(
                    "Chalne wale Heads (Custom)", min_value=1, max_value=120,
                    value=int(p.get("heads", machine_heads)), step=1, key=f"ch_{p_key}",
                )
                if ch != int(p.get("heads", machine_heads)):
                    p["heads"] = ch
                    st.rerun()

        # Multi-Phase (4-Head stop working) controls — only when selected
        if p.get("mode") == "multi_phase" and p.get("phases"):
            phases = p["phases"]
            with st.expander(f"🔀 Multi-Phase Stop Working ({len(phases)} Phases Active)", expanded=True):
                st.caption("Har phase ke stitches aur us phase mein chalne wale heads tick karein. "
                           "Dhaaga sirf chalne wale heads ka count hoga.")
                tot_ph = sum(int(ph.get("total_stitches", 0)) for ph in phases)
                if st_raw > 0 and abs(tot_ph - st_raw) > 10:
                    st.warning(f"Phases ke stitches ({tot_ph:,}) file ke stitches ({st_raw:,}) se match nahi karte.")
                ph_del = None
                for idx, ph in enumerate(phases):
                    uid = ph.get("uid") or f"{idx}"
                    ph["uid"] = uid
                    b = int(ph.get("block_size", 4))
                    sel = ph.get("selected_heads") or [1]
                    a1, a2, a3, a4 = st.columns([1.4, 1.2, 2.6, 0.45], vertical_alignment="bottom")
                    with a1:
                        blocks = {4: "4-Head Block", 3: "3-Head Block", 2: "2-Head Block", 1: "Saray Heads"}
                        nb = st.selectbox(
                            f"Phase {idx + 1}", list(blocks.keys()), format_func=lambda x: blocks[x],
                            index=list(blocks.keys()).index(b) if b in blocks else 0,
                            key=f"bs_{p_key}_{uid}",
                        )
                        if nb != b:
                            ph["block_size"] = nb
                            ph["selected_heads"] = [x for x in sel if x <= nb] or [1]
                            st.rerun()
                    with a2:
                        nst = st.number_input(
                            "Stitches", min_value=1, max_value=10000000,
                            value=max(1, int(ph.get("total_stitches", 1))), step=500,
                            key=f"phst_{p_key}_{uid}",
                        )
                        if nst != int(ph.get("total_stitches", 0)):
                            ph["total_stitches"] = nst
                            st.rerun()
                    with a3:
                        if b > 1:
                            hc = st.columns(b)
                            new_sel = []
                            for hi in range(1, b + 1):
                                with hc[hi - 1]:
                                    if st.checkbox(f"H{hi}", value=(hi in sel), key=f"hk_{p_key}_{uid}_{hi}"):
                                        new_sel.append(hi)
                            new_sel = new_sel or [1]
                            if sorted(new_sel) != sorted(sel):
                                ph["selected_heads"] = sorted(new_sel)
                                st.rerun()
                            st.caption(f"⚡ {machine_heads * len(sel) / float(b):g} / {machine_heads} heads chalenge")
                        else:
                            st.caption(f"✅ Saray {machine_heads} heads chalenge")
                    with a4:
                        if len(phases) > 1 and st.button("✕", key=f"delph_{p_key}_{uid}", width="stretch"):
                            ph_del = idx
                if ph_del is not None:
                    phases.pop(ph_del)
                    for n_i, n_ph in enumerate(phases):
                        n_ph["phase_num"] = n_i + 1
                    st.rerun()
                if st.button("➕ Phase Add Karein", key=f"addph_{p_key}"):
                    phases.append(_new_phase(len(phases) + 1, 10000, start=len(phases) + 1, end=len(phases) + 1))
                    phases[-1]["uid"] = f"c_{uuid.uuid4().hex[:8]}"
                    st.rerun()

if to_delete and to_delete in st.session_state.parts:
    st.session_state.deleted_parts.add(to_delete)
    del st.session_state.parts[to_delete]
    st.rerun()

# ═══════════════════════════════════════════════════════════════════════════
# CALCULATION
# ═══════════════════════════════════════════════════════════════════════════
_, _, _, colors_dict = aggregate_suit_parts(
    st.session_state.parts, include_boring=False,
    default_heads=machine_heads, base_colors=base_colors_count,
)
results = calculate_full_production(
    total_suit_stitches=0,
    total_suit_bobbin_m=0.0,
    colors_dict=colors_dict,
    machine_heads=machine_heads,
    base_colors_count=base_colors_count,
    num_pieces=num_pieces,
    lots_count=lots_count,
    cone_capacity_val=cone_capacity_val,
    cone_unit=cone_unit,
    waste_pct=waste_pct,
    parts=st.session_state.parts,
)

cone_rows = sorted(results["cone_rows"], key=lambda r: (-r["Kul Cones (🧵)"], r["Needle"]))
total_cones = results["total_order_cones"]
total_runs = results["total_runs"]
suits_per_shade = num_pieces / float(max(1, base_colors_count))
waste_mult = 1.0 + waste_pct / 100.0
unit_lbl = "m" if cone_unit == "Meters" else "yd"

# ═══════════════════════════════════════════════════════════════════════════
# STEP 4: DHAAGA RESULT (RESPONSIVE KPI GRID + ZERO-SCROLL MOBILE TABLE)
# ═══════════════════════════════════════════════════════════════════════════
st.markdown('<div class="sec-head"><span class="sec-num">4</span><span class="sec-title">Dhaaga Result</span></div>', unsafe_allow_html=True)

st.markdown(
    f'<div class="kpi-grid">'
    f'<div class="kpi-card featured">'
    f'<div class="lbl">🧵 Kul Dhaaga Cones</div>'
    f'<div class="val">{total_cones} Cones</div>'
    f'<div class="sub">Common: <b>{results["total_common_cones"]}</b> &nbsp;|&nbsp; Matching: <b>{results["total_same_cones"]}</b></div>'
    f'</div>'
    f'<div class="kpi-card blue">'
    f'<div class="lbl">📦 Order Quantity</div>'
    f'<div class="val">{num_pieces} Suits</div>'
    f'<div class="sub">{lots_disp:g} Lots • {base_colors_count} Shades</div>'
    f'</div>'
    f'<div class="kpi-card emerald">'
    f'<div class="lbl">⚙️ Machine Repeats</div>'
    f'<div class="val">{total_runs}</div>'
    f'<div class="sub">{machine_heads}H Machine • {len(st.session_state.parts)} Parts</div>'
    f'</div>'
    f'</div>',
    unsafe_allow_html=True,
)

rows_html = []
sum_order_m = 0.0
for r in cone_rows:
    m1 = float(r.get("Exact_1_Suit_m", r["1 Suit (m)"]))
    order_m = float(r.get("Order_Meters", m1 * num_pieces * waste_mult))
    if r["Is_Same"]:
        per_clr = re.search(r'(\d+)\s*Cones', str(r["Per Color Cones"]))
        per_n = per_clr.group(1) if per_clr else "0"
        detail = f'{per_n} cones × {base_colors_count} shades'
        tag = '<span class="tag-same">Matching</span>'
        mob_note = f'Matching • {per_n}/clr • {m1:,.1f}m'
    else:
        detail = f'{num_pieces} suits ek saath'
        tag = '<span class="tag-common">Common</span>'
        mob_note = f'Common • {m1:,.1f}m/suit'
    sum_order_m += order_m
    chk = r.get("Check_Code")
    chk_txt = (
        f' <span class="chip chip-amber">Chk: {html.escape(str(chk))}</span>'
        if chk and str(chk).lower() not in ("none", "nan", "")
        else ""
    )
    code_s = str(r["Code"]).strip()
    desc_s = str(r["Description"]).strip()
    mob_desc = (
        f'{html.escape(desc_s)} • '
        if desc_s and desc_s.lower() != code_s.lower() and desc_s.lower() not in ("cd", "none", "n/a", "-")
        else ""
    )
    order_disp = order_m if cone_unit == "Meters" else order_m / YARDS_TO_METERS
    rows_html.append(
        f'<tr>'
        f'<td style="font-family:\'JetBrains Mono\',monospace; color:var(--text-muted); font-weight:700; white-space:nowrap;">N#{r["Needle"]}</td>'
        f'<td>'
        f'<b style="font-family:\'JetBrains Mono\',monospace;">{html.escape(code_s)}</b>{chk_txt}'
        f'<div class="mob-sub">{mob_desc}{mob_note}</div>'
        f'</td>'
        f'<td class="col-hide-sm"><strong>{html.escape(desc_s)}</strong></td>'
        f'<td class="col-hide-sm">{tag}</td>'
        f'<td class="num col-hide-sm">{m1:,.1f} m</td>'
        f'<td class="num col-hide-sm">{order_disp:,.0f} {unit_lbl}</td>'
        f'<td class="col-hide-sm" style="color:var(--text-sec); font-size:0.83rem;">{detail}</td>'
        f'<td class="num"><span class="cone-pill">{r["Kul Cones (🧵)"]}</span></td>'
        f'</tr>'
    )

if not cone_rows:
    st.info("ℹ️ Is design mein koi embroidery thread color nahi mila (sirf Boring knife detect hua hai).")
else:
    sum_disp = sum_order_m if cone_unit == "Meters" else sum_order_m / YARDS_TO_METERS
    st.markdown(
        '<div class="table-wrap"><table class="dt"><thead><tr>'
        '<th>Sooi</th><th>Code / Shade</th><th class="col-hide-sm">Shade Name</th><th class="col-hide-sm">Qisam</th>'
        '<th class="num col-hide-sm">1 Suit</th><th class="num col-hide-sm">Kul Dhaaga</th><th class="col-hide-sm">Hisaab</th><th class="num">Cones</th>'
        '</tr></thead><tbody>'
        + "".join(rows_html)
        + f'<tr class="total"><td colspan="2">KUL TOTAL</td>'
          f'<td class="col-hide-sm"></td><td class="col-hide-sm"></td><td class="col-hide-sm"></td>'
          f'<td class="num col-hide-sm">{sum_disp:,.0f} {unit_lbl}</td><td class="col-hide-sm"></td>'
          f'<td class="num"><span class="cone-pill">{total_cones}</span></td></tr>'
        + '</tbody></table></div>',
        unsafe_allow_html=True,
    )
    st.caption(
        f"1 Cone = {cone_capacity_val:,.0f} {unit_lbl} • Wastage {waste_pct:g}% • "
        f"Matching: har shade alag ({round(suits_per_shade, 2):g} suits/shade)"
    )

with st.expander("🔍 Hisaab ki Tafseel (Part-by-Part Breakdown)"):
    det_html = []
    for p_key, p in st.session_state.parts.items():
        cfg = p.get("cfg") or {}
        prd = results["part_runs_details"].get(p_key, {})
        f_m = _thread_len(p)
        pg_n = int(p.get("page_number") or 1)
        p_nm = (p.get("design_name") or "Part") + (f" (Page {pg_n})" if pg_n > 1 else "")
        d_mult = float(cfg.get("dhaaga_mult", 1.0))
        det_html.append(
            f'<tr>'
            f'<td><strong>{html.escape(str(p_nm))}</strong></td>'
            f'<td><span class="chip">{html.escape(str(cfg.get("badge", "")))}</span></td>'
            f'<td class="num">{f_m:,.1f} m</td>'
            f'<td class="num">×{d_mult:.4g}</td>'
            f'<td class="num"><b>{f_m * d_mult:,.1f} m</b></td>'
            f'<td class="num">{prd.get("runs", 0)}</td>'
            f'</tr>'
        )
    st.markdown(
        '<div class="table-wrap" style="margin-top:4px; margin-bottom:10px;"><table class="dt"><thead><tr>'
        '<th>Part</th><th>Setting</th><th class="num">File Dhaaga</th>'
        '<th class="num">Dhaaga ×</th><th class="num">1 Suit Dhaaga</th><th class="num">Machine Repeats</th>'
        '</tr></thead><tbody>' + "".join(det_html) + '</tbody></table></div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        "- **1 Suit Dhaaga** = Wilcom file ka dhaaga × Dhaaga multiplier (repeat aur chalne wale heads ke hisaab se)\n"
        "- **Common color cones** = `1 Suit × Kul Suits × Wastage ÷ Cone size` (upar round)\n"
        "- **Matching color cones** = `1 Suit × Har shade ke suits × Wastage ÷ Cone size` (upar round) × Shades"
    )

# ═══════════════════════════════════════════════════════════════════════════
# STEP 5: SHORT WHATSAPP DHAAGA ORDER (1-CLICK COPY + DIRECT SEND)
# ═══════════════════════════════════════════════════════════════════════════
design_name = (st.session_state.get("suit_design_name") or "Design").strip()
lot_lbl = "1 Lot" if abs(lots_disp - 1.0) < 0.001 else f"{lots_disp:g} Lots"
wa_lines = [f"*{design_name}* — {num_pieces} Suits ({lot_lbl})", ""]
for r in cone_rows:
    code = str(r["Code"]).strip()
    desc_clean = re.sub(r'\(Check:[^)]+\)', '', str(r["Description"])).strip()
    if not desc_clean or desc_clean.lower() in (code.lower(), "cd", "none", "n/a", "-"):
        label = code
    elif code.lower() in desc_clean.lower():
        label = desc_clean
    else:
        label = f"{code} {desc_clean}"
    chk = r.get("Check_Code")
    chk_s = f" (Chk {chk})" if chk and str(chk).lower() not in ("none", "nan", "") else ""
    if r["Is_Same"]:
        per_clr = re.search(r'(\d+)\s*Cones', str(r["Per Color Cones"]))
        per_s = f" ({per_clr.group(1)}/clr)" if per_clr else ""
        wa_lines.append(f"• {label}{chk_s}: *{r['Kul Cones (🧵)']}*{per_s}")
    else:
        wa_lines.append(f"• {label}{chk_s}: *{r['Kul Cones (🧵)']}*")
wa_lines.append("")
wa_lines.append(f"*Total: {total_cones} Cones* | *Repeats: {total_runs}*")
wa = "\n".join(wa_lines)

st.markdown('<div class="sec-head"><span class="sec-num">5</span><span class="sec-title">WhatsApp Dhaaga Order</span></div>', unsafe_allow_html=True)

wa_url = f"https://wa.me/?text={urllib.parse.quote(wa)}"
wa_json = json.dumps(wa).replace("</", "<\\/")
wa_html_esc = html.escape(wa)
wa_bg = "#111827" if is_dark else "#ffffff"
wa_box_bg = "#1a2436" if is_dark else "#f8fafc"
wa_border = "#25334a" if is_dark else "#e2e8f0"
wa_text = "#f8fafc" if is_dark else "#0f172a"
wa_copy_bg = "#1e293b" if is_dark else "#0f172a"
wa_copy_hover = "#334155" if is_dark else "#1e293b"
comp_height = min(520, max(195, 130 + len(wa_lines) * 26))

wa_card_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <style>
      * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }}
      body {{ background: transparent; padding: 2px; }}
      .card {{
        background: {wa_bg}; border: 1px solid {wa_border};
        border-radius: 14px; padding: 14px;
      }}
      .msg {{
        background: {wa_box_bg}; border: 1px solid {wa_border};
        border-radius: 10px; padding: 12px 14px;
        color: {wa_text}; white-space: pre-wrap; word-break: break-word;
        font-family: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
        font-size: 13.5px; line-height: 1.55; margin-bottom: 12px;
        max-height: 390px; overflow-y: auto;
      }}
      .actions {{
        display: grid; grid-template-columns: 1fr 1fr; gap: 10px;
      }}
      .btn {{
        display: flex; align-items: center; justify-content: center; gap: 7px;
        min-height: 48px; padding: 10px 14px; border-radius: 11px;
        font-size: 15px; font-weight: 800; border: none; cursor: pointer;
        text-decoration: none; transition: transform 0.14s ease, opacity 0.14s ease;
        -webkit-tap-highlight-color: transparent;
      }}
      .btn:active {{ transform: scale(0.97); }}
      .btn-copy {{
        background: {wa_copy_bg}; color: #ffffff;
        box-shadow: 0 4px 12px rgba(15, 23, 42, 0.22);
      }}
      .btn-copy:hover {{ background: {wa_copy_hover}; }}
      .btn-copy.done {{ background: #059669; }}
      .btn-wa {{
        background: linear-gradient(135deg, #16a34a 0%, #15803d 100%);
        color: #ffffff;
        box-shadow: 0 4px 14px rgba(22, 163, 74, 0.30);
      }}
      .btn-wa:hover {{ opacity: 0.94; }}
    </style>
    </head>
    <body>
      <div class="card">
        <div class="msg">{wa_html_esc}</div>
        <div class="actions">
          <button id="copyBtn" class="btn btn-copy" type="button" onclick="copyOrder()">📋 1-Click Copy</button>
          <a class="btn btn-wa" href="{wa_url}" target="_blank" rel="noopener noreferrer">📲 WhatsApp Send</a>
        </div>
      </div>
      <script>
        const orderText = {wa_json};
        function showCopied() {{
          const btn = document.getElementById('copyBtn');
          btn.textContent = '✅ Copied!';
          btn.classList.add('done');
          setTimeout(() => {{
            btn.textContent = '📋 1-Click Copy';
            btn.classList.remove('done');
          }}, 2000);
        }}
        function fallbackCopy(txt) {{
          const ta = document.createElement('textarea');
          ta.value = txt;
          ta.setAttribute('readonly', '');
          ta.style.position = 'fixed';
          ta.style.top = '-9999px';
          document.body.appendChild(ta);
          ta.focus();
          ta.select();
          ta.setSelectionRange(0, txt.length);
          let ok = false;
          try {{ ok = document.execCommand('copy'); }} catch (e) {{}}
          document.body.removeChild(ta);
          if (ok) showCopied();
        }}
        function copyOrder() {{
          if (navigator.clipboard && window.isSecureContext) {{
            navigator.clipboard.writeText(orderText).then(showCopied).catch(() => fallbackCopy(orderText));
          }} else {{
            fallbackCopy(orderText);
          }}
        }}
      </script>
    </body>
    </html>
    """
if hasattr(st, "iframe"):
    st.iframe(wa_card_html, height=comp_height)
else:
    components.html(wa_card_html, height=comp_height, scrolling=False)
