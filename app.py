"""
Threadworks — Embroidery Factory Production & Costing ERP
Separate Systems for:
1. Dhaaga (Thread / Cones) Calculation
2. Stitch & 1 Piece Rate Calculation (per 1,000 stitches)
Complete Roman Urdu Interface for Pakistani Embroidery Factory Operations.
"""

import hashlib
import html
import math
import re
import urllib.parse
import pandas as pd
import streamlit as st
import importlib

# Reload core modules so updates in core/ are always fresh without restarting server
import core.config
import core.security
import core.parser
import core.calculator
import core.pdf_report

importlib.reload(core.config)
importlib.reload(core.security)
importlib.reload(core.parser)
importlib.reload(core.calculator)
importlib.reload(core.pdf_report)

from core.config import (
    DEFAULT_MACHINE_HEADS,
    DEFAULT_BASE_COLORS,
    DEFAULT_WASTAGE_PCT,
    DEFAULT_CONE_CAPACITY_METERS,
    DEFAULT_CONE_CAPACITY_YARDS,
    DEFAULT_STITCH_RATE,
    DEFAULT_CONE_PRICE,
    DEFAULT_MACHINE_RPM,
    DEFAULT_SHIFT_HOURS,
    METERS_TO_YARDS,
    DOUBLE_HEAD_WIDTH_THRESHOLD_MM,
    DEFAULT_HEAD_PITCH_MM,
    DEFAULT_FRAME_MARGIN_METERS,
    DEFAULT_BUKRAM_ROLL_METERS,
    DEFAULT_BUKRAM_ROLL_PRICE,
    DEFAULT_BOBBIN_GRAMS_PER_MILLION_STITCHES,
    DEFAULT_REAL_RPM,
    DEFAULT_COLOR_CHANGE_SECONDS,
    DEFAULT_FRAME_CHANGE_MINUTES,
    DEFAULT_BOBBIN_CONE_PRICE,
    DEFAULT_BOBBIN_RATE_PER_METER
)
from core.security import validate_uploaded_file
from core.parser import parse_wilcom_pdf, parse_image_part, update_image_thread_colors, rescale_part_thread_colors, extract_repeat_from_text, extract_dual_shade
from core.pdf_report import generate_job_card_pdf
from core.calculator import (
    aggregate_suit_parts,
    calculate_full_production,
    compute_part_heads_config,
    get_part_mode_options,
    is_same_color
)

# ═══════════════════════════════════════════════════════════════════════════
# PAGE CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════
st.set_page_config(
    page_title="Threadworks • Factory Embroidery Calculator",
    page_icon="🧵",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# ═══════════════════════════════════════════════════════════════════════════
# SESSION STATE & THEME PERSISTENCE
# ═══════════════════════════════════════════════════════════════════════════
url_theme = st.query_params.get("theme", "").strip().lower()
persisted_theme = "Dark" if url_theme == "dark" else "Light"

if "theme_mode" not in st.session_state:
    st.session_state.theme_mode = persisted_theme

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

if "saved_heads" not in st.session_state:
    st.session_state.saved_heads = _safe_int_param("heads", DEFAULT_MACHINE_HEADS, 1, 120)

if "saved_lots" not in st.session_state:
    st.session_state.saved_lots = _safe_float_param("lots", 1.0, 0.5, 50.0)

if "saved_shades" not in st.session_state:
    st.session_state.saved_shades = _safe_int_param("shades", DEFAULT_BASE_COLORS, 1, 30)

if "saved_waste" not in st.session_state:
    st.session_state.saved_waste = _safe_float_param("waste", 0.0, 0.0, 30.0)

if "saved_rate" not in st.session_state:
    st.session_state.saved_rate = _safe_float_param("rate", DEFAULT_STITCH_RATE, 0.05, 10.0)

if "saved_speed" not in st.session_state:
    st.session_state.saved_speed = _safe_int_param("speed", DEFAULT_REAL_RPM, 200, 1500)

if "suit_design_name" not in st.session_state:
    st.session_state.suit_design_name = ""

if "parts" not in st.session_state:
    st.session_state.parts = {}

if "uploader_key" not in st.session_state:
    st.session_state.uploader_key = 0

if "deleted_parts" not in st.session_state:
    st.session_state.deleted_parts = set()

if "app_mode" not in st.session_state:
    st.session_state.app_mode = "quick"

if "bobbin_cone_cap" not in st.session_state:
    st.session_state.bobbin_cone_cap = 10000.0

if "bobbin_color" not in st.session_state:
    st.session_state.bobbin_color = "White (Sufaid)"


is_dark = (st.session_state.theme_mode == "Dark")

# ═══════════════════════════════════════════════════════════════════════════
# MODERN DESIGN SYSTEM (VANILLA CSS)
# ═══════════════════════════════════════════════════════════════════════════
if is_dark:
    theme_css_vars = """
    :root {
        --primary-color: #f59e0b;
        --background-color: #0b0f19;
        --secondary-background-color: #111827;
        --text-color: #f8fafc;
        --bg-main: #0b0f19;
        --bg-surface: #111827;
        --bg-surface-elevated: #1e293b;
        --bg-surface-subtle: #162032;
        --border-main: #27354f;
        --border-focus: #f59e0b;
        --border-subtle: #1e293b;
        --text-primary: #f8fafc;
        --text-secondary: #cbd5e1;
        --text-muted: #94a3b8;
        --label-color: #f1f5f9;
        --input-bg: #0f172a;
        --input-border: #334155;
        --btn-bg: #1e293b;
        --btn-border: #384860;
        --btn-text: #f8fafc;
        --btn-hover-bg: #2d3b55;
        --btn-hover-border: #f59e0b;
        --btn-hover-text: #ffffff;
        --table-header-bg: #162032;
        --table-row-hover: #1e293b;
        --table-cell-border: #1e293b;
        --tab-active-bg: rgba(245, 158, 11, 0.12);
        --accent-amber: #f59e0b;
        --accent-slate: #94a3b8;
        --accent-steel: #38bdf8;
        --accent-green: #10b981;
        --card-shadow: 0 4px 14px rgba(0, 0, 0, 0.45);
        --card-hover-shadow: 0 8px 24px rgba(245, 158, 11, 0.18);
        --del-btn-bg: rgba(239, 68, 68, 0.15);
        --del-btn-border: rgba(239, 68, 68, 0.45);
        --del-btn-text: #f87171;
        --del-btn-hover-bg: rgba(239, 68, 68, 0.35);
        --del-btn-hover-border: #ef4444;
        --del-btn-hover-text: #ffffff;
                                                    }
    """
else:
    theme_css_vars = """
    :root {
        --primary-color: #d97706;
        --background-color: #f8fafc;
        --secondary-background-color: #ffffff;
        --text-color: #0f172a;
        --bg-main: #f8fafc;
        --bg-surface: #ffffff;
        --bg-surface-elevated: #f1f5f9;
        --bg-surface-subtle: #f8fafc;
        --border-main: #cbd5e1;
        --border-focus: #d97706;
        --border-subtle: #e2e8f0;
        --text-primary: #0f172a;
        --text-secondary: #334155;
        --text-muted: #64748b;
        --label-color: #0f172a;
        --input-bg: #ffffff;
        --input-border: #94a3b8;
        --btn-bg: #ffffff;
        --btn-border: #cbd5e1;
        --btn-text: #0f172a;
        --btn-hover-bg: #f8fafc;
        --btn-hover-border: #d97706;
        --btn-hover-text: #d97706;
        --table-header-bg: #f1f5f9;
        --table-row-hover: #f8fafc;
        --table-cell-border: #e2e8f0;
        --tab-active-bg: #fef3c7;
        --accent-amber: #d97706;
        --accent-slate: #64748b;
        --accent-steel: #0284c7;
        --accent-green: #059669;
        --card-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
        --card-hover-shadow: 0 8px 20px rgba(217, 119, 6, 0.12);
        --del-btn-bg: #fee2e2;
        --del-btn-border: #fca5a5;
        --del-btn-text: #b91c1c;
        --del-btn-hover-bg: #fecaca;
        --del-btn-hover-border: #dc2626;
        --del-btn-hover-text: #991b1b;
                                                    }
    """

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;600;700;800&display=swap');

{theme_css_vars}

*, *::before, *::after {{
    -webkit-font-smoothing: antialiased !important;
    -moz-osx-font-smoothing: grayscale !important;
    text-rendering: optimizeLegibility !important;
}}

html, body, [class*="css"], .stApp, [data-testid="stAppViewContainer"] {{
    background-color: var(--bg-main) !important;
    color: var(--text-primary) !important;
    font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif !important;
    letter-spacing: -0.01em;
}}

/* Header Banner */
.brand-header {{
    background: var(--bg-surface);
    border: 1px solid var(--border-main);
    border-radius: 12px;
    padding: 12px 18px;
    margin-bottom: 12px;
    box-shadow: var(--card-shadow);
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 10px;
}}
.brand-title-box {{
    display: flex;
    align-items: center;
    gap: 12px;
}}
.brand-logo-icon {{
    font-size: 1.8rem;
    background: linear-gradient(135deg, rgba(245, 158, 11, 0.2), rgba(192, 132, 252, 0.2));
    border: 1px solid var(--border-main);
    border-radius: 10px;
    padding: 4px 10px;
}}
.brand-main-text {{
    font-size: 1.25rem;
    font-weight: 800;
    color: var(--text-primary);
    line-height: 1.2;
}}
.brand-sub-text {{
    font-size: 0.82rem;
    color: var(--text-secondary);
    font-weight: 500;
    margin-top: 2px;
}}
.brand-pill {{
    background: var(--bg-surface-elevated);
    border: 1px solid var(--border-main);
    border-radius: 20px;
    padding: 4px 12px;
    font-size: 0.78rem;
    font-weight: 700;
    color: var(--text-secondary);
    display: inline-flex;
    align-items: center;
    gap: 6px;
}}
.brand-pill strong {{
    color: var(--text-primary);
}}

/* Top Settings Card */
.settings-panel {{
    background: var(--bg-surface);
    border: 1px solid var(--border-main);
    border-radius: 12px;
    padding: 14px 16px;
    margin-bottom: 12px;
    box-shadow: var(--card-shadow);
}}
.panel-title {{
    font-size: 0.82rem;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--accent-amber);
    margin-bottom: 10px;
    display: flex;
    align-items: center;
    gap: 6px;
}}

/* KPI Metric Cards Grid */
.kpi-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
    gap: 10px;
    margin-bottom: 14px;
}}
.kpi-card {{
    background: var(--bg-surface);
    border: 1px solid var(--border-main);
    border-radius: 9px;
    padding: 12px 14px;
    box-shadow: var(--card-shadow);
    transition: all 0.15s ease;
    position: relative;
    overflow: hidden;
    border-top: 3px solid var(--border-main);
}}
.kpi-card:hover {{
    border-color: var(--accent-amber);
    box-shadow: var(--card-hover-shadow);
    transform: translateY(-1px);
}}
.kpi-card.featured {{
    border-top: 3px solid var(--accent-amber);
    background: var(--bg-surface-elevated);
}}
.kpi-label {{
    font-size: 0.72rem;
    font-weight: 800;
    color: var(--text-muted);
    text-transform: uppercase;
    letter-spacing: 0.05em;
    margin-bottom: 4px;
}}
.kpi-value {{
    font-family: 'JetBrains Mono', monospace;
    font-size: 1.45rem;
    font-weight: 900;
    line-height: 1.15;
    margin-bottom: 3px;
    color: var(--text-primary);
}}
.kpi-subtext {{
    font-size: 0.74rem;
    color: var(--text-secondary);
    font-weight: 600;
}}

@media (max-width: 768px) {{
    .kpi-grid {{
        grid-template-columns: repeat(2, 1fr) !important;
        gap: 8px !important;
    }}
    .kpi-card {{
        padding: 10px 12px !important;
    }}
    .kpi-value {{
        font-size: 1.25rem !important;
    }}
    .kpi-subtext {{
        font-size: 0.72rem !important;
    }}
    .brand-header {{
        padding: 10px 12px !important;
    }}
    .brand-main-text {{
        font-size: 1.05rem !important;
    }}
    .brand-pill {{
        padding: 3px 8px !important;
        font-size: 0.72rem !important;
    }}
    .part-card {{
        padding: 10px 12px !important;
    }}
}}
@media (max-width: 480px) {{
    .kpi-grid {{
        grid-template-columns: 1fr !important;
    }}
}}

/* Part Cut-Sheet Card */
.part-card {{
    background: var(--bg-surface);
    border: 1px solid var(--border-main);
    border-radius: 9px;
    padding: 12px 14px;
    margin-bottom: 10px;
    box-shadow: var(--card-shadow);
    transition: border-color 0.2s ease;
}}
.part-card:hover {{
    border-color: var(--border-focus);
}}

/* Clean Badges */
.badge-tag {{
    display: inline-block;
    padding: 2px 7px;
    border-radius: 5px;
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.02em;
}}
.badge-tag.standard {{
    background: rgba(148, 163, 184, 0.15);
    border: 1px solid rgba(148, 163, 184, 0.35);
    color: var(--text-primary);
}}
.badge-tag.double {{
    background: rgba(245, 158, 11, 0.15);
    border: 1px solid rgba(245, 158, 11, 0.45);
    color: var(--accent-amber);
}}
.badge-tag.multi {{
    background: rgba(148, 163, 184, 0.15);
    border: 1px solid rgba(148, 163, 184, 0.35);
    color: var(--text-secondary);
}}
.badge-tag.same {{
    background: rgba(245, 158, 11, 0.15);
    border: 1px solid rgba(245, 158, 11, 0.45);
    color: var(--accent-amber);
}}

/* Custom Table Styling */
.table-container {{
    border: 1px solid var(--border-main);
    border-radius: 10px;
    overflow-x: auto;
    background: var(--bg-surface);
    margin-bottom: 12px;
}}
.modern-table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 0.82rem;
    text-align: left;
}}
.modern-table th {{
    background: var(--table-header-bg) !important;
    color: var(--accent-amber) !important;
    font-weight: 800 !important;
    text-transform: uppercase !important;
    font-size: 0.76rem !important;
    letter-spacing: 0.04em !important;
    padding: 11px 12px !important;
    border-bottom: 1.5px solid var(--border-main) !important;
}}
.modern-table td {{
    padding: 9px 12px;
    border-bottom: 1px solid var(--table-cell-border);
    color: var(--text-primary);
}}
.modern-table tr:hover {{
    background: var(--table-row-hover);
}}

/* Streamlit Widget Polishing */
div[data-testid="stTextInput"] input,
div[data-testid="stNumberInput"] input {{
    background-color: var(--input-bg) !important;
    border: 1px solid var(--input-border) !important;
    border-radius: 7px !important;
    color: var(--text-primary) !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 0.88rem !important;
    font-weight: 700 !important;
}}
div[data-testid="stTextInput"] input:focus,
div[data-testid="stNumberInput"] input:focus {{
    border-color: var(--border-focus) !important;
    box-shadow: 0 0 0 2px rgba(245, 158, 11, 0.25) !important;
}}

/* Text Area (Job Slip) */
div[data-testid="stTextArea"] textarea {{
    background-color: var(--input-bg) !important;
    color: var(--text-primary) !important;
    border: 1px solid var(--input-border) !important;
    border-radius: 8px !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 0.84rem !important;
    line-height: 1.5 !important;
}}
div[data-testid="stTextArea"] textarea:focus {{
    border-color: var(--border-focus) !important;
    box-shadow: 0 0 0 2px rgba(245, 158, 11, 0.25) !important;
}}

/* Stepper +/- buttons in stNumberInput */
div[data-testid="stNumberInput"] button,
div[data-testid="stNumberInputStepDown"],
div[data-testid="stNumberInputStepUp"] {{
    background-color: var(--bg-surface-elevated) !important;
    border-color: var(--input-border) !important;
    color: var(--text-primary) !important;
}}
div[data-testid="stNumberInput"] button:hover,
div[data-testid="stNumberInputStepDown"]:hover,
div[data-testid="stNumberInputStepUp"]:hover {{
    background-color: var(--btn-hover-bg) !important;
    color: var(--accent-amber) !important;
    border-color: var(--border-focus) !important;
}}
div[data-testid="stNumberInput"] button svg {{
    fill: var(--text-primary) !important;
}}
div[data-testid="stNumberInput"] button:hover svg {{
    fill: var(--accent-amber) !important;
}}

/* Modern Streamlit 1.64 React-Aria & BaseWeb Selectbox */
.stApp div[data-testid="stSelectbox"] [class*="e1fp86qc0"],
.stApp div[data-testid="stSelectbox"] .react-aria-Group,
.stApp div[data-testid="stSelectbox"] [data-baseweb="select"],
.stApp div[data-testid="stSelectbox"] [data-baseweb="select"] > div,
.stApp div[data-testid="stSelectbox"] > div:has(input),
.stApp div[data-testid="stSelectbox"] > div:last-child:not([data-testid="stWidgetLabel"]) {{
    background-color: var(--input-bg) !important;
    border: 1px solid var(--input-border) !important;
    border-radius: 7px !important;
    color: var(--text-primary) !important;
    box-shadow: none !important;
    min-height: 38px !important;
}}

.stApp div[data-testid="stSelectbox"] [class*="e1fp86qc0"]:hover,
.stApp div[data-testid="stSelectbox"] .react-aria-Group:hover,
.stApp div[data-testid="stSelectbox"] [data-baseweb="select"]:hover,
.stApp div[data-testid="stSelectbox"] [data-baseweb="select"] > div:hover {{
    border-color: var(--border-focus) !important;
    background-color: var(--input-bg) !important;
}}

.stApp div[data-testid="stSelectbox"] [class*="e1fp86qc0"][data-focus-within],
.stApp div[data-testid="stSelectbox"] .react-aria-Group:focus-within {{
    border-color: var(--border-focus) !important;
    background-color: var(--input-bg) !important;
    box-shadow: 0 0 0 2px rgba(245, 158, 11, 0.25) !important;
}}

/* Text input inside the selectbox */
.stApp [data-testid="stSelectbox"] input,
.stApp [data-testid="stSelectbox"] input[type="text"],
.stApp [data-testid="stSelectbox"] [class*="e1fp86qc1"],
.stApp [data-testid="stSelectbox"] [data-baseweb="select"] span,
.stApp [data-testid="stSelectbox"] [data-baseweb="select"] div,
.stApp [data-testid="stSelectbox"] [data-baseweb="select"] p,
.stApp [data-baseweb="select"] span,
.stApp [data-baseweb="select"] div,
.stApp [data-baseweb="select"] p {{
    background-color: transparent !important;
    color: var(--text-primary) !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 0.88rem !important;
    font-weight: 700 !important;
    opacity: 1 !important;
}}

/* Arrow button and icons */
.stApp [data-testid="stSelectbox"] button,
.stApp [data-testid="stSelectbox"] svg,
.stApp [data-testid="stSelectbox"] [class*="e1fp86qc2"],
.stApp [data-testid="stSelectbox"] [class*="e1fp86qc2"] svg,
.stApp [data-baseweb="select"] svg {{
    fill: var(--text-primary) !important;
    color: var(--text-primary) !important;
    background: transparent !important;
}}

/* Dropdown Popup Menu (Virtual Dropdown) */
div[data-testid="stSelectboxVirtualDropdown"],
div[data-testid="stSelectboxVirtualDropdown"] > div,
div[data-baseweb="popover"],
div[data-baseweb="popover"] > div,
ul[role="listbox"],
div[role="listbox"],
[class*="e1fp86qc4"],
[class*="e1fp86qc5"] {{
    background-color: var(--bg-surface-elevated) !important;
    border: 1px solid var(--border-main) !important;
    border-radius: 8px !important;
    color: var(--text-primary) !important;
    box-shadow: var(--card-shadow) !important;
}}

/* Option Items in Dropdown */
div[role="option"],
li[role="option"],
[class*="e1fp86qc7"] {{
    background-color: transparent !important;
    color: var(--text-primary) !important;
    font-size: 0.85rem !important;
    font-weight: 600 !important;
    padding: 8px 12px !important;
}}

div[role="option"]:hover,
div[role="option"][data-hovered],
div[role="option"][aria-selected="true"],
li[role="option"]:hover,
li[role="option"][aria-selected="true"],
[class*="e1fp86qc7"]:hover,
[class*="e1fp86qc7"][data-hovered] {{
    background-color: var(--table-row-hover) !important;
    color: var(--accent-amber) !important;
}}

/* Modern Expander (Details & Summary) Styling */
.stApp [data-testid="stExpander"],
.stApp .stExpander,
.stApp details,
.stApp [class*="e1a0jn2t"] {{
    background-color: var(--bg-surface) !important;
    border: 1px solid var(--border-main) !important;
    border-radius: 10px !important;
    margin-bottom: 12px !important;
    box-shadow: var(--card-shadow) !important;
    overflow: hidden !important;
}}

.stApp [data-testid="stExpander"] details,
.stApp details[class*="e1a0jn2t2"] {{
    border: none !important;
    background-color: transparent !important;
}}

.stApp [data-testid="stExpander"] summary,
.stApp summary[class*="e1a0jn2t10"],
.stApp [data-testid="stExpander"] summary[aria-expanded] {{
    background-color: var(--bg-surface-elevated) !important;
    border: none !important;
    border-bottom: 1px solid var(--border-subtle) !important;
    padding: 10px 14px !important;
    color: var(--text-primary) !important;
    font-size: 0.88rem !important;
    font-weight: 700 !important;
    cursor: pointer !important;
    transition: all 0.15s ease !important;
    display: flex !important;
    align-items: center !important;
    gap: 8px !important;
}}

.stApp [data-testid="stExpander"] summary:hover,
.stApp summary[class*="e1a0jn2t10"]:hover {{
    background-color: var(--btn-hover-bg) !important;
}}

.stApp [data-testid="stExpander"] summary *,
.stApp [data-testid="stExpander"] summary p,
.stApp [data-testid="stExpander"] summary span,
.stApp [data-testid="stExpander"] summary div,
.stApp summary[class*="e1a0jn2t10"] *,
.stApp [class*="e1a0jn2t4"] * {{
    color: var(--text-primary) !important;
    font-size: 0.88rem !important;
    font-weight: 700 !important;
}}

.stApp [data-testid="stExpander"] summary:hover *,
.stApp [data-testid="stExpander"] summary:hover p,
.stApp [data-testid="stExpander"] summary:hover span {{
    color: var(--accent-amber) !important;
}}

.stApp [data-testid="stExpander"] summary svg,
.stApp summary[class*="e1a0jn2t10"] svg {{
    fill: var(--text-primary) !important;
    color: var(--text-primary) !important;
}}

.stApp [data-testid="stExpander"] summary:hover svg {{
    fill: var(--accent-amber) !important;
    color: var(--accent-amber) !important;
}}

.stApp [data-testid="stExpander"] [data-testid="stExpanderDetails"],
.stApp div[class*="e1a0jn2t11"] {{
    background-color: var(--bg-surface) !important;
    padding: 14px 16px !important;
    color: var(--text-primary) !important;
}}

/* High-Contrast Crisp Widget Labels - Strictly Borderless */
.stApp [data-testid="stWidgetLabel"],
.stApp [data-testid="stWidgetLabel"] *,
.stApp div[data-testid="stSelectbox"] [data-testid="stWidgetLabel"],
.stApp div[data-testid="stSelectbox"] [data-testid="stWidgetLabel"] *,
.stApp div[data-testid="stNumberInput"] [data-testid="stWidgetLabel"],
.stApp div[data-testid="stNumberInput"] [data-testid="stWidgetLabel"] * {{
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    outline: none !important;
    min-height: auto !important;
    height: auto !important;
    padding: 0 !important;
}}
.stApp [data-testid="stWidgetLabel"] {{
    margin-bottom: 4px !important;
}}
.stApp [data-testid="stWidgetLabel"] label,
.stApp [data-testid="stWidgetLabel"] label p,
.stApp [data-testid="stWidgetLabel"] label span {{
    color: var(--label-color) !important;
    font-weight: 700 !important;
    font-size: 0.81rem !important;
    text-transform: uppercase !important;
    letter-spacing: 0.025em !important;
    line-height: 1.3 !important;
}}
.stApp [data-testid="stWidgetLabel"] svg,
.stApp [data-testid="stTooltipIcon"] svg {{
    fill: var(--text-muted) !important;
    color: var(--text-muted) !important;
}}
.stApp [data-testid="stTooltipIcon"] {{
    margin-left: 5px !important;
    display: inline-flex !important;
    align-items: center !important;
    vertical-align: middle !important;
}}

/* Standard Button System */
.stButton > button,
button[kind="primary"],
button[kind="secondary"],
div[data-testid="stDownloadButton"] > button {{
    background-color: var(--btn-bg) !important;
    color: var(--btn-text) !important;
    border: 1px solid var(--btn-border) !important;
    border-radius: 8px !important;
    font-weight: 700 !important;
    font-size: 0.84rem !important;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.15) !important;
    transition: all 0.15s ease !important;
}}
.stButton > button:hover,
button[kind="primary"]:hover,
button[kind="secondary"]:hover,
div[data-testid="stDownloadButton"] > button:hover {{
    background-color: var(--btn-hover-bg) !important;
    color: var(--btn-hover-text) !important;
    border-color: var(--border-focus) !important;
    box-shadow: var(--card-hover-shadow) !important;
}}

/* Specialized Toolbar Buttons */
/* (Demo button styles removed) */
.clear-btn-wrap .stButton > button {{
    background: var(--del-btn-bg) !important;
    border: 1.5px solid var(--del-btn-border) !important;
    color: var(--del-btn-text) !important;
    font-weight: 700 !important;
}}
.clear-btn-wrap .stButton > button:hover {{
    background: var(--del-btn-hover-bg) !important;
    border-color: var(--del-btn-hover-border) !important;
    color: var(--del-btn-hover-text) !important;
}}
.del-btn-wrap .stButton > button {{
    background: var(--del-btn-bg) !important;
    border: 1.5px solid var(--del-btn-border) !important;
    color: var(--del-btn-text) !important;
    border-radius: 8px !important;
    font-size: 1.15rem !important;
    padding: 6px !important;
}}
.del-btn-wrap .stButton > button:hover {{
    background: var(--del-btn-hover-bg) !important;
    border-color: var(--del-btn-hover-border) !important;
    color: var(--del-btn-hover-text) !important;
}}

/* File Uploader Dropzone (Light & Dark Mode) */
.stApp div[data-testid="stFileUploader"] {{
    background: transparent !important;
}}
.stApp div[data-testid="stFileUploader"] section {{
    background-color: var(--bg-surface) !important;
    border: 1px dashed var(--border-main) !important;
    border-radius: 8px !important;
    padding: 8px 12px !important;
}}
.stApp div[data-testid="stFileUploader"] section:hover {{
    border-color: var(--border-focus) !important;
}}
.stApp div[data-testid="stFileUploader"] [data-testid="stFileUploaderDropzoneInstructions"],
.stApp div[data-testid="stFileUploader"] [data-testid="stFileUploaderDropzoneInstructions"] *,
.stApp div[data-testid="stFileUploader"] [data-testid="stFileUploaderDropzoneInstructions"] span,
.stApp div[data-testid="stFileUploader"] [data-testid="stFileUploaderDropzoneInstructions"] small,
.stApp div[data-testid="stFileUploader"] [data-testid="stFileUploaderDropzoneInstructions"] div,
.stApp div[data-testid="stFileUploader"] [data-testid="stFileUploaderDropzone"] *,
.stApp div[data-testid="stFileUploader"] [data-testid="stFileUploaderDropzone"] span,
.stApp div[data-testid="stFileUploader"] [data-testid="stFileUploaderDropzone"] small {{
    color: var(--text-secondary) !important;
    font-size: 0.8rem !important;
    font-weight: 600 !important;
    opacity: 1 !important;
}}

/* Uploaded Files Chips & Items (Streamlit 1.64+) */
.stApp [data-testid="stFileChips"],
.stApp div[data-testid="stFileChips"] {{
    display: flex !important;
    flex-wrap: wrap !important;
    gap: 8px !important;
    margin-top: 8px !important;
}}

.stApp .stFileChip,
.stApp [data-testid="stFileChip"],
.stApp div[class*="e1dmul8p3"],
.stApp [data-testid="stFileUploaderFile"],
.stApp div[data-testid="stFileUploaderFile"] {{
    background-color: var(--bg-surface-elevated) !important;
    border: 1px solid var(--border-main) !important;
    border-radius: 8px !important;
    padding: 6px 12px !important;
    box-shadow: var(--card-shadow) !important;
    display: inline-flex !important;
    align-items: center !important;
    gap: 6px !important;
    color: var(--text-primary) !important;
}}

.stApp .stFileChip:hover,
.stApp [data-testid="stFileChip"]:hover,
.stApp div[class*="e1dmul8p3"]:hover,
.stApp div[data-testid="stFileUploaderFile"]:hover {{
    border-color: var(--border-focus) !important;
}}

.stApp [data-testid="stFileUploaderFile"] div,
.stApp [data-testid="stFileUploaderFileData"],
.stApp [data-testid="stFileUploaderFile"] span,
.stApp [data-testid="stFileUploaderFile"] small,
.stApp [data-testid="stFileUploaderFile"] p {{
    background-color: transparent !important;
}}

.stApp .stFileChip *,
.stApp [data-testid="stFileChip"] *,
.stApp div[class*="e1dmul8p3"] *,
.stApp [data-testid="stFileChipName"],
.stApp [data-testid="stFileUploaderFileName"],
.stApp [data-testid="stFileUploaderFile"] * {{
    color: var(--text-primary) !important;
    font-weight: 700 !important;
    font-size: 0.82rem !important;
}}

.stApp .stFileChip svg,
.stApp [data-testid="stFileChip"] svg,
.stApp div[class*="e1dmul8p3"] svg,
.stApp div[data-testid="stFileUploaderFile"] svg {{
    fill: var(--text-primary) !important;
    color: var(--text-primary) !important;
}}

.stApp [data-testid="stFileChipDeleteBtn"],
.stApp [data-testid="stFileChipDeleteBtn"] button,
.stApp div[data-testid="stFileUploaderFile"] button {{
    background: transparent !important;
    color: var(--text-secondary) !important;
    border: none !important;
    padding: 2px !important;
    cursor: pointer !important;
}}

.stApp [data-testid="stFileChipDeleteBtn"]:hover,
.stApp [data-testid="stFileChipDeleteBtn"] button:hover,
.stApp div[data-testid="stFileUploaderFile"] button:hover {{
    color: #ef4444 !important;
}}

.stApp [data-testid="stFileChipDeleteBtn"]:hover svg,
.stApp div[data-testid="stFileUploaderFile"] button:hover svg {{
    fill: #ef4444 !important;
    color: #ef4444 !important;
}}

/* Radio Buttons & Checkboxes (ORDER UNIT: Lots, Suits) */
.stApp [data-testid="stRadio"],
.stApp [data-testid="stRadio"] [role="radiogroup"],
.stApp [data-testid="stRadio"] label,
.stApp [data-testid="stRadio"] label *,
.stApp [data-testid="stRadio"] span,
.stApp [data-testid="stRadio"] p,
.stApp [data-testid="stRadio"] div,
.stApp [data-testid="stRadio"] [class*="e1mpz0hj"],
.stApp [data-testid="stRadio"] [class*="e1mpz0hj"] *,
.stApp [data-testid="stRadio"] [data-testid="stMarkdownContainer"] p,
.stApp [data-testid="stRadio"] [data-testid="stMarkdownContainer"] span,
.stApp [data-testid="stCheckbox"] label,
.stApp [data-testid="stCheckbox"] label * {{
    color: var(--text-primary) !important;
    font-weight: 700 !important;
    font-size: 0.86rem !important;
}}

/* Tab Styling (Streamlit 1.64+ Modern React-Aria Tabs Support) */
.stApp [data-testid="stTabs"] [role="tablist"],
.stApp .stTabs [role="tablist"] {{
    gap: 8px !important;
    background: var(--bg-surface) !important;
    border: 1px solid var(--border-main) !important;
    border-radius: 12px !important;
    padding: 6px 8px !important;
    margin-bottom: 14px !important;
    display: flex !important;
    align-items: center !important;
    overflow-x: auto !important;
    white-space: nowrap !important;
    scrollbar-width: thin !important;
}}

/* All Inactive Tabs Base */
.stApp [data-testid="stTabs"] [role="tab"],
.stApp [data-testid="stTabs"] button[role="tab"],
.stApp [data-testid="stTabs"] div[role="tab"],
.stApp [data-testid="stTabs"] [data-testid="stTab"],
.stApp [data-testid="stTab"],
.stApp [data-baseweb="tab"] {{
    background-color: var(--bg-surface-elevated) !important;
    border: 1px solid var(--border-main) !important;
    border-radius: 8px !important;
    padding: 8px 16px !important;
    margin: 0 !important;
    height: auto !important;
    min-height: 38px !important;
    transition: all 0.2s ease !important;
    cursor: pointer !important;
    flex-shrink: 0 !important;
    color: var(--text-primary) !important;
    font-weight: 700 !important;
    font-size: 0.88rem !important;
    opacity: 1 !important;
}}

/* Unselected Inactive Tab Text (Force high-contrast text in Light & Dark Mode) */
.stApp [data-testid="stTabs"] [role="tab"] *,
.stApp [data-testid="stTabs"] [data-testid="stTab"] *,
.stApp [data-testid="stTab"] *,
.stApp [data-testid="stTab"] p,
.stApp [data-testid="stTab"] span,
.stApp [data-testid="stTab"] div,
.stApp [data-testid="stTab"] [data-testid="stMarkdownContainer"] p {{
    color: var(--text-primary) !important;
    font-weight: 700 !important;
    font-size: 0.88rem !important;
    letter-spacing: -0.01em !important;
    opacity: 1 !important;
}}

/* Inactive Tab Hover */
.stApp [data-testid="stTabs"] [role="tab"]:hover,
.stApp [data-testid="stTabs"] [data-testid="stTab"]:hover,
.stApp [data-testid="stTab"]:hover {{
    background-color: var(--btn-hover-bg) !important;
    border-color: var(--border-focus) !important;
}}
.stApp [data-testid="stTabs"] [role="tab"]:hover *,
.stApp [data-testid="stTabs"] [data-testid="stTab"]:hover *,
.stApp [data-testid="stTab"]:hover * {{
    color: var(--accent-amber) !important;
}}

/* Active Selected Tab */
.stApp [data-testid="stTabs"] [role="tab"][aria-selected="true"],
.stApp [data-testid="stTabs"] [data-testid="stTab"][aria-selected="true"],
.stApp [data-testid="stTab"][aria-selected="true"],
.stApp [data-testid="stTabs"] [role="tab"][data-selected],
.stApp [data-testid="stTabs"] [data-testid="stTab"][data-selected],
.stApp [data-testid="stTab"][data-selected] {{
    background: var(--tab-active-bg) !important;
    border: 2px solid var(--accent-amber) !important;
    box-shadow: 0 4px 14px rgba(245, 158, 11, 0.25) !important;
}}
.stApp [data-testid="stTabs"] [role="tab"][aria-selected="true"] *,
.stApp [data-testid="stTabs"] [data-testid="stTab"][aria-selected="true"] *,
.stApp [data-testid="stTab"][aria-selected="true"] *,
.stApp [data-testid="stTabs"] [role="tab"][data-selected] *,
.stApp [data-testid="stTabs"] [data-testid="stTab"][data-selected] *,
.stApp [data-testid="stTab"][data-selected] * {{
    color: var(--accent-amber) !important;
    font-weight: 800 !important;
}}

/* Remove default Streamlit red underline and highlight line */
.stApp [data-testid="stTabs"] [data-testid="stTabHighlight"],
.stApp [data-testid="stTab"] [data-testid="stTabHighlight"],
.stApp [data-testid="stTabs"] .react-aria-SelectionIndicator,
.stApp [data-testid="stTab"] .react-aria-SelectionIndicator,
.stApp [data-baseweb="tab-highlight"],
.stApp [data-baseweb="tab-border"],
.stApp [data-testid="stTabs"] div[aria-hidden="true"] hr,
.stApp [data-testid="stTabs"] hr {{
    display: none !important;
    height: 0 !important;
    width: 0 !important;
    background-color: transparent !important;
    border: none !important;
}}

/* Quick Mode Pill */
.mode-pill {{
    background: var(--bg-surface-elevated);
    border: 1px solid var(--accent-amber);
    color: var(--accent-amber);
    border-radius: 20px;
    padding: 4px 12px;
    font-size: 0.76rem;
    font-weight: 800;
    display: inline-flex;
    align-items: center;
    gap: 6px;
}}

</style>
""", unsafe_allow_html=True)

# ═══════════════════════════════════════════════════════════════════════════
# TOP HEADER & THEME TOGGLE
# ═══════════════════════════════════════════════════════════════════════════
col_hdr_main, col_hdr_theme = st.columns([7.8, 2.2])

with col_hdr_main:
    st.markdown("""
    <div class="brand-header">
        <div class="brand-title-box">
            <span class="brand-logo-icon">🧵</span>
            <div>
                <div class="brand-main-text">Threadworks • Factory Embroidery ERP</div>
                <div class="brand-sub-text">Separate Systems: Dhaaga (Cones) Calculation & Stitch Rate (per 1,000 stitches)</div>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)

with col_hdr_theme:
    st.markdown('<div class="theme-toggle-wrap" style="padding-top:6px;">', unsafe_allow_html=True)
    theme_icon = "☀️ Light" if is_dark else "🌙 Dark"
    theme_tooltip = "Light Mode" if is_dark else "Dark Mode"
    if st.button(theme_icon, key="theme_toggle_btn", use_container_width=True, help=theme_tooltip):
        new_theme = "Light" if is_dark else "Dark"
        st.session_state.theme_mode = new_theme
        st.query_params["theme"] = new_theme.lower()
        st.rerun()
    st.markdown('</div>', unsafe_allow_html=True)

# ═══════════════════════════════════════════════════════════════════════════
# 1. FILE UPLOAD HERO SECTION (TOP PRIORITY ON MOBILE)
# ═══════════════════════════════════════════════════════════════════════════
c_up_box, c_up_reset = st.columns([8.2, 1.8])

with c_up_box:
    uploaded_files = st.file_uploader(
        "Upload Wilcom PDF / Design Images:",
        type=["pdf", "png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        key=f"file_uploader_{st.session_state.uploader_key}",
        label_visibility="collapsed"
    )

with c_up_reset:
    if st.button("🗑️ Reset", key="clear_uploaded_btn", use_container_width=True, help="Tamam files aur calculations clear karein"):
        st.session_state.parts = {}
        st.session_state.suit_design_name = ""
        st.session_state.deleted_parts = set()
        st.session_state._user_set_heads = False
        st.session_state.pop("saved_suits", None)
        st.session_state.uploader_key += 1
        st.rerun()

# Quick Mobile Helper Guide
st.markdown("""
<div style="background:var(--bg-surface-elevated); border:1px solid var(--border-main); border-left:3.5px solid var(--accent-amber); border-radius:8px; padding:8px 12px; margin-bottom:12px; font-size:0.78rem; color:var(--text-secondary); line-height:1.45;">
    📄 <strong>Upload Tip:</strong> Wilcom Production Sheet (PDF) ya mobile photo/scan yahan <strong>Browse files</strong> ya drag-and-drop karke select karein. Dhaaga aur Costing calculation foran load ho jaye gi.
</div>
""", unsafe_allow_html=True)

# ═══════════════════════════════════════════════════════════════════════════
# 2. MACHINE & ORDER SETTINGS (COMPACT 4 CONTROLS + ADVANCE DRAWER)
# ═══════════════════════════════════════════════════════════════════════════
st.markdown('<div class="panel-title" style="margin-bottom:6px;">⚙️ Order & Machine Settings</div>', unsafe_allow_html=True)
sp1, sp2, sp3, sp4 = st.columns([1.5, 1.5, 2.3, 1.7], gap="medium")

with sp1:
    machine_heads = st.number_input(
        "Machine Heads",
        min_value=1,
        max_value=120,
        value=int(st.session_state.saved_heads),
        step=1
    )
    if machine_heads != st.session_state.saved_heads:
        st.session_state.saved_heads = machine_heads
        st.session_state._user_set_heads = True
        st.query_params["heads"] = str(machine_heads)
        st.rerun()

with sp2:
    base_colors_count = st.number_input(
        "Base Shades",
        min_value=1,
        max_value=30,
        value=int(st.session_state.saved_shades),
        step=1
    )
    if base_colors_count != st.session_state.saved_shades:
        st.session_state.saved_shades = base_colors_count
        st.query_params["shades"] = str(base_colors_count)

pieces_per_lot = machine_heads * base_colors_count

with sp3:
    col_q_mode, col_q_val = st.columns([1.0, 1.4])
    with col_q_mode:
        lots_mode = st.radio("Order Unit", ["Lots", "Suits"], index=0, horizontal=True)
    with col_q_val:
        if lots_mode == "Lots":
            lots_count = st.number_input(
                "Kul Lots (LOTS)",
                min_value=0.5,
                max_value=50.0,
                value=max(0.5, min(50.0, float(st.session_state.saved_lots))),
                step=0.5,
                help=f"1 Lot = {pieces_per_lot} Suits ({base_colors_count} Shades × {machine_heads}H)"
            )
            if lots_count != st.session_state.saved_lots:
                st.session_state.saved_lots = lots_count
                st.query_params["lots"] = f"{lots_count:g}"
            num_pieces = max(1, int(math.floor(pieces_per_lot * lots_count + 0.5)))
            st.session_state.saved_suits = num_pieces
        else:
            default_suits = int(st.session_state.get("saved_suits") or max(1, int(math.floor(pieces_per_lot * float(st.session_state.saved_lots) + 0.5))))
            num_pieces = st.number_input(
                "Kul Suits (SUITS)",
                min_value=1,
                max_value=100000,
                value=max(1, min(100000, default_suits)),
                step=max(1, machine_heads)
            )
            st.session_state.saved_suits = num_pieces
            lots_count = num_pieces / float(max(1, pieces_per_lot))
            lots_disp_q = round(lots_count, 2)
            if abs(lots_disp_q - float(st.session_state.saved_lots)) > 0.001:
                st.session_state.saved_lots = lots_disp_q
                st.query_params["lots"] = f"{lots_disp_q:g}"

lots_disp = round(lots_count, 2)

with sp4:
    stitch_rate = st.number_input(
        "Stitch Rate (/1k)",
        min_value=0.05,
        max_value=10.0,
        value=float(st.session_state.saved_rate),
        step=0.05,
        format="%.2f"
    )
    if stitch_rate != st.session_state.saved_rate:
        st.session_state.saved_rate = stitch_rate
        st.query_params["rate"] = f"{stitch_rate:.2f}"

# Collapsed Quick Mode Advance Options (Cone Size, Wastage, Speed, Bobbin)
with st.expander("⚙️ Advance Settings (Cone Size, Wastage %, Speed SPM, Bobbin Khicha)", expanded=False):
    # Row 1: Thread & Cone Settings
    r1_c1, r1_c2, r1_c3 = st.columns([1.2, 1.5, 1.3], gap="medium")
    with r1_c1:
        cone_unit = st.selectbox("Cone Unit", ["Meters", "Yards"], index=0)
    with r1_c2:
        default_cap = DEFAULT_CONE_CAPACITY_METERS if "Meters" in cone_unit else DEFAULT_CONE_CAPACITY_YARDS
        cone_capacity_val = st.number_input("Cone Size", min_value=100.0, max_value=50000.0, value=float(default_cap), step=100.0)
    with r1_c3:
        waste_pct = st.number_input("Wastage %", min_value=0.0, max_value=30.0, value=float(st.session_state.saved_waste), step=1.0, format="%.1f")
        if waste_pct != st.session_state.saved_waste:
            st.session_state.saved_waste = waste_pct
            st.query_params["waste"] = f"{waste_pct:.1f}"

    st.markdown('<div style="height: 4px;"></div>', unsafe_allow_html=True)

    # Row 2: Machine Floor Speed & Bobbin Thread
    r2_c1, r2_c2, r2_c3 = st.columns([1.2, 1.5, 1.3], gap="medium")
    with r2_c1:
        machine_spm = st.number_input("Speed (SPM)", min_value=200, max_value=1500, value=int(st.session_state.saved_speed), step=20)
        if machine_spm != st.session_state.saved_speed:
            st.session_state.saved_speed = machine_spm
            st.query_params["speed"] = str(machine_spm)
    with r2_c2:
        bobbin_cone_capacity = st.number_input("Bobbin Cone (m)", min_value=1000.0, max_value=50000.0, value=float(st.session_state.bobbin_cone_cap), step=1000.0)
        st.session_state.bobbin_cone_cap = bobbin_cone_capacity
    with r2_c3:
        bobbin_color = st.selectbox("Bobbin Color", ["White (Sufaid)", "Black (Kala)", "White + Black"], index=0)
        st.session_state.bobbin_color = bobbin_color

# Parse Uploaded Files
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

        # Feature 1: Auto-detect machine heads from file name if present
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
                st.error(f"PDF Parsing Error in {fname}: {e}")
        else:
            if h not in st.session_state.parts and h not in st.session_state.deleted_parts:
                try:
                    data = parse_image_part(c, fname)
                    data["hash"] = h
                    data["file_name"] = fname
                    st.session_state.parts[h] = data
                    if data.get("design_name") and data["design_name"] not in ("Part (Photo)", "Part") and (not st.session_state.get("suit_design_name") or st.session_state.suit_design_name == "Embroidery Design"):
                        st.session_state.suit_design_name = data["design_name"]
                except Exception as e:
                    st.error(f"Image Error in {fname}: {e}")

# Empty State (When no files uploaded)
if not st.session_state.parts:
    st.markdown("""
    <div style="background:var(--bg-surface); border:2px dashed var(--border-main); border-radius:12px; padding:32px 20px; text-align:center; color:var(--text-secondary); margin:12px 0; box-shadow:var(--card-shadow);">
        <div style="font-size:2.8rem; margin-bottom:10px;">📁</div>
        <div style="font-weight:800; font-size:1.15rem; color:var(--text-primary); margin-bottom:6px;">
            Abhi Koi Wilcom Worksheet Upload Nahi Hui
        </div>
        <div style="font-size:0.86rem; max-width:520px; margin:0 auto; line-height:1.6; color:var(--text-secondary);">
            Upar <strong>'Browse files'</strong> dabayein aur WhatsApp se aayi hui Wilcom PDF ya photo select karein.<br/>
            <span style="font-size:0.78rem; color:var(--text-muted);">(Android mobile par WhatsApp files <strong>Recent</strong> ya <strong>Documents ➔ WhatsApp</strong> mein hoti hain)</span>
        </div>
    </div>
    """, unsafe_allow_html=True)
    st.stop()

# ═══════════════════════════════════════════════════════════════════════════
# PARTS CUT-SHEET & HEAD SELECTION CONTROLS (PARTS & HEADS SETTING)
# ═══════════════════════════════════════════════════════════════════════════
col_p_title, col_p_name = st.columns([6.6, 3.4])
with col_p_title:
    st.markdown('<div class="panel-title" style="margin-top:0.6rem;">📋 Design Parts, Repeat aur Head Setting</div>', unsafe_allow_html=True)
with col_p_name:
    if "suit_design_name" not in st.session_state or not st.session_state.suit_design_name:
        first_p = next(iter(st.session_state.parts.values()))
        raw_file_str = first_p.get("file_name") or first_p.get("filename") or "Design"
        auto_dn = first_p.get("design_name") or raw_file_str.rsplit(".", 1)[0]
        st.session_state.suit_design_name = re.sub(r'[\(\[\{].*?[\)\]\}]', '', auto_dn).strip() or auto_dn.strip()

    suit_name_input = st.text_input(
        "🏷️ Design Name / Suit #:",
        value=st.session_state.get("suit_design_name", "Design"),
        key="suit_design_name_input",
        help="Download hone wali tamam files ka naam is design name se banega"
    )
    if suit_name_input != st.session_state.get("suit_design_name"):
        st.session_state.suit_design_name = suit_name_input

mode_options = get_part_mode_options(machine_heads, base_colors_count)
mode_keys = list(mode_options.keys())

part_keys = list(st.session_state.parts.keys())
to_delete = None

has_any_image = any(p.get("is_image") for p in st.session_state.parts.values())
if has_any_image:
    if any(p.get("is_ocr_detected") for p in st.session_state.parts.values()):
        st.success("✨ **Wilcom Photo Auto-Detected:** Photo se Stitches aur Design Details Windows OCR ke zariye automatically read kar li gayi hain! Agar koi tabdeeli karni ho to neeche edit bhi kar sakte hain.")
    else:
        st.info("💡 **Photo Reference Mode:** Photo se stitches aur dhaaga scheme neeche customize karein. Poora hisaab live update hoga!")

part_badge_types = {}
for p_key in part_keys:
    p = st.session_state.parts[p_key]
    dname = p.get("design_name", "Part")
    st_raw = int(round(p.get("stitches", 0)))
    target_str = f"{dname} {p.get('file_name', '')}"

    # Auto-detect repeat & mode if not manually edited by user
    if not p.get("_manual_repeat"):
        auto_rep = extract_repeat_from_text(target_str)
        if abs(auto_rep - float(p.get("repeat", 1.0))) > 0.001:
            p["repeat"] = auto_rep
    if not p.get("_manual_mode"):
        p["mode"] = None
        p.pop("heads", None)

    # Compute current configuration
    cur_cfg = compute_part_heads_config(
        target_str,
        float(p.get("repeat", 1.0)),
        machine_heads,
        base_colors_count,
        p
    )
    p["mode"] = cur_cfg["mode"]
    p["repeat"] = cur_cfg["repeat"]
    p["heads"] = cur_cfg["heads"]

    # Calculate live values for this part
    p_suit_st = int(round(st_raw * cur_cfg["rate_st_mult"]))
    p_piece_rate = (p_suit_st / 1000.0) * stitch_rate

    p_rep_factor = float(cur_cfg["repeat"])
    c_in_rep = max(1, cur_cfg.get("colors_in_rep", 1))
    p_mode = cur_cfg.get("mode", "1_rep_all")

    # Factory Machine Repeat per Lot (matches calculate_full_production):
    # - Full-frame / Double-Head / Half-Repeat: p_rep_factor * base_colors_count
    # - Multi-color per frame (10H/9H, 4H, Custom with c_in_rep > 1): divides by c_in_rep
    if p_mode in ("head_9", "head_4", "custom") and c_in_rep > 1:
        p_lot_rep = round(p_rep_factor * (base_colors_count / float(c_in_rep)), 1)
    else:
        p_lot_rep = round(p_rep_factor * base_colors_count, 1)
    p_repeat = max(1, int(math.floor(p_lot_rep * lots_count + 0.5))) if p_rep_factor > 0 else 0

    # Calculate thread usage and dimensions for this part
    p_thread_m = float(p.get("total_thread_m") or sum(tc.get("length_m", 0.0) for tc in p.get("thread_colors", [])))
    raw_tu = str(p.get("raw_thread_usage") or "")
    is_ft = ("ft" in raw_tu.lower()) or (p.get("thread_unit") == "ft")
    p_width = float(p.get("width_mm") or 0.0)
    p_height = float(p.get("height_mm") or 0.0)

    # Build clean inline badges without empty lines to prevent markdown code block bug
    b_type = cur_cfg.get("badge_type", "standard")
    part_badge_types[p_key] = b_type
    b_badge = html.escape(str(cur_cfg.get("badge", "")))
    b_desc = html.escape(str(cur_cfg.get("desc", "")))
    dname_safe = html.escape(str(dname))

    hdr_badges = [
        f'<span class="badge-tag {b_type}">{b_badge}</span>',
        f'<strong style="font-size:1.02rem; font-weight:800; color:var(--text-primary);">{dname_safe}</strong>',
        f'<span style="font-family:\'JetBrains Mono\',monospace; color:var(--accent-amber); font-weight:800; font-size:0.88rem;">{"Photo" if p.get("is_image") else "Wilcom"}: {st_raw:,} st</span>'
    ]
    if p_width > 0:
        if p_width > DOUBLE_HEAD_WIDTH_THRESHOLD_MM:
            hdr_badges.append(
                f'<span style="background:rgba(239,68,68,0.15); border:1px solid #ef4444; color:#ef4444; padding:2px 8px; border-radius:5px; font-size:0.78rem; font-weight:800; font-family:\'JetBrains Mono\',monospace;">'
                f'📏 Width: {p_width:g}mm ➔ Auto Double Head (&gt;{DOUBLE_HEAD_WIDTH_THRESHOLD_MM:g}mm)</span>'
            )
        else:
            hdr_badges.append(
                f'<span style="font-family:\'JetBrains Mono\',monospace; color:var(--text-secondary); font-weight:700; font-size:0.84rem;">'
                f'• 📏 Width: {p_width:g}mm</span>'
            )
    if p_thread_m > 0:
        hdr_badges.append(f'<span style="font-family:\'JetBrains Mono\',monospace; color:var(--accent-cyan); font-weight:700; font-size:0.84rem;">• 🧵 Usage: {p_thread_m:,.1f}m</span>')
    if is_ft and raw_tu:
        hdr_badges.append(f'<span style="background:rgba(16,185,129,0.15); border:1px solid var(--accent-green); color:var(--accent-green); padding:1px 6px; border-radius:4px; font-size:0.72rem; font-weight:800; font-family:monospace;">{html.escape(raw_tu)} ➔ {p_thread_m:,.1f}m</span>')

    hdr_html = "".join(hdr_badges)
    card_html = (
        f'<div class="part-card">'
        f'<div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px; flex-wrap:wrap; gap:6px;">'
        f'<div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">{hdr_html}</div>'
        f'<div style="font-size:0.85rem; font-weight:800; color:var(--text-primary);">{b_desc}</div>'
        f'</div></div>'
    )

    # Render Part Card
    with st.container():
        st.markdown(card_html, unsafe_allow_html=True)

        is_manual_setup = bool(p.get("is_image") or p.get("stitches", 0) <= 0 or not p.get("thread_colors"))
        if is_manual_setup:
            if p.get("is_ocr_detected"):
                title_text = "✨ Wilcom Photo Auto-Detected (OCR Controls)"
                desc_text = "Photo se Stitches aur Details automatically read ho chuki hain. Aap mazeed customize bhi kar sakte hain:"
            elif p.get("is_image"):
                title_text = "📸 Photo / Image Setup Controls"
                desc_text = "Image se stitches aur dhaaga scheme set karein:"
            else:
                title_text = "⚠️ Scanned / Photo PDF Setup Controls"
                desc_text = "Is PDF se text detect nahi hua. Neeche apne design ke Stitches aur Dhaaga Scheme set karein:"
            st.markdown(
                f'<div style="background:rgba(245,158,11,0.06); border:1.5px dashed var(--accent-amber); border-radius:8px; padding:10px 14px; margin-bottom:10px;">'
                f'<div style="font-size:0.83rem; font-weight:800; color:var(--accent-amber); margin-bottom:2px;">{title_text}</div>'
                f'<div style="font-size:0.75rem; color:var(--text-secondary);">{desc_text}</div>'
                f'</div>',
                unsafe_allow_html=True
            )
            i_col_img, i_col_name, i_col_st, i_col_pre = st.columns([1.0, 2.2, 1.8, 2.2])
            with i_col_img:
                if p.get("image_bytes"):
                    st.image(p["image_bytes"], use_container_width=True)
                else:
                    st.markdown('<div style="font-size:2.2rem; text-align:center; padding-top:6px;">📄</div>', unsafe_allow_html=True)
            with i_col_name:
                p_name_val = st.text_input("Part Name", value=p.get("design_name", "Part"), key=f"img_name_{p_key}")
                if p_name_val != p.get("design_name"):
                    p["design_name"] = p_name_val
                    st.rerun()
            with i_col_st:
                cur_img_st = max(1, min(5000000, int(p.get("stitches", 0)) or 60000))
                p_st_val = st.number_input("Stitches (1R)", min_value=1, max_value=5000000, value=cur_img_st, step=1000, key=f"img_st_{p_key}")
                if p_st_val != p.get("stitches"):
                    p["stitches"] = p_st_val
                    if len(p.get("phases", [])) == 1:
                        p["phases"][0]["total_stitches"] = p_st_val
                    tot_top = round((p_st_val / 1000.0) * 4.8, 1)
                    p["total_thread_m"] = tot_top
                    p["total_bobbin_m"] = round((p_st_val / 1000.0) * 3.5, 1)
                    p["raw_thread_usage"] = f"{tot_top:.1f}m"
                    p["thread_colors"] = rescale_part_thread_colors(p.get("thread_colors", []), p_st_val)
                    st.rerun()
            with i_col_pre:
                preset_labels = {}
                if p.get("is_ocr_detected"):
                    preset_labels["auto_ocr"] = f"✨ Wilcom Detected ({len(p.get('thread_colors', []))} Colors)"
                preset_labels.update({
                    "1_color_same": "1 Color (Matching Base)",
                    "2_colors": "2 Colors (Matching + Tilla)",
                    "3_colors": "3 Colors (Matching + 2 Shades)",
                    "4_colors": "4 Colors (Multi-Color)",
                    "5_colors": "5 Colors (5 Shades Multi)",
                    "6_colors": "6 Colors (Heavy 6 Shades)"
                })
                cur_pre = p.get("color_preset", "auto_ocr" if p.get("is_ocr_detected") else "2_colors")
                pre_keys = list(preset_labels.keys())
                pre_idx = pre_keys.index(cur_pre) if cur_pre in pre_keys else (0 if p.get("is_ocr_detected") else 1)
                p_pre_val = st.selectbox(
                    "Dhaaga Scheme",
                    options=pre_keys,
                    format_func=lambda x: preset_labels[x],
                    index=pre_idx,
                    key=f"img_pre_{p_key}"
                )
                if p_pre_val != cur_pre:
                    p["color_preset"] = p_pre_val
                    if p_pre_val != "auto_ocr":
                        p["thread_colors"] = update_image_thread_colors(int(p.get("stitches", 60000)), p_pre_val)
                    st.rerun()

        c_col1, c_col2, c_col3, c_col4 = st.columns([3.8, 2.4, 3.3, 0.5])

        with c_col1:
            col_m_sel, col_m_rep = st.columns([2.5, 1.3])
            with col_m_sel:
                has_active_phases = bool(p.get("phases") and any(ph.get("selected_heads") for ph in p["phases"]))
                has_available_phases = bool(has_active_phases or p.get("_backup_phases") or p.get("stops_data"))
                part_mode_options = get_part_mode_options(
                    machine_heads,
                    base_colors_count,
                    has_phases=has_available_phases,
                    phase_heads=cur_cfg.get("thread_heads", 7.0) if has_active_phases else 0.0
                )
                part_mode_keys = list(part_mode_options.keys())
                current_mode_idx = part_mode_keys.index(cur_cfg["mode"]) if cur_cfg["mode"] in part_mode_keys else 0
                selected_mode_label = st.selectbox(
                    f"Head Setting ({dname})",
                    options=[part_mode_options[k] for k in part_mode_keys],
                    index=current_mode_idx,
                    key=f"mode_sel_{p_key}",
                    label_visibility="collapsed"
                )
                chosen_mode_key = next(k for k, v in part_mode_options.items() if v == selected_mode_label)
                if chosen_mode_key != cur_cfg["mode"]:
                    if chosen_mode_key != "multi_phase" and p.get("phases"):
                        p["_backup_phases"] = list(p.get("phases", []))
                        p["phases"] = []
                    elif chosen_mode_key == "multi_phase" and not p.get("phases"):
                        p["phases"] = p.get("_backup_phases") or [{
                            "phase_num": 1,
                            "stops": [],
                            "total_stitches": int(p.get("stitches", 0)),
                            "block_size": 4,
                            "selected_heads": [1],
                            "start_stop": 1,
                            "end_stop": len(p.get("stops_data", [])) or 1,
                            "uid": "p_1"
                        }]
                    if chosen_mode_key in ("half_rep_all", "half_rep_half"):
                        if float(p.get("repeat", 1.0)) == 1.0 and (not p.get("_manual_repeat") or p.get("_mode_set_repeat")):
                            p["repeat"] = 0.5
                            p["_manual_repeat"] = True
                            p["_mode_set_repeat"] = True
                    elif cur_cfg["mode"] in ("half_rep_all", "half_rep_half"):
                        if float(p.get("repeat", 1.0)) == 0.5 and (not p.get("_manual_repeat") or p.get("_mode_set_repeat")):
                            p["repeat"] = 1.0
                            p["_manual_repeat"] = True
                            p["_mode_set_repeat"] = True
                    p["mode"] = chosen_mode_key
                    p["_manual_mode"] = True
                    st.rerun()
            with col_m_rep:
                cur_rep_val = float(p.get("repeat", 1.0))
                new_rep_val = st.number_input(
                    "Repeat",
                    min_value=0.1,
                    max_value=100.0,
                    value=cur_rep_val,
                    step=0.5,
                    format="%.1f" if cur_rep_val % 1 != 0 else "%.0f",
                    key=f"rep_val_{p_key}",
                    label_visibility="collapsed",
                    help=f"{dname} k kitnay repeat 1 suit / piece mein hain"
                )
                if abs(new_rep_val - cur_rep_val) > 0.001:
                    p["repeat"] = new_rep_val
                    p["_manual_repeat"] = True
                    p.pop("_mode_set_repeat", None)
                    st.rerun()

        with c_col2:
            if p.get("mode") == "custom":
                custom_h = st.number_input(
                    "Machine Heads",
                    min_value=1,
                    max_value=120,
                    value=int(p.get("heads", machine_heads)),
                    step=1,
                    key=f"ch_{p_key}"
                )
                if custom_h != int(p.get("heads", machine_heads)):
                    p["heads"] = custom_h
                    st.rerun()
            else:
                rep_lot_label = f"{p_lot_rep:g} R / Lot" if abs(lots_count - 1.0) > 0.01 else f"{p_repeat} Repeat"
                if abs(lots_count - 1.0) > 0.01:
                    rep_sub_label = f"(Kul: {p_repeat} R)"
                elif p_mode in ("head_9", "head_4", "custom") and c_in_rep > 1:
                    rep_sub_label = f"({p_rep_factor:g}R × {base_colors_count}÷{c_in_rep} Clr)"
                else:
                    rep_sub_label = f"({p_rep_factor:g}R × {base_colors_count} Clr)"
                st.markdown(f"""<div style="background:var(--bg-surface-elevated); border:1px solid var(--border-main); border-radius:8px; padding:6px 10px; font-size:0.82rem; font-weight:700;">
<div style="white-space:nowrap;">🧵 Dhaaga Heads: <strong style="color:var(--accent-cyan); font-weight:800;">{cur_cfg['thread_heads']:g} Heads</strong></div>
<div style="white-space:nowrap;">⚡ Machine Repeat: <strong style="color:var(--accent-green); font-weight:800;">{rep_lot_label}</strong> <span style="font-size:0.75rem; color:var(--text-secondary); font-weight:800;">{rep_sub_label}</span></div>
</div>""", unsafe_allow_html=True)

        with c_col3:
            col3_html = (
                f'<div style="background:var(--bg-surface-elevated); border:1px solid var(--border-focus); border-radius:8px; padding:6px 12px; display:flex; justify-content:space-between; align-items:center; gap:8px;">'
                f'<div style="min-width:0; flex-shrink:0;">'
                f'<div style="font-size:0.68rem; color:var(--text-secondary); text-transform:uppercase; font-weight:800; letter-spacing:0.02em; white-space:nowrap;">1 Suit Stitches</div>'
                f'<div style="font-family:\'JetBrains Mono\',monospace; font-weight:900; color:var(--accent-amber); font-size:1.02rem; white-space:nowrap;">{p_suit_st:,} st</div>'
                f'</div>'
                f'<div style="text-align:right; min-width:0; flex-shrink:0;">'
                f'<div style="font-size:0.68rem; color:var(--text-secondary); text-transform:uppercase; font-weight:800; letter-spacing:0.02em; white-space:nowrap;">1 Suit ka Rate</div>'
                f'<div style="font-family:\'JetBrains Mono\',monospace; font-weight:900; color:var(--accent-green); font-size:1.15rem; white-space:nowrap;">Rs {p_piece_rate:,.2f}</div>'
                f'</div></div>'
            )
            st.markdown(col3_html, unsafe_allow_html=True)

        with c_col4:
            st.markdown('<div class="del-btn-wrap" style="margin-top:2px;">', unsafe_allow_html=True)
            if st.button("🗑️", key=f"del_{p_key}", help=f"Remove {dname}", use_container_width=True):
                to_delete = p_key
            st.markdown('</div>', unsafe_allow_html=True)

        # ─────────────────────────────────────────────────────────────
        # Multi-Head Phase & Stop Working Section (Interactive Heads Ticks)
        # ─────────────────────────────────────────────────────────────
        part_phases = p.get("phases", [])
        has_part_phases = bool(part_phases)
        exp_open = has_part_phases or (p.get("mode") in ["head_4_work", "head_3_work"])
        exp_title = f"🔀 Multi-Head Phase & Stop Working ({len(part_phases)} Phases Active)" if has_part_phases else "🔀 Multi-Head Phase & Stop Working (Optional / Stop Sequence)"

        with st.expander(exp_title, expanded=exp_open):
            col_ph_info, col_ph_len = st.columns([2.6, 1.4])
            with col_ph_info:
                st.markdown("""<div style="font-size:0.80rem; color:var(--text-secondary); line-height:1.45; padding-top:4px;">
                ⚙️ <strong>Multi-Head Working System:</strong> Har Stop ke baad select karein ke kaunsa head chalna hai. 
                <br>• <strong>Party Billing:</strong> Poori file ke stitches count hon gay (Untouched).
                <br>• <strong>Dhaaga:</strong> Sirf active heads (e.g. 28H par 1 head out of 4 = 7 Heads) ka dhaaga count hoga.
                </div>""", unsafe_allow_html=True)
            with col_ph_len:
                cur_avg_len = float(p.get("avg_stitch_length_mm") or 5.0)
                new_avg_len = st.number_input(
                    "Avg Stitch Length (mm)",
                    min_value=0.5,
                    max_value=30.0,
                    value=max(0.5, min(30.0, cur_avg_len)),
                    step=0.1,
                    format="%.1f",
                    key=f"ph_avg_len_{p_key}",
                    help="Wilcom design ki average stitch length (default Wilcom PDF thread/stitches se calculated hoti hai)"
                )
                if abs(new_avg_len - cur_avg_len) > 0.05:
                    p["avg_stitch_length_mm"] = new_avg_len
                    p_st_val = float(p.get("stitches", 0))
                    if p_st_val > 0:
                        new_tot_m = round((p_st_val * new_avg_len) / 1000.0, 1)
                        p["total_thread_m"] = new_tot_m
                        p["raw_thread_usage"] = f"{new_tot_m:.1f}m"
                        old_m = sum(float(tc.get("length_m", 0.0)) for tc in p.get("thread_colors", []))
                        if old_m > 0:
                            ratio_m = new_tot_m / old_m
                            for tc in p.get("thread_colors", []):
                                tc["length_m"] = round(float(tc.get("length_m", 0.0)) * ratio_m, 1)
                                tc["raw_length"] = f"{tc['length_m']:.1f}m"
                        else:
                            p["thread_colors"] = update_image_thread_colors(int(p_st_val))
                    st.rerun()

            if not has_part_phases:
                st.info("Is part mein Wilcom Stop commands detect nahi huin. Agar aap is design ko 4-Head ya Multi-Head par chalana chahtay hain to neeche button dabayein:")
                if st.button("➕ Multi-Head Phases Enable Karein", key=f"init_phases_{p_key}", type="primary"):
                    p["phases"] = [{
                        "phase_num": 1,
                        "uid": "p_1",
                        "stops": [],
                        "total_stitches": int(p.get("stitches", 0)),
                        "block_size": 4,
                        "selected_heads": [1],
                        "start_stop": 1,
                        "end_stop": len(p.get("stops_data", [])) or 1
                    }]
                    p["mode"] = "head_4_work"
                    p["_manual_mode"] = True
                    st.rerun()
            else:
                tot_phase_st = sum(ph.get("total_stitches", 0) for ph in part_phases)
                st_diff = tot_phase_st - st_raw
                if abs(st_diff) > 10:
                    status_badge = f'<span style="color:#ef4444; font-weight:700; font-size:0.78rem;">⚠️ Phase Stitches ({tot_phase_st:,}) ≠ File Stitches ({st_raw:,}) • Party bill: {st_raw:,} st par hoga</span>'
                else:
                    status_badge = f'<span style="color:var(--accent-green); font-weight:700; font-size:0.78rem;">✅ Phase Stitches ({tot_phase_st:,}) Wilcom File Stitches se 100% Match hain</span>'
                st.markdown(f'<div style="margin-top:4px; margin-bottom:4px;">{status_badge}</div>', unsafe_allow_html=True)

                ph_to_delete = None
                for idx, ph in enumerate(part_phases):
                    ph_num = ph.get("phase_num", idx + 1)
                    ph_st = int(ph.get("total_stitches", 0))
                    b_size = int(ph.get("block_size", 4))
                    sel_heads = ph.get("selected_heads", [1]) or [1]
                    start_s = ph.get("start_stop", 1)
                    end_s = ph.get("end_stop", 1)

                    ph_ratio = len(sel_heads) / float(max(1, b_size))
                    ph_act_heads = machine_heads * ph_ratio
                    ph_frame_m = round((ph_st * (float(p.get("avg_stitch_length_mm", 5.0)) / 1000.0)) * ph_act_heads, 0)

                    st.markdown(f"""<div style="background:var(--bg-surface-elevated); border:1px solid var(--border-focus); border-radius:8px; padding:10px 14px; margin-top:8px; margin-bottom:6px;">
                    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                        <div>
                            <span style="background:rgba(59,130,246,0.15); border:1px solid var(--accent-cyan); color:var(--accent-cyan); padding:2px 8px; border-radius:4px; font-weight:800; font-size:0.78rem;">📌 Phase {ph_num}</span>
                            <strong style="color:var(--text-primary); font-size:0.88rem; margin-left:6px;">Stops {start_s}–{end_s}</strong>
                        </div>
                        <div style="display:flex; gap:12px; align-items:center; flex-wrap:wrap;">
                            <span style="font-family:'JetBrains Mono',monospace; font-weight:800; color:var(--accent-amber); font-size:0.85rem;">{ph_st:,} st</span>
                            <span style="background:rgba(16,185,129,0.15); border:1px solid var(--accent-green); color:var(--accent-green); padding:2px 8px; border-radius:4px; font-weight:800; font-size:0.78rem;">⚡ {ph_act_heads:g} / {machine_heads}H Active ({ph_ratio*100:.0f}%)</span>
                            <span style="font-family:'JetBrains Mono',monospace; color:var(--text-secondary); font-size:0.78rem;">🧵 1 Frame: <strong>{ph_frame_m:,.0f}m</strong></span>
                        </div>
                    </div>
                    </div>""", unsafe_allow_html=True)

                    c_p1, c_p2, c_p3, c_p4 = st.columns([1.3, 1.1, 1.8, 0.4])

                    ph_uid = ph.get("uid")
                    if not ph_uid:
                        ph_uid = f"{idx}_{ph.get('start_stop', 1)}_{ph.get('end_stop', 1)}"
                        ph["uid"] = ph_uid

                    with c_p1:
                        block_opts = {4: "4-Head (Block of 4)", 3: "3-Head (Block of 3)", 2: "2-Head (Double Head)", 1: "Saray Head (All)"}
                        cur_b_idx = list(block_opts.keys()).index(b_size) if b_size in block_opts else 0
                        new_b_size = st.selectbox(
                            f"Block Pattern (Phase {ph_num})",
                            options=list(block_opts.keys()),
                            format_func=lambda x: block_opts[x],
                            index=cur_b_idx,
                            key=f"bs_{p_key}_{ph_uid}",
                            label_visibility="collapsed"
                        )
                        if new_b_size != b_size:
                            ph["block_size"] = new_b_size
                            ph["selected_heads"] = [h for h in sel_heads if h <= new_b_size] or [1]
                            st.rerun()

                    with c_p2:
                        new_st_val = st.number_input(
                            f"Phase {ph_num} Stitches",
                            min_value=1,
                            max_value=10000000,
                            value=ph_st,
                            step=500,
                            key=f"ph_st_{p_key}_{ph_uid}",
                            label_visibility="collapsed",
                            help=f"Phase {ph_num} ke stitches"
                        )
                        if new_st_val != ph_st:
                            ph["total_stitches"] = new_st_val
                            st.rerun()

                    with c_p3:
                        if b_size > 1:
                            head_cols = st.columns(b_size)
                            new_sel = []
                            for h_i in range(1, b_size + 1):
                                with head_cols[h_i - 1]:
                                    is_ticked = (h_i in sel_heads)
                                    chk_val = st.checkbox(
                                        f"H{h_i}",
                                        value=is_ticked,
                                        key=f"hchk_{p_key}_{ph_uid}_{h_i}",
                                        help=f"Tick karein agar Phase {ph_num} mein Head {h_i} chalna hai"
                                    )
                                    if chk_val:
                                        new_sel.append(h_i)
                            if not new_sel:
                                new_sel = [1]
                            if sorted(new_sel) != sorted(sel_heads):
                                ph["selected_heads"] = sorted(new_sel)
                                st.rerun()
                        else:
                            st.markdown(f'<div style="font-size:0.80rem; color:var(--text-secondary); padding-top:6px;">✅ Saray {machine_heads} Heads Active</div>', unsafe_allow_html=True)

                    with c_p4:
                        if len(part_phases) > 1:
                            if st.button("✕", key=f"del_ph_{p_key}_{ph_uid}", help=f"Remove Phase {ph_num}"):
                                ph_to_delete = idx

                if ph_to_delete is not None:
                    part_phases.pop(ph_to_delete)
                    for n_i, n_ph in enumerate(part_phases):
                        n_ph["phase_num"] = n_i + 1
                    st.rerun()

                st.markdown("<div style='margin-top:6px;'></div>", unsafe_allow_html=True)
                act_c1, act_c2, act_c3 = st.columns([1.5, 1.5, 1.5])
                with act_c1:
                    if st.button("➕ Naya Phase Add Karein", key=f"add_ph_{p_key}", use_container_width=True):
                        last_end = part_phases[-1].get("end_stop", len(part_phases)) if part_phases else 0
                        part_phases.append({
                            "phase_num": len(part_phases) + 1,
                            "stops": [],
                            "total_stitches": 10000,
                            "block_size": 4,
                            "selected_heads": [1],
                            "start_stop": last_end + 1,
                            "end_stop": last_end + 1,
                            "uid": f"custom_{len(part_phases)+1}"
                        })
                        st.rerun()
                with act_c2:
                    if st.button("🔄 Wilcom Defaults Reset", key=f"reset_ph_{p_key}", use_container_width=True):
                        if p.get("stops_data"):
                            s_data = p.get("stops_data", [])
                            new_phases = []
                            curr_ph = {
                                "phase_num": 1,
                                "stops": [],
                                "total_stitches": 0,
                                "block_size": 4,
                                "selected_heads": [1],
                                "start_stop": s_data[0]["stop_num"] if s_data else 1,
                                "end_stop": 1,
                                "uid": "p_1"
                            }
                            for s in s_data:
                                if s["is_stop_cmd"] and curr_ph["stops"]:
                                    curr_ph["end_stop"] = curr_ph["stops"][-1]["stop_num"]
                                    new_phases.append(curr_ph)
                                    curr_ph = {
                                        "phase_num": len(new_phases) + 1,
                                        "stops": [s],
                                        "total_stitches": s["stitches"],
                                        "block_size": 4,
                                        "selected_heads": [1],
                                        "start_stop": s["stop_num"],
                                        "end_stop": s["stop_num"],
                                        "uid": f"p_{len(new_phases)+1}"
                                    }
                                else:
                                    curr_ph["stops"].append(s)
                                    curr_ph["total_stitches"] += s["stitches"]
                                    curr_ph["end_stop"] = s["stop_num"]
                            if curr_ph["stops"]:
                                new_phases.append(curr_ph)
                            p["phases"] = new_phases
                        else:
                            p["phases"] = [{
                                "phase_num": 1,
                                "stops": [],
                                "total_stitches": int(p.get("stitches", 0)),
                                "block_size": 4,
                                "selected_heads": [1],
                                "start_stop": 1,
                                "end_stop": 1,
                                "uid": "p_1"
                            }]
                        st.rerun()
                with act_c3:
                    if st.button("🗑️ Phases Band Karein", key=f"clear_ph_{p_key}", use_container_width=True):
                        if p.get("phases"):
                            p["_backup_phases"] = list(p.get("phases", []))
                        p["phases"] = []
                        p["mode"] = "1_rep_all"
                        p["_manual_mode"] = True
                        st.rerun()

if to_delete and to_delete in st.session_state.parts:
    st.session_state.deleted_parts.add(to_delete)
    del st.session_state.parts[to_delete]
    st.rerun()

# ═══════════════════════════════════════════════════════════════════════════
# AGGREGATE CALCULATIONS & PRODUCTION PIPELINE
# ═══════════════════════════════════════════════════════════════════════════
total_suit_stitches, total_suit_sequins, total_suit_bobbin_m, colors_dict = aggregate_suit_parts(
    st.session_state.parts,
    include_boring=False,
    default_heads=machine_heads,
    base_colors=base_colors_count
)

results = calculate_full_production(
    total_suit_stitches=total_suit_stitches,
    total_suit_bobbin_m=total_suit_bobbin_m,
    colors_dict=colors_dict,
    machine_heads=machine_heads,
    base_colors_count=base_colors_count,
    num_pieces=num_pieces,
    lots_count=lots_count,
    cone_capacity_val=cone_capacity_val,
    cone_unit=cone_unit,
    waste_pct=waste_pct,
    stitch_rate=stitch_rate,
    cone_price=DEFAULT_CONE_PRICE,
    machine_rpm=machine_spm,
    shift_hours=DEFAULT_SHIFT_HOURS,
    parts=st.session_state.parts,
    bobbin_cone_capacity_val=float(st.session_state.get("bobbin_cone_cap", 10000.0))
)

cone_rows = results["cone_rows"]
if cone_rows:
    df_cones = pd.DataFrame(cone_rows).sort_values("Kul Cones (🧵)", ascending=False)
else:
    df_cones = pd.DataFrame()

total_order_cones = results["total_order_cones"]
total_common_cones = results["total_common_cones"]
total_same_cones = results["total_same_cones"]
suits_per_base_color = results["suits_per_base_color"]
total_runs = results["total_runs"]
shifts_needed = results["shifts_needed"]
days_needed = results["days_needed"]
piece_rate = results["piece_rate"]
total_order_amount = results["total_order_amount"]
part_runs = results.get("part_runs_details", {})

# Bukram / Backing Material
frame_length_m = results.get("frame_length_m", 0.0)
total_bukram_m = results.get("total_bukram_m", 0.0)
bukram_rolls_int = results.get("bukram_rolls_int", 0)
bukram_cost_suit = results.get("bukram_cost_suit", 0.0)
bukram_cost_order = results.get("bukram_cost_order", 0.0)

# Bobbin / Khicha (Exact industrial metric: grams + kg + cones)
bobbin_grams = results.get("bobbin_grams", 0.0)
bobbin_kg = results.get("bobbin_kg", 0.0)
bobbin_cones = results.get("bobbin_cones", 0)
total_order_bobbin_m = results.get("order_bobbin_m", 0.0)
b_clr_label = str(st.session_state.get("bobbin_color", "White (Sufaid)"))
bobbin_cost_suit = results.get("bobbin_cost_suit", 0.0)
bobbin_cost_order = results.get("bobbin_cost_order", 0.0)

# Needle Bar Sequence Map
needle_bar_map = results.get("needle_bar_map", [])

# Real Machine Floor Timing
real_total_hours = results.get("real_total_hours", 0.0)
real_shifts = results.get("real_shifts", shifts_needed)
real_days = results.get("real_days", days_needed)
color_change_loss_mins = results.get("color_change_loss_mins", 0.0)
frame_change_loss_mins = results.get("frame_change_loss_mins", 0.0)

# Costing & Net Profit (Munafa)
dhaaga_cost_suit = results.get("dhaaga_cost_suit", 0.0)
dhaaga_cost_order = results.get("dhaaga_cost_order", 0.0)
total_cost_per_suit = results.get("total_cost_per_suit", 0.0)
total_order_cost = results.get("total_order_cost", 0.0)
net_profit_per_suit = results.get("net_profit_per_suit", 0.0)
total_order_profit = results.get("total_order_profit", 0.0)
other_cost_per_suit = results.get("other_cost_per_suit", 40.0)
other_cost_order = round(other_cost_per_suit * num_pieces, 2)


def format_whatsapp_row(r) -> str:
    code = str(r.get("Code", "")).strip()
    desc = str(r.get("Description", "")).strip()
    is_same = r.get("Is_Same", False)

    raw_chk = r.get("Check_Code")
    chk = ""
    if raw_chk is not None and not pd.isna(raw_chk):
        c_str = str(raw_chk).strip()
        if c_str.lower() not in ("none", "nan", "null", ""):
            chk = c_str

    k_cones = 0
    keys = r.index if hasattr(r, "index") else r.keys()
    for col in keys:
        if "Kul Cones" in str(col):
            k_cones = r[col]
            break

    # Clean description from redundant "(Check: ...)" if present
    desc_clean = re.sub(r'\(Check:[^\)]+\)', '', desc).strip()

    if not desc_clean or desc_clean.lower() == code.lower() or desc_clean.lower() in ("none", "n/a", "-"):
        label = code
    elif code.lower() in desc_clean.lower():
        label = desc_clean
    else:
        label = f"{code} ({desc_clean})" if desc_clean else code

    chk_suffix = f" (Check: {chk})" if chk else ""

    if is_same:
        m_per = re.search(r'(\d+)\s*Cones', str(r.get("Per Color Cones", "")))
        per_note = f" ({m_per.group(1)}/color)" if m_per else ""
        return f"• *{label}:* {k_cones} Cones{per_note}{chk_suffix}"
    else:
        return f"• *{label}:* {k_cones} Cones{chk_suffix}"


# KPI Metric Cards Grid (Monochromatic Industrial Palette)
lot_display_title = f"Total {lots_disp:g} Lots" if abs(lots_disp - 1.0) > 0.001 else "Poori Lot"
st.markdown(f"""
<div class="kpi-grid">
    <div class="kpi-card featured">
        <div class="kpi-label">🧵 Kul Dhaaga Cones</div>
        <div class="kpi-value">{total_order_cones} Cones</div>
        <div class="kpi-subtext">Common: {total_common_cones} | Same: {total_same_cones}</div>
    </div>
    <div class="kpi-card">
        <div class="kpi-label">💵 1 Suit Rate (PKR)</div>
        <div class="kpi-value">Rs {piece_rate:,.2f}</div>
        <div class="kpi-subtext">Stitch Rate: Rs {stitch_rate:.2f} / 1k st</div>
    </div>
    <div class="kpi-card">
        <div class="kpi-label">📦 {lot_display_title} ka Bill</div>
        <div class="kpi-value">Rs {total_order_amount:,.0f}</div>
        <div class="kpi-subtext">{num_pieces} Suits ({lots_disp:g} Lots)</div>
    </div>
    <div class="kpi-card">
        <div class="kpi-label">📜 Bukram / Paper</div>
        <div class="kpi-value">{bukram_rolls_int} Rolls</div>
        <div class="kpi-subtext">{total_bukram_m:,.0f}m (Frame: {frame_length_m:.1f}m)</div>
    </div>
    <div class="kpi-card">
        <div class="kpi-label">🧵 Bobbin / Khicha</div>
        <div class="kpi-value">{bobbin_cones} Cones</div>
        <div class="kpi-subtext">~{bobbin_kg:.2f} kg ({bobbin_grams:,.0f}g) • {b_clr_label}</div>
    </div>
    <div class="kpi-card">
                <div class="kpi-label">⏱️ Factory Shifts</div>
        <div class="kpi-value">~{real_shifts} Shifts</div>
        <div class="kpi-subtext">~{real_days} Din ({real_total_hours}h @ {machine_spm} SPM)</div>
    </div>
</div>
""", unsafe_allow_html=True)

# ═══════════════════════════════════════════════════════════════════════════
# TABS ARCHITECTURE (STORE REQUISITION, MACHINE FLOOR & COSTING)
# ═══════════════════════════════════════════════════════════════════════════
tab_store, tab_floor, tab_costing = st.tabs([
    "📦 Store Requisition (Dhaaga & Bukram)",
    "⚙️ Machine Floor & Operator Card",
    "💰 Costing, Munafa & Job Card"
])

# Prepare PDF Data early for downloads
raw_design_name = st.session_state.get("suit_design_name", "").strip() or "Design"
safe_design_prefix = re.sub(r'[\\/*?:"<>|]', '_', raw_design_name).strip()
safe_design_prefix = re.sub(r'\s+', '_', safe_design_prefix).strip('_')
if not safe_design_prefix:
    safe_design_prefix = "Design"

pdf_parts_list = []
for h, p in st.session_state.parts.items():
    st_raw = int(round(p.get('stitches', 0)))
    p_det = part_runs.get(h, {})
    pdf_parts_list.append({
        "name": p.get("design_name") or p.get("filename") or p.get("file_name") or "Part",
        "setting": p_det.get("badge", ""),
        "wilcom_st": st_raw,
        "repeat": float(p.get("repeat", 1.0)),
        "suit_st": p_det.get("suit_stitches", st_raw),
        "rate": float(p_det.get("rate_per_piece", 0.0))
    })

pdf_cones_list = []
for _, r in df_cones.iterrows():
    pdf_cones_list.append({
        "needle": r.get("Sooi #", r.get("Needle", "")),
        "code": r.get("Code", ""),
        "desc": r.get("Description", ""),
        "type": "Matching (Same)" if r.get("Is_Same") else "Common",
        "suit_m": r.get("1 Suit (m)", 0.0),
        "cones": r.get("Kul Cones (🧵)", 0)
    })

bobbin_dict = {
    "color": b_clr_label,
    "cones": bobbin_cones,
    "meters": total_order_bobbin_m,
    "kg": bobbin_kg
}

bukram_dict = {
    "rolls": bukram_rolls_int,
    "meters": total_bukram_m,
    "frame_len": frame_length_m
}

job_card_pdf_bytes = generate_job_card_pdf(
    design_name=raw_design_name,
    num_pieces=num_pieces,
    lots_count=lots_disp,
    machine_heads=machine_heads,
    base_colors_count=base_colors_count,
    suits_per_base_color=suits_per_base_color,
    total_suit_stitches=total_suit_stitches,
    stitch_rate=stitch_rate,
    piece_rate=piece_rate,
    total_order_amount=total_order_amount,
    cone_capacity_val=cone_capacity_val,
    cone_unit=cone_unit,
    waste_pct=waste_pct,
    shifts_needed=real_shifts,
    days_needed=real_days,
    total_runs=total_runs,
    parts_data=pdf_parts_list,
    cones_data=pdf_cones_list,
    total_order_cones=total_order_cones,
    bobbin_data=bobbin_dict,
    bukram_data=bukram_dict
)

# ───────────────────────────────────────────────────────────────────────────
# TAB 1: STORE REQUISITION (DHAAGA, BUKRAM & BOBBIN)
# ───────────────────────────────────────────────────────────────────────────
with tab_store:
    st.markdown(f"""
    <div style="background:var(--bg-surface-elevated); border:1px solid var(--border-main); border-radius:8px; padding:10px 14px; margin-bottom:12px; font-size:0.83rem; color:var(--text-secondary); display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
        <div>
            <strong style="color:var(--text-primary); font-size:0.88rem;">📦 Store Issue Summary:</strong>
            <span style="margin-left:8px;">🧵 <strong>Dhaaga:</strong> {total_order_cones} Cones</span>
            <span style="margin-left:12px;">🧵 <strong>Bobbin:</strong> {bobbin_cones} Cones (~{bobbin_kg:.2f} kg)</span>
            <span style="margin-left:12px;">📜 <strong>Bukram/Paper:</strong> {bukram_rolls_int} Rolls ({total_bukram_m:,.0f}m)</span>
            {f'<span style="margin-left:12px;">✨ <strong>Sitara / Sequins:</strong> {total_suit_sequins:,} / suit (~{total_suit_sequins * num_pieces:,.0f} Order)</span>' if total_suit_sequins > 0 else ''}
        </div>
        <div>
            <span>Order: <strong>{num_pieces} Suits</strong> ({lots_disp:g} Lots) | Machine: <strong>{machine_heads}H</strong> | <strong>{total_runs} Repeats</strong></span>
        </div>
    </div>
    """, unsafe_allow_html=True)

    if not df_cones.empty:
        table_html = """<div class="table-container">
        <table class="modern-table">
        <thead>
        <tr>
        <th style="width:50px;">Sooi #</th>
        <th>Dhaaga Code</th>
        <th>Shade Name</th>
        <th>Qisam (Category)</th>
        <th style="text-align:right;">1 Suit (m)</th>
        <th style="text-align:right;">1 Cone / Suit</th>
        <th>Har Color ki Cones</th>
        <th style="color:var(--accent-amber); text-align:right;">Kul Cones (🧵)</th>
        <th>Formula / Detail</th>
        </tr>
        </thead>
        <tbody>"""

        for _, r in df_cones.iterrows():
            is_same = r.get("Is_Same", False)
            badge_html = f'<span class="badge-tag same">Matching (Same)</span>' if is_same else f'<span class="badge-tag standard">Common</span>'

            chk_raw = r.get("Check_Code")
            chk_valid = (chk_raw is not None and not pd.isna(chk_raw) and str(chk_raw).strip().lower() not in ("none", "nan", "null", ""))
            chk_badge = f' <span style="background:rgba(245,158,11,0.18); color:var(--accent-amber); border:1px solid rgba(245,158,11,0.45); font-size:0.72rem; padding:2px 7px; border-radius:4px; font-weight:800; margin-left:6px;" title="Sample / Check Shirt">Check: {html.escape(str(chk_raw))}</span>' if chk_valid else ""

            table_html += f"""<tr>
            <td style="font-family:'JetBrains Mono',monospace; color:var(--text-muted); font-weight:700;">N#{r['Needle']}</td>
            <td style="font-weight:700; color:var(--text-primary); font-family:'JetBrains Mono',monospace;">{html.escape(str(r['Code']))}{chk_badge}</td>
            <td><strong>{html.escape(str(r['Description']))}</strong></td>
            <td>{badge_html}</td>
            <td style="font-family:'JetBrains Mono',monospace; text-align:right;">{r['1 Suit (m)']} m</td>
            <td style="font-family:'JetBrains Mono',monospace; color:var(--text-secondary); text-align:right;">{r['Cones / Suit']:.4f}</td>
            <td style="font-weight:600;">{html.escape(str(r['Per Color Cones']))}</td>
            <td style="font-weight:900; color:var(--accent-amber); font-family:'JetBrains Mono',monospace; font-size:0.95rem; text-align:right;">{r['Kul Cones (🧵)']} 🧵</td>
            <td style="color:var(--text-secondary); font-size:0.75rem;">{html.escape(str(r['Formula / Note']))}</td>
            </tr>"""

        table_html += """</tbody></table></div>"""
        st.markdown(table_html, unsafe_allow_html=True)

        # WhatsApp simple dhaaga order text (Sirf Dhaaga & Cones)
        b_clean_clr = "White" if "white" in b_clr_label.lower() else ("Black" if "black" in b_clr_label.lower() else (b_clr_label.split()[0] if b_clr_label.split() else "White"))
        lot_txt = f"({lots_disp:g} Lots)" if abs(lots_disp - 1.0) > 0.001 else "(1 Lot)"
        store_summary_text = f"🧵 *DHAAGA ORDER — {raw_design_name}*\n"
        store_summary_text += f"Order: *{num_pieces} Suits* {lot_txt}\n\n"
        for _, r in df_cones.iterrows():
            store_summary_text += f"{format_whatsapp_row(r)}\n"
        store_summary_text += f"\n*Total Dhaaga:* *{total_order_cones} Cones*\n"
        if bobbin_cones > 0:
            store_summary_text += f"*Bobbin:* *{bobbin_cones} Cones* ({b_clean_clr})"

        wa_encoded = urllib.parse.quote(store_summary_text)
        wa_direct_url = f"https://api.whatsapp.com/send?text={wa_encoded}"

        col_d1, col_d2, col_d3, col_d4 = st.columns([1.5, 1.3, 1.4, 1.0])
        with col_d1:
            st.markdown(f'<a href="{wa_direct_url}" target="_blank" class="wa-direct-btn">📲 Direct WhatsApp Bhejein</a>', unsafe_allow_html=True)
        with col_d2:
            dhaaga_txt_filename = f"{safe_design_prefix}_WhatsApp_Store_{num_pieces}_suits.txt"
            st.download_button(
                f"📋 Msg Copy Karein ({safe_design_prefix}.txt)",
                store_summary_text,
                dhaaga_txt_filename,
                "text/plain",
                use_container_width=True,
                key="btn_dl_dhaaga_txt_tab1"
            )
        with col_d3:
            st.download_button(
                f"🖨️ Job Card (PDF Print)",
                job_card_pdf_bytes,
                f"{safe_design_prefix}_Job_Card_{num_pieces}_suits.pdf",
                "application/pdf",
                use_container_width=True,
                key="btn_dl_pdf_tab1"
            )
        with col_d4:
            dhaaga_csv_filename = f"{safe_design_prefix}_Dhaaga_{num_pieces}_suits.csv"
            st.download_button(
                f"📥 Excel (CSV)",
                df_cones.to_csv(index=False).encode("utf-8-sig"),
                dhaaga_csv_filename,
                "text/csv",
                use_container_width=True,
                key="btn_dl_csv_tab1"
            )

        with st.expander("👁️ WhatsApp Message Preview (Single-Click Copy)", expanded=False):
            st.code(store_summary_text, language="markdown")
    else:
        st.info("💡 Abhi koi dhaaga list mojood nahi hai.")

# ───────────────────────────────────────────────────────────────────────────
# TAB 2: MACHINE FLOOR & OPERATOR CARD
# ───────────────────────────────────────────────────────────────────────────
with tab_floor:
    # 1. Needle Bar Sequence Map (1 to 15)
    st.markdown(f"""
    <div style="background:var(--bg-surface); border:1px solid var(--border-main); border-radius:9px; padding:12px 14px; margin-bottom:12px;">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
            <div>
                <div style="font-size:0.86rem; font-weight:800; text-transform:uppercase; color:var(--accent-amber);">🪡 Needle Bar Sequence Map (Sooi 1 se 15 Setup Card)</div>
                <div style="font-size:0.75rem; color:var(--text-secondary); margin-top:2px;">Machine operator k liye reference: Kis sooi par konsa dhaaga, tilla, matching shade ya churi lagegi.</div>
            </div>
            <div style="font-family:'JetBrains Mono',monospace; font-size:0.8rem; font-weight:800; background:var(--bg-surface-elevated); border:1px solid var(--border-main); border-radius:6px; padding:4px 10px;">
                Active Needles: {len(needle_bar_map)}
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    needle_table_html = """<div class="table-container">
    <table class="modern-table">
    <thead>
    <tr>
    <th style="width:55px; text-align:center;">Sooi #</th>
    <th>Dhaaga Code</th>
    <th>Shade Description</th>
    <th>Tooling / Qisam</th>
    <th>Check Shirt (Sample)</th>
    <th style="text-align:right;">1 Suit Usage</th>
    <th style="text-align:right;">Kul Cones</th>
    </tr>
    </thead>
    <tbody>"""

    for row in needle_bar_map:
        n_num = row["needle"]
        c_code = html.escape(str(row["code"]))
        c_name = html.escape(str(row["name"]))
        c_tool = row["tooling"]
        c_tool_safe = html.escape(str(c_tool))
        c_chk = row.get("check_code")
        c_m = row.get("m_1_suit", 0.0)
        c_cones = row.get("cones", 0)

        chk_badge = f'<span style="background:rgba(245,158,11,0.18); color:var(--accent-amber); border:1px solid rgba(245,158,11,0.45); font-size:0.72rem; padding:2px 7px; border-radius:4px; font-weight:800;">Check: {html.escape(str(c_chk))}</span>' if (c_chk and str(c_chk).strip().lower() not in ("none", "nan", "")) else '<span style="color:var(--text-muted); font-size:0.75rem;">—</span>'

        tool_badge = f'<span class="badge-tag standard">{c_tool_safe}</span>'
        if "tilla" in c_tool.lower():
            tool_badge = f'<span class="badge-tag double">{c_tool_safe}</span>'
        elif "same" in c_tool.lower():
            tool_badge = f'<span class="badge-tag same">{c_tool_safe}</span>'
        elif "boring" in c_tool.lower():
            tool_badge = f'<span class="badge-tag standard" style="border-color:#ef4444; color:#ef4444;">{c_tool_safe}</span>'

        needle_table_html += f"""<tr>
        <td style="text-align:center; font-family:'JetBrains Mono',monospace; font-weight:800; color:var(--accent-amber);">N#{n_num}</td>
        <td style="font-family:'JetBrains Mono',monospace; font-weight:700; color:var(--text-primary);">{c_code}</td>
        <td><strong>{c_name}</strong></td>
        <td>{tool_badge}</td>
        <td>{chk_badge}</td>
        <td style="text-align:right; font-family:'JetBrains Mono',monospace; color:var(--text-secondary);">{c_m:,.1f} m</td>
        <td style="text-align:right; font-family:'JetBrains Mono',monospace; font-weight:800; color:var(--accent-amber);">{c_cones} Cones</td>
        </tr>"""

    needle_table_html += "</tbody></table></div>"
    st.markdown(needle_table_html, unsafe_allow_html=True)

        # 2. Real Floor Timing & Downtime
    pure_stitch_hours = float(results.get("pure_stitch_hours", ((total_suit_stitches / machine_spm) * total_runs / 60.0) if machine_spm > 0 else 0))
    col_rt1, col_rt2 = st.columns([1.1, 0.9])
    with col_rt1:
        st.markdown(f"""<div style="background:var(--bg-surface); border:1px solid var(--border-main); border-radius:9px; padding:14px; box-shadow:var(--card-shadow); margin-bottom:12px;">
<div style="font-size:0.84rem; font-weight:800; text-transform:uppercase; color:var(--accent-amber); margin-bottom:8px;">⏱️ Real Machine Floor Timing & Downtime</div>
<div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-bottom:10px;">
    <div style="background:var(--bg-surface-elevated); border:1px solid var(--border-main); border-radius:7px; padding:8px 10px;">
        <div style="font-size:0.72rem; color:var(--text-muted); font-weight:700; text-transform:uppercase;">Running Speed</div>
        <div style="font-family:'JetBrains Mono',monospace; font-size:1.1rem; font-weight:800; color:var(--text-primary);">{machine_spm} SPM</div>
        <div style="font-size:0.7rem; color:var(--text-secondary);">Real Average Floor Speed (Adjustable)</div>
    </div>
    <div style="background:var(--bg-surface-elevated); border:1px solid var(--border-main); border-radius:7px; padding:8px 10px;">
        <div style="font-size:0.72rem; color:var(--text-muted); font-weight:700; text-transform:uppercase;">Pure Stitching</div>
        <div style="font-family:'JetBrains Mono',monospace; font-size:1.1rem; font-weight:800; color:var(--text-primary);">{pure_stitch_hours:.1f} Hours</div>
        <div style="font-size:0.7rem; color:var(--text-secondary);">Baghair Ruke Running Time</div>
    </div>
    <div style="background:var(--bg-surface-elevated); border:1px solid var(--border-main); border-radius:7px; padding:8px 10px;">
        <div style="font-size:0.72rem; color:var(--text-muted); font-weight:700; text-transform:uppercase;">Color Change Stop</div>
        <div style="font-family:'JetBrains Mono',monospace; font-size:1.1rem; font-weight:800; color:var(--text-primary);">{color_change_loss_mins:.0f} Mins</div>
        <div style="font-size:0.7rem; color:var(--text-secondary);">{len(needle_bar_map)} Colors × 10s × {total_runs}R</div>
    </div>
    <div style="background:var(--bg-surface-elevated); border:1px solid var(--border-main); border-radius:7px; padding:8px 10px;">
        <div style="font-size:0.72rem; color:var(--text-muted); font-weight:700; text-transform:uppercase;">Frame Takaai / Load</div>
        <div style="font-family:'JetBrains Mono',monospace; font-size:1.1rem; font-weight:800; color:var(--text-primary);">{frame_change_loss_mins:.0f} Mins</div>
        <div style="font-size:0.7rem; color:var(--text-secondary);">12 Mins × {total_runs} Repeats</div>
    </div>
</div>
<div style="background:var(--bg-surface-elevated); border-left:3px solid var(--accent-amber); border-radius:6px; padding:8px 12px; font-size:0.8rem; color:var(--text-secondary);">
    💡 <strong>Factory Standard:</strong> Theoretical machine speed (850 RPM) kabhi achieve nahi hoti; {machine_spm} SPM average speed, color change stops aur frame badalne ka waqt milakar asal shift time banta hai. Speed tabdeel karne ke liye upar <strong>Advance Settings</strong> kholein.
</div>
</div>""", unsafe_allow_html=True)

    with col_rt2:
        st.markdown(f"""<div style="background:var(--bg-surface); border:1px solid var(--border-main); border-radius:9px; padding:14px; box-shadow:var(--card-shadow); margin-bottom:12px;">
<div style="font-size:0.84rem; font-weight:800; text-transform:uppercase; color:var(--accent-amber); margin-bottom:8px;">📦 Production Schedule & Shifts</div>
<div style="background:var(--bg-surface-elevated); border:1.5px solid var(--border-focus); border-radius:8px; padding:12px; margin-bottom:10px;">
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
        <span style="font-size:0.76rem; color:var(--text-secondary); font-weight:700;">Kul Asal Floor Waqt:</span>
        <strong style="font-family:'JetBrains Mono',monospace; font-size:1.15rem; color:var(--text-primary);">{real_total_hours} Hours</strong>
    </div>
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
        <span style="font-size:0.76rem; color:var(--text-secondary); font-weight:700;">12-Hour Factory Shifts:</span>
        <strong style="font-family:'JetBrains Mono',monospace; font-size:1.25rem; color:var(--accent-amber);">{real_shifts} Shifts</strong>
    </div>
    <div style="display:flex; justify-content:space-between; align-items:center;">
        <span style="font-size:0.76rem; color:var(--text-secondary); font-weight:700;">Takhmeena Din (2 Shifts/Day):</span>
        <strong style="font-family:'JetBrains Mono',monospace; font-size:1.15rem; color:var(--text-primary);">~{real_days} Din</strong>
    </div>
</div>
<div style="font-size:0.74rem; color:var(--text-muted); line-height:1.4;">
    Total Repeats: <strong>{total_runs} Repeats</strong> • Total Suits: <strong>{num_pieces} Suits</strong> ({lots_disp:g} Lots)
</div>
</div>""", unsafe_allow_html=True)

    # 3. Parts Cut-Sheet
    parts_table_html = """<div class="table-container">
    <table class="modern-table">
    <thead>
    <tr>
    <th>Design Part</th>
    <th>Setting</th>
    <th style="text-align:right;">Wilcom Stitches (1R)</th>
    <th style="text-align:center;">Repeat</th>
    <th style="text-align:right;">1 Suit Stitches</th>
    <th style="text-align:right; color:var(--accent-amber);">1 Suit ka Rate</th>
    </tr>
    </thead>
    <tbody>"""

    for p_key, p in st.session_state.parts.items():
        dname = p.get('design_name', 'Part')
        st_raw = int(round(p.get('stitches', 0)))
        p_det = part_runs.get(p_key, {})
        p_suit_st = p_det.get("suit_stitches", st_raw)
        p_rate = p_det.get("rate_per_piece", 0.0)
        badge_text = p_det.get("badge", "")
        p_rep = float(p.get("repeat", 1.0))
        p_rep_display = f"{p_rep:g} R"

        p_btype = part_badge_types.get(p_key, "standard")
        parts_table_html += f"""<tr>
        <td><strong>{html.escape(str(dname))}</strong></td>
        <td><span class="badge-tag {p_btype}">{html.escape(str(badge_text))}</span></td>
        <td style="text-align:right; font-family:'JetBrains Mono',monospace; color:var(--text-secondary);">{st_raw:,}</td>
        <td style="text-align:center; font-family:'JetBrains Mono',monospace; font-weight:800; color:var(--accent-amber);">{p_rep_display}</td>
        <td style="text-align:right; font-family:'JetBrains Mono',monospace; font-weight:700; color:var(--text-primary);">{p_suit_st:,}</td>
        <td style="text-align:right; font-family:'JetBrains Mono',monospace; font-weight:800; color:var(--text-primary);">Rs {p_rate:,.2f}</td>
        </tr>"""

    parts_table_html += f"""<tr style="background:var(--bg-surface-elevated); font-weight:900;">
    <td colspan="4" style="color:var(--accent-amber);">KUL 1 SUIT KA RATE:</td>
    <td style="text-align:right; font-family:'JetBrains Mono',monospace; color:var(--text-primary);">{total_suit_stitches:,} st</td>
    <td style="text-align:right; font-family:'JetBrains Mono',monospace; color:var(--accent-amber); font-size:1.15rem;">Rs {piece_rate:,.2f}</td>
    </tr></tbody></table></div>"""

    st.markdown(parts_table_html, unsafe_allow_html=True)

# ───────────────────────────────────────────────────────────────────────────
# TAB 3: COSTING, MUNAFA & PRINTABLE JOB CARD
# ───────────────────────────────────────────────────────────────────────────
with tab_costing:
    col_cost1, col_cost2 = st.columns([1.2, 0.8])
    with col_cost1:
        st.markdown(f"""<div style="background:var(--bg-surface); border:1px solid var(--border-main); border-radius:9px; padding:14px; box-shadow:var(--card-shadow); margin-bottom:12px;">
<div style="font-size:0.86rem; font-weight:800; text-transform:uppercase; color:var(--accent-amber); margin-bottom:10px;">💵 1 Suit Costing vs Saaf Munafa (Net Profit)</div>
<div class="table-container" style="margin-bottom:0;">
<table class="modern-table">
<thead>
<tr>
<th>Item / Madad</th>
<th style="text-align:right;">1 Suit Laagat</th>
<th style="text-align:right;">{lot_display_title} ({num_pieces} Suits)</th>
</tr>
</thead>
<tbody>
<tr>
<td><strong>💵 Stitching Rate (Wasooli):</strong></td>
<td style="text-align:right; font-family:'JetBrains Mono',monospace; font-weight:800; color:var(--accent-amber);">Rs {piece_rate:,.2f}</td>
<td style="text-align:right; font-family:'JetBrains Mono',monospace; font-weight:800; color:var(--accent-amber);">Rs {total_order_amount:,.0f}</td>
</tr>
<tr>
<td>🧵 Dhaaga Kharach ({total_order_cones} Cones @ Rs {DEFAULT_CONE_PRICE:.0f})</td>
<td style="text-align:right; font-family:'JetBrains Mono',monospace; color:var(--text-secondary);">Rs {dhaaga_cost_suit:.2f}</td>
<td style="text-align:right; font-family:'JetBrains Mono',monospace; color:var(--text-secondary);">Rs {dhaaga_cost_order:,.0f}</td>
</tr>
<tr>
<td>🧵 Bobbin / Khicha Kharach ({bobbin_cones} Cones @ Rs {DEFAULT_BOBBIN_CONE_PRICE:.0f})</td>
<td style="text-align:right; font-family:'JetBrains Mono',monospace; color:var(--text-secondary);">Rs {bobbin_cost_suit:.2f}</td>
<td style="text-align:right; font-family:'JetBrains Mono',monospace; color:var(--text-secondary);">Rs {bobbin_cost_order:,.0f}</td>
</tr>
<tr>
<td>📜 Bukram / Paper Kharach ({bukram_rolls_int} Rolls @ Rs {DEFAULT_BUKRAM_ROLL_PRICE:.0f})</td>
<td style="text-align:right; font-family:'JetBrains Mono',monospace; color:var(--text-secondary);">Rs {bukram_cost_suit:.2f}</td>
<td style="text-align:right; font-family:'JetBrains Mono',monospace; color:var(--text-secondary);">Rs {bukram_cost_order:,.0f}</td>
</tr>
<tr>
<td>🏭 Factory Overheads / Labour / Bijli (@ Rs {other_cost_per_suit:.0f} / suit)</td>
<td style="text-align:right; font-family:'JetBrains Mono',monospace; color:var(--text-secondary);">Rs {other_cost_per_suit:.2f}</td>
<td style="text-align:right; font-family:'JetBrains Mono',monospace; color:var(--text-secondary);">Rs {other_cost_order:,.0f}</td>
</tr>
<tr style="background:var(--bg-surface-elevated); font-weight:800;">
<td>⚡ KUL DIRECT LAAGAT (Cost):</td>
<td style="text-align:right; font-family:'JetBrains Mono',monospace; font-weight:800; color:var(--text-primary);">Rs {total_cost_per_suit:.2f}</td>
<td style="text-align:right; font-family:'JetBrains Mono',monospace; font-weight:800; color:var(--text-primary);">Rs {total_order_cost:,.0f}</td>
</tr>
<tr style="background:var(--bg-surface-elevated); font-weight:900; border-top:2px solid var(--accent-amber);">
<td style="color:var(--accent-amber); font-size:0.95rem;">🌟 SAAF MUNAFA (NET PROFIT):</td>
<td style="text-align:right; font-family:'JetBrains Mono',monospace; font-weight:900; color:var(--accent-amber); font-size:1.15rem;">Rs {net_profit_per_suit:,.2f}</td>
<td style="text-align:right; font-family:'JetBrains Mono',monospace; font-weight:900; color:var(--accent-amber); font-size:1.15rem;">Rs {total_order_profit:,.0f}</td>
</tr>
</tbody>
</table>
</div>
</div>""", unsafe_allow_html=True)

    with col_cost2:
        margin_pct = (net_profit_per_suit / max(0.01, piece_rate)) * 100.0 if piece_rate > 0 else 0
        st.markdown(f"""<div style="background:var(--bg-surface); border:1px solid var(--border-main); border-radius:9px; padding:14px; box-shadow:var(--card-shadow); margin-bottom:12px;">
<div style="font-size:0.86rem; font-weight:800; text-transform:uppercase; color:var(--accent-amber); margin-bottom:8px;">💰 Munafa Summary Card</div>
<div style="background:var(--bg-surface-elevated); border:1.5px solid var(--accent-amber); border-radius:8px; padding:14px; text-align:center; margin-bottom:12px;">
    <div style="font-size:0.75rem; color:var(--text-muted); font-weight:800; text-transform:uppercase;">{lot_display_title} ka Saaf Munafa</div>
    <div style="font-size:2rem; font-weight:900; font-family:'JetBrains Mono',monospace; color:var(--accent-amber); margin:4px 0;">Rs {total_order_profit:,.0f}</div>
    <div style="font-size:0.8rem; font-weight:700; color:var(--text-secondary);">{num_pieces} Suits @ Rs {net_profit_per_suit:,.2f} / Suit</div>
</div>
<div style="display:grid; grid-template-columns:1fr 1fr; gap:8px;">
    <div style="background:var(--bg-surface-elevated); border:1px solid var(--border-main); border-radius:7px; padding:8px 10px;">
        <div style="font-size:0.7rem; color:var(--text-muted); font-weight:700; text-transform:uppercase;">Profit Margin</div>
        <div style="font-family:'JetBrains Mono',monospace; font-size:1.15rem; font-weight:800; color:var(--accent-amber);">{margin_pct:.1f}%</div>
    </div>
    <div style="background:var(--bg-surface-elevated); border:1px solid var(--border-main); border-radius:7px; padding:8px 10px;">
        <div style="font-size:0.7rem; color:var(--text-muted); font-weight:700; text-transform:uppercase;">Order Total Bill</div>
        <div style="font-family:'JetBrains Mono',monospace; font-size:1.15rem; font-weight:800; color:var(--text-primary);">Rs {total_order_amount:,.0f}</div>
    </div>
</div>
</div>""", unsafe_allow_html=True)

    # Master Job Slip Text
    master_slip_text = f"""============================================================
              EMBROIDERY JOB SLIP & FACTORY CARD
============================================================
Design Name: {raw_design_name}
Order: {num_pieces} Suits ({lots_disp:g} Lots) | Machine: {machine_heads} Heads
Base Colors: {base_colors_count} Colors ({suits_per_base_color} pcs / color) | Total Repeats: {total_runs} Repeat
Total Stitches per Suit: {total_suit_stitches:,} st | Grand Stitches: {total_suit_stitches * num_pieces:,} st
Rate / 1,000 St: Rs {stitch_rate:.2f} | 1 Piece Rate: Rs {piece_rate:,.2f}
Order Bill: Rs {total_order_amount:,.0f} | Est Net Profit: Rs {total_order_profit:,.0f}
Machine Shifts: ~{real_shifts} Shifts (~{real_days} Din @ {machine_spm} SPM)
Cone Size: {cone_capacity_val:,.0f} {cone_unit} | Wastage: {waste_pct:.0f}%
============================================================
SUIT KE PARTS (CUT-SHEET):
"""
    for h, p in st.session_state.parts.items():
        p_det = part_runs.get(h, {})
        p_suit_st = p_det.get("suit_stitches", int(round(p.get('stitches', 0))))
        p_c = p_det.get("rate_per_piece", 0.0)
        b_txt = p_det.get("badge", "")
        p_name = p.get('design_name') or p.get('filename') or 'Part'
        master_slip_text += f"- {p_name:<30} [{b_txt}]: {p_suit_st:,} st -> Rs {p_c:,.2f}\n"

    master_slip_text += f"""------------------------------------------------------------
DHAAGA & STORE REQUISITION:
"""
    if not df_cones.empty:
        for _, r in df_cones.iterrows():
            clean_line = format_whatsapp_row(r).replace("*", "")
            master_slip_text += f"{clean_line}\n"
    if bobbin_cones > 0:
        master_slip_text += f"• Bobbin/Khicha ({b_clr_label}): {bobbin_cones} Cones (~{bobbin_kg:.2f} kg / {total_order_bobbin_m:,.0f}m)\n"
    if bukram_rolls_int > 0:
        master_slip_text += f"• Bukram/Paper: {bukram_rolls_int} Rolls (~{total_bukram_m:,.0f}m / Frame: {frame_length_m:.1f}m)\n"

    master_slip_text += f"""============================================================
1 PIECE RATE: Rs {piece_rate:,.2f}  |  ORDER BILL: Rs {total_order_amount:,.0f}
KUL CONES: {total_order_cones} Cones  |  EST NET PROFIT: Rs {total_order_profit:,.0f}
============================================================
Master Signature: _______________   Store Issue: ___________
"""

    st.text_area("Master Slip Text", master_slip_text, height=180)

    whatsapp_msg = f"📋 *JOB SLIP — {raw_design_name}*\n"
    whatsapp_msg += f"📦 Order: *{num_pieces} Suits* ({lots_disp:g} Lots) | *{machine_heads} Heads* | *{base_colors_count} Shades*\n"
    whatsapp_msg += f"⚡ Stitches: *{total_suit_stitches:,}*\n"
    
    whatsapp_msg += f"⏱️ Shifts: ~{real_shifts} Shifts ({real_days} Din @ {machine_spm} SPM)\n\n"
    whatsapp_msg += "*PARTS:*\n"
    for h, p in st.session_state.parts.items():
        p_det = part_runs.get(h, {})
        b_txt = p_det.get("badge", "")
        p_name = p.get('design_name') or p.get('filename') or 'Part'
        whatsapp_msg += f"• *{p_name}* [{b_txt}]: {p_det.get('suit_stitches', 0):,} st\n"
    whatsapp_msg += "\n*DHAAGA & STORE:*\n"
    if not df_cones.empty:
        for _, r in df_cones.iterrows():
            whatsapp_msg += f"{format_whatsapp_row(r)}\n"
    if bobbin_cones > 0:
        whatsapp_msg += f"• *Bobbin/Khicha ({b_clr_label})*: *{bobbin_cones} Cones* (~{bobbin_kg:.2f} kg)\n"
    if bukram_rolls_int > 0:
        whatsapp_msg += f"• *Bukram/Paper*: *{bukram_rolls_int} Rolls* (~{total_bukram_m:,.0f}m)\n"
    whatsapp_msg += f"────────────────────────\n"
    whatsapp_msg += f"🧵 *Kul Cones:* {total_order_cones} Cones | 🔄 *Repeat:* {total_runs}"

    wa_slip_encoded = urllib.parse.quote(whatsapp_msg)
    wa_slip_url = f"https://api.whatsapp.com/send?text={wa_slip_encoded}"

    col_s1, col_s2, col_s3 = st.columns([1.5, 1.4, 1.3])
    with col_s1:
        st.markdown(f'<a href="{wa_slip_url}" target="_blank" class="wa-direct-btn">📲 Direct WhatsApp Job Slip</a>', unsafe_allow_html=True)
    with col_s2:
        st.download_button(
            f"🖨️ Job Card (PDF Print)",
            job_card_pdf_bytes,
            f"{safe_design_prefix}_Job_Card_{num_pieces}_suits.pdf",
            "application/pdf",
            use_container_width=True,
            key="btn_dl_pdf_tab3"
        )
    with col_s3:
        job_slip_filename = f"{safe_design_prefix}_Job_Slip_{num_pieces}_suits.txt"
        st.download_button(
            f"📥 Master Slip (.txt)",
            master_slip_text,
            job_slip_filename,
            "text/plain",
            use_container_width=True,
            key="btn_dl_slip_txt_tab3"
        )
