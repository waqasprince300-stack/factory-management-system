"""
Threadworks — Dhaaga (Thread) Calculator
Simple, fast & 100% accurate thread/cone calculator for embroidery factories.
"""

import hashlib
import html
import math
import re
import urllib.parse
import uuid
import importlib

import pandas as pd
import streamlit as st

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
    padding: 18px 24px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    box-shadow: var(--shadow);
    margin-bottom: 14px;
}}
.hero-left {{ display: flex; align-items: center; gap: 14px; }}
.hero-icon {{
    width: 48px; height: 48px; border-radius: 13px;
    background: linear-gradient(135deg, #f59e0b 0%, #ea580c 100%);
    display: flex; align-items: center; justify-content: center;
    font-size: 1.55rem; box-shadow: 0 6px 16px rgba(245, 158, 11, 0.35);
    flex-shrink: 0;
}}
.hero-title {{
    font-size: 1.38rem; font-weight: 800; color: #ffffff !important;
    letter-spacing: -0.02em; line-height: 1.15;
}}
.hero-sub {{
    font-size: 0.84rem; color: #cbd5e1 !important; margin-top: 3px; font-weight: 500;
}}
.hero-pill {{
    background: rgba(245, 158, 11, 0.16);
    border: 1px solid rgba(245, 158, 11, 0.42);
    color: #fbbf24 !important;
    font-size: 0.74rem; font-weight: 800; letter-spacing: 0.04em;
    text-transform: uppercase; padding: 5px 12px; border-radius: 999px;
    white-space: nowrap;
}}

/* Section Headings */
.sec-head {{
    display: flex; align-items: center; gap: 10px;
    margin: 18px 0 10px 0;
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

/* Streamlit Input & Widget Polish */
label, [data-testid="stWidgetLabel"] p {{
    color: var(--text-sec) !important;
    font-size: 0.80rem !important;
    font-weight: 700 !important;
}}
[data-testid="stNumberInput"] input,
[data-testid="stTextInput"] input,
[data-testid="stTextArea"] textarea {{
    background-color: var(--input-bg) !important;
    color: var(--text) !important;
    border: 1.5px solid var(--border-strong) !important;
    border-radius: 10px !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-weight: 600 !important;
}}
[data-testid="stNumberInput"] input:focus,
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
[data-testid="stVerticalBlockBorderWrapper"] {{
    background: var(--bg-surface) !important;
    border: 1px solid var(--border) !important;
    border-radius: 14px !important;
    box-shadow: var(--shadow-sm) !important;
    padding: 4px 6px !important;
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
    t_btn_lbl = "☀️ Light Mode" if is_dark else "🌙 Dark Mode"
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
# STEP 2: ORDER & MACHINE SETTINGS (SINGLE CLEAN ROW)
# ═══════════════════════════════════════════════════════════════════════════
st.markdown('<div class="sec-head"><span class="sec-num">2</span><span class="sec-title">Machine &amp; Order Settings</span></div>', unsafe_allow_html=True)
with st.container(border=True):
    s1, s2, s3, s4, s5, s6 = st.columns([1.05, 1.05, 2.25, 1.0, 1.15, 0.95])

    with s1:
        machine_heads = st.number_input(
            "Machine Heads", min_value=1, max_value=120,
            value=int(st.session_state.saved_heads), step=1,
        )
        if machine_heads != st.session_state.saved_heads:
            st.session_state.saved_heads = machine_heads
            st.session_state._user_set_heads = True
            st.query_params["heads"] = str(machine_heads)
            st.rerun()

    with s2:
        base_colors_count = st.number_input(
            "Base Shades", min_value=1, max_value=30,
            value=int(st.session_state.saved_shades), step=1,
        )
        if base_colors_count != st.session_state.saved_shades:
            st.session_state.saved_shades = base_colors_count
            st.query_params["shades"] = str(base_colors_count)

    pieces_per_lot = machine_heads * base_colors_count

    with s3:
        q1, q2 = st.columns([1.0, 1.25])
        with q1:
            lots_mode = st.radio("Order Unit", ["Lots", "Suits"], index=0, horizontal=True)
        with q2:
            if lots_mode == "Lots":
                lots_count = st.number_input(
                    "Kul Lots", min_value=0.5, max_value=50.0,
                    value=max(0.5, min(50.0, float(st.session_state.saved_lots))), step=0.5,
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

    with s4:
        cone_unit = st.selectbox("Cone Unit", ["Meters", "Yards"], index=0)
    with s5:
        default_cap = DEFAULT_CONE_CAPACITY_METERS if cone_unit == "Meters" else DEFAULT_CONE_CAPACITY_YARDS
        cone_capacity_val = st.number_input(
            f"1 Cone ({'m' if cone_unit == 'Meters' else 'yd'})",
            min_value=100.0, max_value=50000.0,
            value=float(default_cap), step=100.0,
        )
    with s6:
        waste_pct = st.number_input(
            "Wastage %", min_value=0.0, max_value=30.0,
            value=float(st.session_state.saved_waste), step=1.0, format="%.1f",
        )
        if waste_pct != st.session_state.saved_waste:
            st.session_state.saved_waste = waste_pct
            st.query_params["waste"] = f"{waste_pct:.1f}"

st.markdown(
    f'<div class="order-strip">'
    f'<span>📦 Order: <b>{num_pieces} Suits</b> ({lots_disp:g} Lots)</span>'
    f'<span class="strip-dot">•</span>'
    f'<span>🏭 1 Lot: <b>{pieces_per_lot} Suits</b> ({machine_heads}H × {base_colors_count} Shades)</span>'
    f'<span class="strip-dot">•</span>'
    f'<span>🎨 Har Shade: <b>{round(num_pieces / float(base_colors_count), 2):g} Suits</b></span>'
    f'<span class="strip-dot">•</span>'
    f'<span>🧵 Cone: <b>{cone_capacity_val:,.0f} {"m" if cone_unit == "Meters" else "yd"}</b> (Wastage {waste_pct:g}%)</span>'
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

        cc1, cc2, cc3, cc4 = st.columns([3.6, 1.0, 3.9, 0.55], vertical_alignment="bottom")
        with cc1:
            opts = get_part_mode_options(
                machine_heads, base_colors_count,
                has_phases=True,
                phase_heads=cfg.get("thread_heads", 0.0) if p.get("phases") else 0.0,
            )
            okeys = list(opts.keys())
            sel_label = st.selectbox(
                "Head Setting", [opts[k] for k in okeys],
                index=okeys.index(mode) if mode in okeys else 0,
                key=f"mode_sel_{p_key}",
            )
            new_mode = okeys[[opts[k] for k in okeys].index(sel_label)]
            if new_mode != mode:
                if new_mode != "multi_phase" and p.get("phases"):
                    p["_backup_phases"] = list(p["phases"])
                    p["phases"] = []
                elif new_mode == "multi_phase" and not p.get("phases"):
                    p["phases"] = p.get("_backup_phases") or [_new_phase(1, st_raw, end=len(p.get("stops_data", [])) or 1)]
                if new_mode in ("half_rep_all", "half_rep_half"):
                    if abs(float(p.get("repeat", 1.0)) - 1.0) < 0.001:
                        p["repeat"] = 0.5
                        p["_manual_repeat"] = True
                elif mode in ("half_rep_all", "half_rep_half"):
                    if abs(float(p.get("repeat", 1.0)) - 0.5) < 0.001:
                        p["repeat"] = 1.0
                        p["_manual_repeat"] = True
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
                st.rerun()
        with cc3:
            if mode == "custom":
                ch = st.number_input(
                    "Chalne wale Heads", min_value=1, max_value=120,
                    value=int(p.get("heads", machine_heads)), step=1, key=f"ch_{p_key}",
                )
                if ch != int(p.get("heads", machine_heads)):
                    p["heads"] = ch
                    st.rerun()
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
# STEP 4: DHAAGA RESULT (KPI CARDS + MODERN TABLE)
# ═══════════════════════════════════════════════════════════════════════════
st.markdown('<div class="sec-head"><span class="sec-num">4</span><span class="sec-title">Dhaaga Result</span></div>', unsafe_allow_html=True)

r1, r2, r3 = st.columns([1.35, 1.0, 1.0], gap="medium")
with r1:
    st.markdown(
        f'<div class="kpi-card featured">'
        f'<div class="lbl">🧵 Kul Dhaaga Cones</div>'
        f'<div class="val">{total_cones} Cones</div>'
        f'<div class="sub">Common: <b>{results["total_common_cones"]}</b> &nbsp;|&nbsp; Matching: <b>{results["total_same_cones"]}</b></div>'
        f'</div>',
        unsafe_allow_html=True,
    )
with r2:
    st.markdown(
        f'<div class="kpi-card blue">'
        f'<div class="lbl">📦 Order Quantity</div>'
        f'<div class="val">{num_pieces} Suits</div>'
        f'<div class="sub">{lots_disp:g} Lots &nbsp;•&nbsp; {base_colors_count} Shades ({round(suits_per_shade, 2):g}/shade)</div>'
        f'</div>',
        unsafe_allow_html=True,
    )
with r3:
    st.markdown(
        f'<div class="kpi-card emerald">'
        f'<div class="lbl">⚙️ Machine Repeats</div>'
        f'<div class="val">{total_runs}</div>'
        f'<div class="sub">{machine_heads} Heads Machine &nbsp;•&nbsp; {len(st.session_state.parts)} Parts</div>'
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
        detail = f'{per_clr.group(1) if per_clr else 0} cones × {base_colors_count} shades'
        tag = '<span class="tag-same">Matching</span>'
    else:
        detail = f'{num_pieces} suits ek saath'
        tag = '<span class="tag-common">Common</span>'
    sum_order_m += order_m
    chk = r.get("Check_Code")
    chk_txt = (
        f' <span class="chip chip-amber">Check: {html.escape(str(chk))}</span>'
        if chk and str(chk).lower() not in ("none", "nan", "")
        else ""
    )
    order_disp = order_m if cone_unit == "Meters" else order_m / YARDS_TO_METERS
    rows_html.append(
        f'<tr>'
        f'<td style="font-family:\'JetBrains Mono\',monospace; color:var(--text-muted); font-weight:700;">N#{r["Needle"]}</td>'
        f'<td><b style="font-family:\'JetBrains Mono\',monospace;">{html.escape(str(r["Code"]))}</b>{chk_txt}</td>'
        f'<td><strong>{html.escape(str(r["Description"]))}</strong></td>'
        f'<td>{tag}</td>'
        f'<td class="num">{m1:,.1f} m</td>'
        f'<td class="num">{order_disp:,.0f} {unit_lbl}</td>'
        f'<td style="color:var(--text-sec); font-size:0.83rem;">{detail}</td>'
        f'<td class="num"><span class="cone-pill">{r["Kul Cones (🧵)"]}</span></td>'
        f'</tr>'
    )

sum_disp = sum_order_m if cone_unit == "Meters" else sum_order_m / YARDS_TO_METERS
st.markdown(
    '<div class="table-wrap"><table class="dt"><thead><tr>'
    '<th>Sooi</th><th>Code</th><th>Shade Name</th><th>Qisam</th>'
    '<th class="num">1 Suit</th><th class="num">Kul Dhaaga</th><th>Hisaab</th><th class="num">Cones</th>'
    '</tr></thead><tbody>'
    + "".join(rows_html)
    + f'<tr class="total"><td colspan="5">KUL DHAAGA TOTAL</td>'
      f'<td class="num">{sum_disp:,.0f} {unit_lbl}</td><td></td>'
      f'<td class="num"><span class="cone-pill">{total_cones}</span></td></tr>'
    + '</tbody></table></div>',
    unsafe_allow_html=True,
)
st.caption(
    f"1 Cone = {cone_capacity_val:,.0f} {unit_lbl} • Wastage {waste_pct:g}% • "
    f"Matching dhaaga har shade ka alag ({round(suits_per_shade, 2):g} suits/shade) • "
    f"Boring / knife needles dhaaga mein shamil nahi"
)

with st.expander("🔍 Hisaab ki Tafseel (Part-by-Part Breakdown)"):
    det_rows = []
    for p_key, p in st.session_state.parts.items():
        cfg = p.get("cfg") or {}
        prd = results["part_runs_details"].get(p_key, {})
        f_m = _thread_len(p)
        pg_n = int(p.get("page_number") or 1)
        p_nm = p.get("design_name", "Part") + (f" (Page {pg_n})" if pg_n > 1 else "")
        det_rows.append({
            "Part": p_nm,
            "Setting": cfg.get("badge", ""),
            "File Dhaaga (m)": round(f_m, 1),
            "Dhaaga ×": round(float(cfg.get("dhaaga_mult", 1.0)), 4),
            "1 Suit Dhaaga (m)": round(f_m * float(cfg.get("dhaaga_mult", 1.0)), 1),
            "Machine Repeats": prd.get("runs", 0),
        })
    st.dataframe(pd.DataFrame(det_rows), width="stretch", hide_index=True)
    st.markdown(
        "- **1 Suit Dhaaga** = Wilcom file ka dhaaga × Dhaaga multiplier (repeat aur chalne wale heads ke hisaab se)\n"
        "- **Common color cones** = `1 Suit × Kul Suits × Wastage ÷ Cone size` (upar round)\n"
        "- **Matching color cones** = `1 Suit × Har shade ke suits × Wastage ÷ Cone size` (upar round) × Shades"
    )

# ═══════════════════════════════════════════════════════════════════════════
# STEP 5: WHATSAPP DHAAGA ORDER
# ═══════════════════════════════════════════════════════════════════════════
design_name = (st.session_state.get("suit_design_name") or "Design").strip()
wa = f"🧵 *DHAAGA ORDER — {design_name}*\n"
wa += f"Order: *{num_pieces} Suits* ({lots_disp:g} Lots) | {machine_heads} Heads | {base_colors_count} Shades\n\n"
for r in cone_rows:
    code = str(r["Code"]).strip()
    desc = str(r["Description"]).strip()
    label = code if (not desc or desc.lower() == code.lower()) else (desc if code.lower() in desc.lower() else f"{code} ({desc})")
    chk = r.get("Check_Code")
    chk_s = f" (Check: {chk})" if chk and str(chk).lower() not in ("none", "nan", "") else ""
    if r["Is_Same"]:
        per_clr = re.search(r'(\d+)\s*Cones', str(r["Per Color Cones"]))
        per_s = f" ({per_clr.group(1)}/shade)" if per_clr else ""
        wa += f"• *{label}:* {r['Kul Cones (🧵)']} Cones{per_s}{chk_s}\n"
    else:
        wa += f"• *{label}:* {r['Kul Cones (🧵)']} Cones{chk_s}\n"
wa += f"\n*Kul Dhaaga: {total_cones} Cones*\n*Machine Repeats: {total_runs}*"

st.markdown('<div class="sec-head"><span class="sec-num">5</span><span class="sec-title">WhatsApp Dhaaga Order</span></div>', unsafe_allow_html=True)
with st.container(border=True):
    w1, w2 = st.columns([3.0, 1.2], vertical_alignment="top")
    with w1:
        st.code(wa, language=None)
    with w2:
        st.markdown(
            f'<a class="wa-btn" href="https://api.whatsapp.com/send?text={urllib.parse.quote(wa)}" '
            f'target="_blank">📲 WhatsApp par Bhejein</a>'
            f'<div class="wa-tip">💡 <b>1-Click Copy:</b> Left box ke top-right copy icon se poora dhaaga order ek click mein copy karke WhatsApp Web ya group mein paste kar sakte hain.</div>',
            unsafe_allow_html=True,
        )
