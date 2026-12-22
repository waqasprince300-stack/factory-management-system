"""
Document & Image Parsers for Wilcom Worksheets.
Extracts stitches, dimensions, repeats, bobbin, sequins, and thread table.
Auto-detects:
- Multi-color repeat grouping (e.g. 9 Head / 4 Head)
- Size-split / Double repeat (e.g. S, M, L)
"""

import io
import re
import pdfplumber
from PIL import Image, ImageOps
from core.config import MAX_PDF_PAGES, FEET_TO_METERS, YARDS_TO_METERS, DOUBLE_HEAD_WIDTH_THRESHOLD_MM
from core.security import sanitize_filename


def parse_repeat_token(token: str) -> float:
    """Helper to convert token string into repeat float value (supports half, double, quarter, 1/2, 1/4)."""
    t = str(token or "").strip().lower()
    if not t:
        return 1.0

    # Compound: 1+half, 1 + half, 1 and half, 1+1/2, 2+half
    m = re.match(r'^(\d+)\s*(?:\+|\band\b|\s)\s*(?:half|1/2)$', t)
    if m:
        return float(m.group(1)) + 0.5

    m = re.match(r'^(\d+)\s*(?:\+|\band\b|\s)\s*(?:quarter|1/4)$', t)
    if m:
        return float(m.group(1)) + 0.25

    if t in ("half", "1/2", ".5", "0.5"):
        return 0.5
    if t in ("double", "2"):
        return 2.0
    if t in ("quarter", "1/4", ".25", "0.25"):
        return 0.25

    try:
        val = float(t)
        if val > 0:
            return val
    except ValueError:
        pass
    return 1.0


def extract_repeat_from_text(text: str) -> float:
    """
    Extracts repeat count from text (e.g. '1+Half R', '[7 R]', '(7 R)', '{7 R}', '7 R', '7 Repeat', 'Repeat: 7', '7 rpeat', 'Half R', '0.5 R', 'Double Repeat').
    Supports compound fractions (1+half, 2+half, 1+1/2), prefix notation, square brackets, parentheses, curly braces, and unbracketed word boundaries.
    """
    t = str(text or "")
    # Strip Wilcom zoom/version metadata so e.g. 'Zoom: 0.50' or 'Zoom: 0.25' never falsely triggers Half/Quarter repeat
    t_clean = re.sub(r'\bzoom\s*:\s*[\d\.]+', '', t, flags=re.I)

    # 1. Direct compound detection (e.g. '1+Half', '1 + half', '7+Half R', '1 and half', '1 1/2 R', '1-1/2 R')
    # Only allow space/hyphen compound joiner before explicit '1/2' or require '+'/'and' before 'half' (prevents 'G2540 Half R' -> 2540.5!)
    m = re.search(r'(?<!\d)(\d{1,2})\s*(?:\+|\band\b)\s*(?:half|1/2)\b(?:\s*(?:-?\s*r[a-z]*|x|times)\b)?', t_clean, re.I)
    if not m:
        m = re.search(r'(?<!\d)(\d{1,2})\s*(?:\+|-|\band\b|\s)\s*(?:1/2)\s*(?:-?\s*r[a-z]*|x|times)?\b', t_clean, re.I)
    if m:
        return float(m.group(1)) + 0.5

    m = re.search(r'(?<!\d)(\d{1,2})\s*(?:\+|\band\b)\s*(?:quarter|1/4)\b(?:\s*(?:-?\s*r[a-z]*|x|times)\b)?', t_clean, re.I)
    if not m:
        m = re.search(r'(?<!\d)(\d{1,2})\s*(?:\+|-|\band\b|\s)\s*(?:1/4)\s*(?:-?\s*r[a-z]*|x|times)?\b', t_clean, re.I)
    if m:
        return float(m.group(1)) + 0.25

    # 2. Prefix pattern: Repeat: 7, Repeats: 1.5, Repeat 1+half, Rpeat: 7, Rpt: 2
    m = re.search(r'\b(?:repeat|repeats|rpeat|rpeats|rpt|rpts|rep|reps)\s*[:=\-]?\s*(\d+(?:\.\d+)?(?:\s*\+\s*(?:half|1/2|quarter|1/4))?|\bhalf\b|\bdouble\b|\bquarter\b)(?!\s*[-]?\s*(?:head|heads|h\b))', t_clean, re.I)
    if m:
        return parse_repeat_token(m.group(1))

    # 3. Bracketed pattern: [7 R], (7 R), {7 R}, [Half R], [1.5 R], [0.5 R], (2 R), [1R]
    # Suffix is strictly required for digits so that color codes/IDs like (104), (288), (60) are not matched as repeats!
    # Head specifications like (Double Head), [Half Head] must NOT be matched as repeats!
    m = re.search(r'[\[\(\{]\s*(?:(\d+(?:\.\d+)?)\s*-?\s*(?:r[a-z]*|x|times|chakkar|chaker)\b|(\bhalf\b|\bdouble\b|\bquarter\b|1/2|1/4)(?!\s*[-]?\s*(?:head|heads|h\b))(?:\s*-?\s*(?:r[a-z]*|x|times|chakkar|chaker)\b)?)\s*[\]\)\}]', t_clean, re.I)
    if m:
        token = (m.group(1) or m.group(2)).lower()
        if token in ("half", "1/2"):
            return 0.5
        if token in ("double",):
            return 2.0
        if token in ("quarter", "1/4"):
            return 0.25
        val = parse_repeat_token(token)
        if 0 < val <= 100:
            return val

    # 4. Unbracketed suffix: 7 R, 7-R, 7R, 2rpt, 2 rpI, 1.5 R, 0.5 R, 7 Repeat, Half R, Double R
    # Words like 'Double Head' must NOT match 'double' as a repeat; reject huge design/shade numbers like 1111-R (>50)
    for m in re.finditer(r'\b(\d+(?:\.\d+)?|\bhalf\b|\bdouble\b|\bquarter\b|1/2|1/4)\s*(?:-?\s*(?:r|rpt|rpts|rep|reps|rpi|rpl|repeat|repeats|rpeat|rpeats|rept|times|chakkar|chaker)\b|x\b)', t_clean, re.I):
        token = m.group(1).lower()
        if token in ("half", "1/2"):
            return 0.5
        if token in ("double",):
            return 2.0
        if token in ("quarter", "1/4"):
            return 0.25
        val = parse_repeat_token(token)
        if 0 < val <= 50:
            return val

    # 5. Standalone double / half / quarter repeat words:
    # Explicit 'double repeat' only - standalone 'double' or 'double head' is a machine head tag, NOT repeat multiplier!
    if re.search(r'(?<!\d)(?<!\+)\bdouble\s+(?:repeat|rpeat|rpt|rpts|rep|chaker|chakkar)\b', t_clean, re.I):
        return 2.0
    if re.search(r'(?<!\d)(?<!\+)\b(?:half|0\.5)\b(?!\s*[-]?\s*(?:head|heads|h\b))', t_clean, re.I):
        return 0.5
    if re.search(r'(?<!\d)(?<!\+)\b(?:quarter|0\.25)\b(?!\s*[-]?\s*(?:head|heads|h\b))', t_clean, re.I):
        return 0.25

    return 1.0


def extract_part_attributes(name: str, repeat: float = 1.0, width_mm: float = 0.0) -> dict:
    """
    Extracts size split, multi-color head tags, and double repeat flags from design/file name:
    - Multi-color repeat: e.g. '(9 H)', '(4 Head)' -> tag_heads=9/4, is_multi_color_repeat=True
    - Size split: e.g. '(S)', '(M)', '(L)' -> size_tag='S'/'M'/'L', is_size_split=True, is_double_repeat=True
    - Double repeat / Double Head: width > 400mm, 2 R, 14H, 15H, 'double', or size split
    """
    target = str(name or "")

    # 1. Size split in brackets: (S), (M), (L)
    size_m = re.search(r'[\[\(\{]\s*([sml])\s*[\]\)\}]', target, re.I)
    size_tag = size_m.group(1).upper() if size_m else None

    # 2. Head tag in brackets or word: (9 H), [9 H], (4 Head), 9H, 4H, 14H, 4-Head
    head_m = re.search(r'[\[\(\{]\s*(\d+)[\s-]*(?:h|head|heads)\b', target, re.I)
    if not head_m:
        head_m = re.search(r'\b(\d+)[\s-]*(?:h|head|heads)\b', target, re.I)
    tag_heads = int(head_m.group(1)) if head_m else None

    is_size_split = bool(size_tag)
    # Multi-color repeat tag: heads between 2 and 12 (not half heads 14/15/16)
    is_multi_color_repeat = bool(tag_heads and tag_heads in range(2, 13) and not is_size_split)

    # Double repeat / Double Head: width > 450mm, 2 R, 14H, 15H, 16H, 'double', 'DH', 'D/H', or size split (S, M, L)
    is_double_repeat = (
        (repeat >= 2.0) or
        (width_mm > DOUBLE_HEAD_WIDTH_THRESHOLD_MM) or
        is_size_split or
        bool(re.search(r'\b(double[\s-]*heads?|double|d[\s/_-]*h|12[\s-]*h(?:ead)?|14[\s-]*h(?:ead)?|15[\s-]*h(?:ead)?|16[\s-]*h(?:ead)?|18[\s-]*h(?:ead)?)\b', target, re.I))
    )

    return {
        "size_tag": size_tag,
        "tag_heads": tag_heads,
        "is_size_split": is_size_split,
        "is_multi_color_repeat": is_multi_color_repeat,
        "is_double_repeat": is_double_repeat
    }


def extract_dual_shade(raw_code: str, raw_name: str) -> tuple[str, str, str | None]:
    """
    Detects dual shade codes (e.g. '4118-3152', '4118/3152', '4118 - 3152')
    where digitizers specify two shade numbers:
    - 1st number is the Main Color (auto-picked for 100% thread/cone calculation).
    - 2nd number is for 1 Check Shirt / sample piece.
    Returns: (main_code, clean_name, check_code)
    """
    raw_c = str(raw_code or "").strip()
    raw_n = str(raw_name or "").strip()
    combined = f"{raw_c} {raw_n}".strip()

    # Pattern 1: Pure digits separated by - or / (e.g. 4118-3152, 4118 - 3152, 4118/3152)
    m = re.search(r'\b(\d{2,6})\s*[-/]\s*(\d{2,6})\b', combined)
    if not m:
        # Pattern 2: Slash between alphanumeric shade codes containing digits (e.g. M4118/M3152, never words like 'Black/Gold')
        m = re.search(r'\b(?=[A-Za-z0-9]*\d)([A-Za-z0-9]{2,8})\s*/\s*(?=[A-Za-z0-9]*\d)([A-Za-z0-9]{2,8})\b', combined)

    if m:
        main_c = m.group(1)
        check_c = m.group(2)

        clean_n = re.sub(r'\b' + re.escape(m.group(0)) + r'\b', '', raw_n).strip()
        clean_n = re.sub(r'^[-/\s]+|[-/\s]+$', '', clean_n).strip()

        if clean_n and clean_n.lower() not in (raw_c.lower(), main_c.lower(), check_c.lower()):
            final_name = f"{clean_n} (Check: {check_c})"
        else:
            final_name = f"{main_c} (Check: {check_c})"

        return main_c, final_name, check_c

    # Tone-on-tone Matching Variants Normalization (e.g. 'Same' code with 'Dark', 'Up', 'Lite', 'Seq')
    # Preserves independent color identity across Wilcom worksheets (prevents collapsing 'Same Dark' into 'Same')
    if raw_c.lower() in ("same", "sane"):
        sub_m = re.search(r'\b(dark|drk|up|lite|light|lt|down|dn|dull|bright|seq|sequins|sitara|tilla|\d+)\b', raw_n, re.I)
        if sub_m and sub_m.group(1).lower() not in ("same", "sane"):
            sub_raw = sub_m.group(1).lower()
            if sub_raw in ("dark", "drk"):
                sub_tag = "Dark"
            elif sub_raw in ("lite", "light", "lt"):
                sub_tag = "Lite"
            elif sub_raw in ("down", "dn"):
                sub_tag = "Down"
            elif sub_raw in ("seq", "sequins", "sitara"):
                sub_tag = "Seq"
            else:
                sub_tag = sub_m.group(1).capitalize()
            return f"Same {sub_tag}", f"Same {sub_tag}", None
        return "Same", "Same", None

    same_code_m = re.match(r'^(same|sane)[-_ ]+(dark|drk|up|lite|light|lt|down|dn|dull|bright|seq|sequins|sitara|tilla|\d+)$', raw_c, re.I)
    if same_code_m:
        sub_raw = same_code_m.group(2).lower()
        if sub_raw in ("dark", "drk"):
            sub_tag = "Dark"
        elif sub_raw in ("lite", "light", "lt"):
            sub_tag = "Lite"
        elif sub_raw in ("down", "dn"):
            sub_tag = "Down"
        elif sub_raw in ("seq", "sequins", "sitara"):
            sub_tag = "Seq"
        else:
            sub_tag = same_code_m.group(2).capitalize()
        return f"Same {sub_tag}", f"Same {sub_tag}", None

    return raw_c, raw_n or raw_c, None


def extract_stop_sequence_phases(full_text: str, total_thread_m: float, total_stitches: int) -> tuple[list[dict], list[dict], float]:
    """
    Extracts Stop Sequence table entries from Wilcom text and groups them into phases
    when 'Stop' commands are present.
    Returns: (stops_data, phases, avg_stitch_length_mm)
    """
    stops_data = []
    phases = []

    avg_stitch_length_mm = round((total_thread_m * 1000.0) / max(1, total_stitches), 1) if (total_thread_m > 0 and total_stitches > 0) else 5.0

    stop_seq_m = re.search(r'Stop Sequence:?\s*(.*?)(?:Sequins:|Thread usage:|\Z)', full_text, re.DOTALL | re.I)
    if not stop_seq_m:
        return stops_data, phases, avg_stitch_length_mm

    stop_text = stop_seq_m.group(1)
    pat = re.compile(r'^\s*(\d+)[\.\)]?\s+([\d,]+)\s+(.+?)(?=\n\s*\d+[\.\)]?\s+[\d,]+|\n\s*Sequins|\n\s*Thread usage|\Z)', re.MULTILINE | re.DOTALL)
    for sm in pat.finditer(stop_text):
        s_idx = int(sm.group(1))
        s_st = int(sm.group(2).replace(",", ""))
        s_rest = sm.group(3).strip()
        s_tokens = s_rest.split()
        s_code = s_tokens[0] if s_tokens else ""
        s_name = " ".join(s_tokens[1:]) if len(s_tokens) > 1 else s_code
        is_stop_cmd = bool(
            (s_tokens and s_tokens[0].lower().strip("[]():!.,") in ("stop", "pause")) or
            re.match(r'^\s*(stop|pause)\b', s_rest, re.I)
        )
        stops_data.append({
            "stop_num": s_idx,
            "stitches": s_st,
            "code": s_code,
            "name": s_name,
            "is_stop_cmd": is_stop_cmd,
            "raw": s_rest
        })

    if any(s.get("is_stop_cmd") for s in stops_data):
        curr_phase = {
            "phase_num": 1,
            "uid": f"ph_1_{stops_data[0]['stop_num'] if stops_data else 1}",
            "stops": [],
            "total_stitches": 0,
            "block_size": 4,
            "selected_heads": [1],
            "start_stop": stops_data[0]["stop_num"] if stops_data else 1,
            "end_stop": 1
        }
        for s in stops_data:
            if s["is_stop_cmd"] and curr_phase["stops"]:
                curr_phase["end_stop"] = curr_phase["stops"][-1]["stop_num"]
                phases.append(curr_phase)
                curr_phase = {
                    "phase_num": len(phases) + 1,
                    "uid": f"ph_{len(phases) + 1}_{s['stop_num']}",
                    "stops": [s],
                    "total_stitches": s["stitches"],
                    "block_size": 4,
                    "selected_heads": [1],
                    "start_stop": s["stop_num"],
                    "end_stop": s["stop_num"]
                }
            else:
                curr_phase["stops"].append(s)
                curr_phase["total_stitches"] += s["stitches"]
                curr_phase["end_stop"] = s["stop_num"]
        if curr_phase["stops"]:
            phases.append(curr_phase)

    return stops_data, phases, avg_stitch_length_mm


def _extract_page_data(p, clean_name: str, page_idx: int = 0) -> dict:
    """Extracts raw text, stitches, dimensions, and thread table from a single PDF page."""
    words = p.extract_words()
    full_text = p.extract_text(layout=False) or ""

    # Design Name
    dm = re.search(r'Design:\s*(.*?)(?:\n|$)', full_text)
    design_name = dm.group(1).strip() if dm else None

    # Stitches
    sm = re.search(r'Stitches:\s*([\d,]+)', full_text)
    stitches = int(sm.group(1).replace(",", "")) if sm else 0

    # Dimensions (Supports mm and inches conversion: 1 in = 25.4 mm)
    hm = re.search(r'Height:\s*([\d,]+(?:\.\d+)?)\s*(mm|in|inch|inches)?', full_text, re.I)
    height_mm = 0.0
    if hm:
        raw_h = float(hm.group(1).replace(",", ""))
        u_h = (hm.group(2) or "mm").lower()
        height_mm = round(raw_h * 25.4, 2) if u_h in ("in", "inch", "inches") else round(raw_h, 2)

    wm = re.search(r'Width:\s*([\d,]+(?:\.\d+)?)\s*(mm|in|inch|inches)?', full_text, re.I)
    width_mm = 0.0
    if wm:
        raw_w = float(wm.group(1).replace(",", ""))
        u_w = (wm.group(2) or "mm").lower()
        width_mm = round(raw_w * 25.4, 2) if u_w in ("in", "inch", "inches") else round(raw_w, 2)

    # Total Bobbin
    tb_m = re.search(r'(?:Total bobbin|Bobbin usage|Bobbin):\s*([\d,]+(?:\.\d+)?)\s*(m|ft|feet|yd|yards)?', full_text, re.I)
    total_bobbin_m = 0.0
    bobbin_unit = "m"
    raw_bobbin_str = ""
    if tb_m:
        raw_b = float(tb_m.group(1).replace(",", ""))
        unit_b = (tb_m.group(2) or "m").lower()
        bobbin_unit = unit_b
        raw_bobbin_str = f"{tb_m.group(1)}{tb_m.group(2) or ''}"
        if unit_b in ("ft", "feet"):
            total_bobbin_m = raw_b * FEET_TO_METERS
        elif unit_b in ("yd", "yards"):
            total_bobbin_m = raw_b * YARDS_TO_METERS
        else:
            total_bobbin_m = raw_b
    elif stitches > 0:
        total_bobbin_m = round((stitches / 1000.0) * 3.5, 1)

    # Thread Usage (Total Thread)
    tu_m = re.search(r'(?:Thread usage|Total thread|Thread):\s*([\d,]+(?:\.\d+)?)\s*(m|ft|feet|yd|yards)?', full_text, re.I)
    total_thread_m = 0.0
    thread_unit = "m"
    raw_thread_str = ""
    if tu_m:
        raw_t = float(tu_m.group(1).replace(",", ""))
        unit_t = (tu_m.group(2) or "").lower()
        thread_unit = unit_t or "m"
        raw_thread_str = f"{tu_m.group(1)}{tu_m.group(2) or ''}"
        if unit_t in ("ft", "feet"):
            total_thread_m = raw_t * FEET_TO_METERS
        elif unit_t in ("yd", "yards"):
            total_thread_m = raw_t * YARDS_TO_METERS
        else:
            total_thread_m = raw_t

    # Detect if sheet is in feet
    sheet_is_feet = (thread_unit in ("ft", "feet")) or (bobbin_unit in ("ft", "feet"))

    # Auto-detect Repeat from design name and filename (e.g. "[7 R]", "(7 R)", "Half R", "2 R")
    # In Wilcom worksheets, repeat is only specified in design title or filename, never in metadata or stop tables
    target_name = f"{design_name or ''} {clean_name}"
    repeat = extract_repeat_from_text(target_name)
    attrs = extract_part_attributes(target_name, repeat, width_mm)

    # Sequins Count (finds Sequins: anywhere on page, multi-column safe)
    seq_hdr = next((w for w in words if w["text"].lower().rstrip(":") == "sequins"), None)
    tu_hdr = next((w for w in words if "thread" in w["text"].lower() and (not seq_hdr or w["top"] > seq_hdr["top"])), None)

    sequins_total = 0
    if seq_hdr:
        max_top = tu_hdr["top"] if tu_hdr else (seq_hdr["top"] + 120)
        sq_words = [w for w in words if w["x0"] >= seq_hdr["x0"] - 8 and seq_hdr["top"] < w["top"] < max_top]
        sq_lines = []
        curr = []
        for w in sorted(sq_words, key=lambda x: (x["top"], x["x0"])):
            if not curr or abs(w["top"] - curr[0]["top"]) < 5:
                curr.append(w)
            else:
                sq_lines.append(curr)
                curr = [w]
        if curr:
            sq_lines.append(curr)

        for line in sq_lines:
            txt = " ".join(w["text"] for w in line)
            if "#" in txt and "Shape" in txt:
                continue
            m = re.search(r'^\s*(\d+)\.\s*(?:([A-Za-z]+)\s+)?([\d\.]+)\s+([\d,]+)', txt)
            if m:
                sequins_total += int(m.group(4).replace(",", ""))
            else:
                digits = re.findall(r'[\d,]+(?:\.\d+)?', txt)
                if len(digits) >= 2:
                    try:
                        sequins_total += int(digits[-1].replace(",", ""))
                    except ValueError:
                        pass

    # Thread Colors Table (Coordinate-Bounded Multi-Column Safe Extraction)
    # 1. Identify exact Thread Usage table bounds (left x0 and top y) from header ('Thread usage:' or 'N# Color Name Length')
    # Strictly prevents cross-column bleed from Stop Sequence (e.g. G2463) and wide-table needle cutoff (e.g. G2487)
    len_pattern = re.compile(r'^([\d,]+(?:\.\d+)?)\s*(ft|feet|yd|yards|m)$', re.I)
    thread_colors = []
    seen_needles = set()

    tu_table_x0 = None
    tu_table_top = None
    tu_table_x1 = None
    tu_hdr_right_x1 = None
    for w in words:
        wt_low = w["text"].lower()
        if wt_low == "length":
            same_row = [lw for lw in words if abs(lw["top"] - w["top"]) < 5.0 and lw["x0"] <= w["x0"] and lw["x0"] >= w["x0"] - 300]
            row_str = " ".join(x["text"].lower() for x in same_row)
            if "color" in row_str or "n#" in row_str or "name" in row_str:
                # Find where N# or Thread usage starts (avoid crossing into adjacent left columns)
                same_row.sort(key=lambda x: x["x0"])
                start_x = same_row[0]["x0"]
                for x in same_row:
                    if x["text"].lower().startswith("n#") or x["text"].lower() == "color":
                        start_x = x["x0"]
                        break
                tu_table_x0 = start_x - 8.0
                tu_table_top = w["top"] + 2.0
                tu_hdr_right_x1 = w["x1"]
                tu_table_x1 = w["x1"] + 30.0
                break

    if tu_table_x0 is None and tu_hdr:
        # Check line containing tu_hdr ("Thread usage:")
        same_row = [lw for lw in words if abs(lw["top"] - tu_hdr["top"]) < 5.0 and lw["x0"] >= tu_hdr["x0"] - 40]
        if same_row:
            tu_table_x0 = tu_hdr["x0"] - 10.0
            tu_table_top = tu_hdr["top"] + 2.0
            tu_hdr_right_x1 = max(x["x1"] for x in same_row)
            tu_table_x1 = tu_hdr_right_x1 + 180.0

    for w in words:
        m = len_pattern.match(w["text"])
        if not m:
            continue
        in_overflow_col = False
        if tu_table_top is not None:
            in_primary_col = (w["top"] > tu_table_top and tu_table_x0 <= w["x0"] <= tu_table_x1)
            in_overflow_col = (not in_primary_col and tu_hdr_right_x1 is not None and w["x0"] > tu_hdr_right_x1 + 10.0)
            if not in_primary_col and not in_overflow_col:
                continue

        raw_val_str = m.group(1).replace(",", "")
        try:
            length_val = float(raw_val_str)
        except ValueError:
            continue
        unit = m.group(2).lower()

        if in_overflow_col:
            left_bound = max(tu_hdr_right_x1 - 2.0, w["x0"] - 200.0)
        else:
            left_bound = tu_table_x0 if tu_table_x0 is not None else (w["x0"] - 200)
        line_left_words = [
            lw for lw in words
            if abs(lw["top"] - w["top"]) < 4.5
            and left_bound <= lw["x0"] < w["x0"]
        ]
        line_left_words.sort(key=lambda x: x["x0"])
        left_text = " ".join(lw["text"] for lw in line_left_words)

        # Skip headers / summary lines
        if any(k in left_text.lower() for k in ["total thread", "thread usage", "total bobbin", "height", "width", "stitches", "zoom", "colorway"]):
            continue

        # Match rightmost needle number and code (e.g. '6. 3156', '1. same+1128 cd', '(425) 4. 3156')
        row_match = re.search(r'^(?:.*\s)?(\d+)\.\s+(\S+)(?:\s+(.*?))?$', left_text)
        if row_match:
            needle = int(row_match.group(1))
            if in_overflow_col and not (1 <= needle <= 25):
                continue
            raw_code = row_match.group(2)
            raw_name = (row_match.group(3) or "").strip()

            if (needle, raw_code) in seen_needles:
                continue
            seen_needles.add((needle, raw_code))

            code, name, check_code = extract_dual_shade(raw_code, raw_name)

            if unit in ("ft", "feet"):
                length_m = length_val * FEET_TO_METERS
            elif unit in ("yd", "yards"):
                length_m = length_val * YARDS_TO_METERS
            else:
                length_m = length_val

            item = {
                "needle": needle,
                "code": code,
                "name": name if name else code,
                "length_m": round(length_m, 2),
                "raw_length": length_val,
                "raw_unit": unit
            }
            if check_code:
                item["check_code"] = check_code
                item["original_code"] = raw_code
            thread_colors.append(item)

    # Fallback ONLY within the explicit "Thread usage" section of text (never matches '3MM' / '5 MM')
    if not thread_colors and "thread usage" in full_text.lower():
        tu_section = full_text.lower().split("thread usage", 1)[-1]
        for footer in ["authors:", "page ", "design last saved"]:
            if footer in tu_section:
                tu_section = tu_section.split(footer)[0]
        for line_txt in tu_section.splitlines():
            m = re.search(r'^\s*(\d+)\.\s+(\S+)\s*(.*?)\s+([\d,]+(?:\.\d+)?)\s*(ft|feet|yd|yards|m)\b(?!m)', line_txt, re.I)
            if m:
                needle = int(m.group(1))
                raw_code = m.group(2).strip()
                raw_name = m.group(3).strip()
                raw_length = float(m.group(4).replace(",", ""))
                unit = m.group(5).lower()
                length_m = raw_length * FEET_TO_METERS if unit in ("ft", "feet") else (raw_length * YARDS_TO_METERS if unit in ("yd", "yards") else raw_length)
                if (needle, raw_code) not in seen_needles:
                    seen_needles.add((needle, raw_code))
                    code, name, check_code = extract_dual_shade(raw_code, raw_name)
                    item = {
                        "needle": needle,
                        "code": code,
                        "name": name if name else code,
                        "length_m": round(length_m, 2),
                        "raw_length": raw_length,
                        "raw_unit": unit
                    }
                    if check_code:
                        item["check_code"] = check_code
                        item["original_code"] = raw_code
                    thread_colors.append(item)

    if total_thread_m == 0.0 and thread_colors:
        total_thread_m = round(sum(tc["length_m"] for tc in thread_colors), 2)

    # Extract Stop Sequence & Multi-Head Phases
    stops_data, phases, avg_stitch_length_mm = extract_stop_sequence_phases(full_text, total_thread_m, stitches)

    return {
        "design_name": design_name,
        "stitches": stitches,
        "height_mm": height_mm,
        "width_mm": width_mm,
        "total_bobbin_m": round(total_bobbin_m, 2),
        "total_thread_m": round(total_thread_m, 2),
        "raw_thread_usage": raw_thread_str,
        "raw_bobbin_usage": raw_bobbin_str,
        "thread_unit": "ft" if sheet_is_feet else "m",
        "repeat": repeat,
        "is_double_repeat": attrs["is_double_repeat"],
        "size_tag": attrs["size_tag"],
        "tag_heads": attrs["tag_heads"],
        "is_size_split": attrs["is_size_split"],
        "is_multi_color_repeat": attrs["is_multi_color_repeat"],
        "sequins_total": sequins_total,
        "thread_colors": thread_colors,
        "stops_data": stops_data,
        "phases": phases,
        "avg_stitch_length_mm": avg_stitch_length_mm
    }


def parse_wilcom_pdf(file_bytes: bytes, filename: str) -> list[dict]:
    """
    Parses a Wilcom production sheet PDF.
    Supports multi-page PDFs:
    - Multiple distinct design parts in a single PDF (e.g. Page 1 Front, Page 2 Bazzo, Page 3 Gala).
    - Thread list overflow onto Page 2 / 3 of the same part.
    Returns a list of structured part dictionaries.
    """
    clean_name = sanitize_filename(filename)

    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        num_pages = len(pdf.pages)
        if num_pages == 0:
            raise ValueError("PDF file khali hai.")
        if num_pages > MAX_PDF_PAGES:
            raise ValueError(f"PDF mein {num_pages} pages hain (Limit: {MAX_PDF_PAGES}).")

        parts_list = []
        current_part = None

        for page_idx, page in enumerate(pdf.pages):
            pdata = _extract_page_data(page, clean_name, page_idx)

            # Determine if this page represents a new part or a continuation
            is_new_part = False
            if pdata["stitches"] > 0:
                if current_part is None:
                    is_new_part = True
                elif pdata["design_name"] and pdata["design_name"] != current_part["design_name"]:
                    is_new_part = True
                elif pdata["stitches"] != current_part["stitches"]:
                    is_new_part = True
                elif (pdata.get("height_mm", 0) > 0 and current_part.get("height_mm", 0) > 0 and
                      abs(pdata["height_mm"] - current_part["height_mm"]) > 2.0):
                    is_new_part = True
                elif (pdata.get("width_mm", 0) > 0 and current_part.get("width_mm", 0) > 0 and
                      abs(pdata["width_mm"] - current_part["width_mm"]) > 2.0):
                    is_new_part = True

            if is_new_part:
                if current_part is not None:
                    parts_list.append(current_part)

                p_name = pdata["design_name"] or f"{clean_name.replace('.pdf', '')}_P{page_idx+1}"
                current_part = {
                    "filename": f"{clean_name} (P{page_idx+1})" if num_pages > 1 else clean_name,
                    "design_name": p_name,
                    "repeat": pdata["repeat"],
                    "is_double_repeat": pdata.get("is_double_repeat", False),
                    "size_tag": pdata.get("size_tag"),
                    "tag_heads": pdata.get("tag_heads"),
                    "is_size_split": pdata.get("is_size_split", False),
                    "is_multi_color_repeat": pdata.get("is_multi_color_repeat", False),
                    "stitches": pdata["stitches"],
                    "height_mm": pdata["height_mm"],
                    "width_mm": pdata["width_mm"],
                    "total_bobbin_m": pdata["total_bobbin_m"],
                    "total_thread_m": pdata.get("total_thread_m", 0.0),
                    "raw_thread_usage": pdata.get("raw_thread_usage", ""),
                    "raw_bobbin_usage": pdata.get("raw_bobbin_usage", ""),
                    "thread_unit": pdata.get("thread_unit", "m"),
                    "sequins_total": pdata["sequins_total"],
                    "thread_colors": list(pdata["thread_colors"]),
                    "stops_data": pdata.get("stops_data", []),
                    "phases": pdata.get("phases", []),
                    "avg_stitch_length_mm": pdata.get("avg_stitch_length_mm", 5.0),
                    "is_image": False,
                    "page_number": page_idx + 1
                }
            else:
                # Continuation page (thread overflow or additional page of same part)
                if current_part is not None:
                    existing_codes = {(tc["needle"], tc["code"]) for tc in current_part["thread_colors"]}
                    for tc in pdata["thread_colors"]:
                        if (tc["needle"], tc["code"]) not in existing_codes:
                            current_part["thread_colors"].append(tc)
                            existing_codes.add((tc["needle"], tc["code"]))

                    if pdata["total_bobbin_m"] > 0 and current_part["total_bobbin_m"] == 0:
                        current_part["total_bobbin_m"] = pdata["total_bobbin_m"]
                    if pdata.get("total_thread_m", 0) > 0 and current_part.get("total_thread_m", 0) == 0:
                        current_part["total_thread_m"] = pdata["total_thread_m"]
                    if pdata["sequins_total"] > 0 and current_part["sequins_total"] == 0:
                        current_part["sequins_total"] = pdata["sequins_total"]
                    if pdata.get("stops_data"):
                        if not current_part.get("stops_data"):
                            current_part["stops_data"] = list(pdata["stops_data"])
                            current_part["phases"] = list(pdata.get("phases", []))
                            current_part["avg_stitch_length_mm"] = pdata.get("avg_stitch_length_mm", 5.0)
                        else:
                            ex_s_nums = {s["stop_num"] for s in current_part["stops_data"]}
                            new_stops = [s for s in pdata["stops_data"] if s["stop_num"] not in ex_s_nums]
                            if new_stops:
                                current_part["stops_data"].extend(new_stops)
                                current_part["stops_data"].sort(key=lambda x: x["stop_num"])
                                if any(s.get("is_stop_cmd") for s in current_part["stops_data"]):
                                    all_stops = current_part["stops_data"]
                                    merged_phases = []
                                    curr_phase = {
                                        "phase_num": 1,
                                        "uid": f"ph_1_{all_stops[0]['stop_num']}",
                                        "stops": [],
                                        "total_stitches": 0,
                                        "block_size": 4,
                                        "selected_heads": [1],
                                        "start_stop": all_stops[0]["stop_num"],
                                        "end_stop": 1
                                    }
                                    for s in all_stops:
                                        if s["is_stop_cmd"] and curr_phase["stops"]:
                                            curr_phase["end_stop"] = curr_phase["stops"][-1]["stop_num"]
                                            merged_phases.append(curr_phase)
                                            curr_phase = {
                                                "phase_num": len(merged_phases) + 1,
                                                "uid": f"ph_{len(merged_phases) + 1}_{s['stop_num']}",
                                                "stops": [s],
                                                "total_stitches": s["stitches"],
                                                "block_size": 4,
                                                "selected_heads": [1],
                                                "start_stop": s["stop_num"],
                                                "end_stop": s["stop_num"]
                                            }
                                        else:
                                            curr_phase["stops"].append(s)
                                            curr_phase["total_stitches"] += s["stitches"]
                                            curr_phase["end_stop"] = s["stop_num"]
                                    if curr_phase["stops"]:
                                        merged_phases.append(curr_phase)
                                    current_part["phases"] = merged_phases
                else:
                    p_name = pdata["design_name"] or f"{clean_name.replace('.pdf', '')}_P{page_idx+1}"
                    current_part = {
                        "filename": clean_name,
                        "design_name": p_name,
                        "repeat": pdata["repeat"],
                        "is_double_repeat": pdata.get("is_double_repeat", False),
                        "size_tag": pdata.get("size_tag"),
                        "tag_heads": pdata.get("tag_heads"),
                        "is_size_split": pdata.get("is_size_split", False),
                        "is_multi_color_repeat": pdata.get("is_multi_color_repeat", False),
                        "stitches": pdata["stitches"],
                        "height_mm": pdata["height_mm"],
                        "width_mm": pdata["width_mm"],
                        "total_bobbin_m": pdata["total_bobbin_m"],
                        "total_thread_m": pdata.get("total_thread_m", 0.0),
                        "raw_thread_usage": pdata.get("raw_thread_usage", ""),
                        "raw_bobbin_usage": pdata.get("raw_bobbin_usage", ""),
                        "thread_unit": pdata.get("thread_unit", "m"),
                        "sequins_total": pdata["sequins_total"],
                        "thread_colors": list(pdata["thread_colors"]),
                        "stops_data": pdata.get("stops_data", []),
                        "phases": pdata.get("phases", []),
                        "avg_stitch_length_mm": pdata.get("avg_stitch_length_mm", 5.0),
                        "is_image": False,
                        "page_number": page_idx + 1
                    }

        if current_part is not None and current_part.get("stitches", 0) > 0:
            parts_list.append(current_part)
        fallback_zero_part = current_part if (not parts_list and current_part is not None) else None

        if not parts_list:
            # Fallback for Scanned / Image-only PDFs: render page 1 and run OCR
            try:
                import pypdfium2 as pdfium
                pdf_doc = pdfium.PdfDocument(io.BytesIO(file_bytes))
                if len(pdf_doc) > 0:
                    page0 = pdf_doc[0]
                    pil_img = page0.render(scale=2.0).to_pil()
                    img_buf = io.BytesIO()
                    pil_img.save(img_buf, format="JPEG", quality=90)
                    img_part = parse_image_part(img_buf.getvalue(), clean_name)
                    if img_part:
                        parts_list.append(img_part)
            except Exception:
                pass

        if not parts_list and fallback_zero_part is not None:
            parts_list.append(fallback_zero_part)

        if not parts_list:
            raise ValueError("PDF se koi design ya stitches read nahi ho sakay.")

        # Auto-detected Stop phases are kept INACTIVE (saved as backup) so that a simple
        # 'Stop' command in Wilcom never silently reduces dhaaga to 1-of-4 heads.
        # User activates them explicitly by selecting "Multi-Phase" mode.
        for prt in parts_list:
            if prt.get("phases"):
                prt["_backup_phases"] = list(prt["phases"])
                prt["phases"] = []

        return parts_list


def update_image_thread_colors(stitches: int, preset: str = "2_colors") -> list[dict]:
    """
    Generates realistic embroidery thread allocations based on stitch count and preset.
    Standard factory metric: ~4.8 meters top thread per 1,000 stitches.
    """
    st_val = max(100, int(stitches))
    total_top = round((st_val / 1000.0) * 4.8, 1)

    if preset == "1_color_same":
        return [
            {"needle": 1, "code": "Same", "name": "Matching (Same Base)", "length_m": total_top}
        ]
    elif preset == "3_colors":
        return [
            {"needle": 1, "code": "Same", "name": "Matching (Same Base)", "length_m": round(total_top * 0.50, 1)},
            {"needle": 2, "code": "3019", "name": "Resham Shade", "length_m": round(total_top * 0.30, 1)},
            {"needle": 3, "code": "Sona", "name": "Sona Tilla", "length_m": round(total_top * 0.20, 1)}
        ]
    elif preset == "4_colors":
        return [
            {"needle": 1, "code": "Same", "name": "Matching (Same Base)", "length_m": round(total_top * 0.40, 1)},
            {"needle": 2, "code": "3019", "name": "Resham Shade 1", "length_m": round(total_top * 0.25, 1)},
            {"needle": 3, "code": "3156", "name": "Resham Shade 2", "length_m": round(total_top * 0.20, 1)},
            {"needle": 4, "code": "Sona", "name": "Sona Tilla", "length_m": round(total_top * 0.15, 1)}
        ]
    elif preset == "5_colors":
        return [
            {"needle": 1, "code": "Same", "name": "Matching (Same Base)", "length_m": round(total_top * 0.35, 1)},
            {"needle": 2, "code": "3019", "name": "Resham Shade 1", "length_m": round(total_top * 0.20, 1)},
            {"needle": 3, "code": "3156", "name": "Resham Shade 2", "length_m": round(total_top * 0.18, 1)},
            {"needle": 4, "code": "3084", "name": "Resham Shade 3", "length_m": round(total_top * 0.15, 1)},
            {"needle": 5, "code": "Sona", "name": "Sona Tilla", "length_m": round(total_top * 0.12, 1)}
        ]
    elif preset == "6_colors":
        return [
            {"needle": 1, "code": "Same", "name": "Matching (Same Base)", "length_m": round(total_top * 0.30, 1)},
            {"needle": 2, "code": "3019", "name": "Resham Shade 1", "length_m": round(total_top * 0.18, 1)},
            {"needle": 3, "code": "3156", "name": "Resham Shade 2", "length_m": round(total_top * 0.16, 1)},
            {"needle": 4, "code": "3084", "name": "Resham Shade 3", "length_m": round(total_top * 0.14, 1)},
            {"needle": 5, "code": "5071", "name": "Resham Shade 4", "length_m": round(total_top * 0.12, 1)},
            {"needle": 6, "code": "Sona", "name": "Sona Tilla", "length_m": round(total_top * 0.10, 1)}
        ]
    else:
        # Default: 2_colors (75% Same, 25% Tilla)
        return [
            {"needle": 1, "code": "Same", "name": "Matching (Same Base)", "length_m": round(total_top * 0.75, 1)},
            {"needle": 2, "code": "Sona", "name": "Sona Tilla", "length_m": round(total_top * 0.25, 1)}
        ]


def rescale_part_thread_colors(thread_colors: list[dict], new_stitches: int) -> list[dict]:
    """
    Scales existing thread color usage proportionally to new stitch count
    without wiping out custom codes, OCR names, or needle assignments.
    """
    if not thread_colors:
        return update_image_thread_colors(new_stitches)
    total_top = round((max(100, int(new_stitches)) / 1000.0) * 4.8, 1)
    old_total_m = sum(float(tc.get("length_m", 0.0)) for tc in thread_colors)
    if old_total_m <= 0:
        share = round(total_top / max(1, len(thread_colors)), 1)
        for tc in thread_colors:
            tc["length_m"] = share
            tc["raw_length"] = f"{share:.1f}m"
        return thread_colors
    mult = total_top / old_total_m
    for tc in thread_colors:
        scaled = round(float(tc.get("length_m", 0.0)) * mult, 1)
        tc["length_m"] = scaled
        tc["raw_length"] = f"{scaled:.1f}m"
    return thread_colors


def parse_image_part(file_bytes: bytes, filename: str) -> dict:
    """
    Parses an uploaded image safely and initializes an editable part entry.
    Runs fast Windows Native OCR to auto-extract Stitches, Repeat, Design Name, and Thread Colors
    if the image is a Wilcom worksheet.
    """
    try:
        from core.ocr import parse_wilcom_image_ocr
        return parse_wilcom_image_ocr(file_bytes, filename)
    except Exception:
        pass

    clean_name = sanitize_filename(filename)
    Image.MAX_IMAGE_PIXELS = 150_000_000  # Safe limit against decompression bombs

    img = Image.open(io.BytesIO(file_bytes))
    try:
        img = ImageOps.exif_transpose(img)  # Auto-orient based on mobile/camera EXIF
    except Exception:
        pass
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    width, height = img.size

    base_name = clean_name.rsplit(".", 1)[0]

    # Clean generic photo filenames like 'WhatsApp Image 2026-11-07 at 11.05.12 AM' or 'IMG_1234'
    if re.search(r'^(?:whatsapp image|img_|screenshot|image|photo)\b', base_name, re.I):
        display_name = "Part (Photo)"
    else:
        display_name = base_name

    # Auto-detect Repeat & Width from filename if present (e.g. 'W450', '450mm', 'Width 420')
    repeat = extract_repeat_from_text(base_name)

    wm = re.search(r'\b(?:w|width)[_:\-\s]*([\d,]+(?:\.\d+)?)\s*(?:mm)?\b', base_name, re.I)
    if not wm:
        wm = re.search(r'([\d,]+(?:\.\d+)?)\s*mm\b', base_name, re.I)
    width_mm = float(wm.group(1).replace(",", "")) if wm else 0.0

    attrs = extract_part_attributes(base_name, repeat, width_mm)

    default_st = 60000
    total_top = round((default_st / 1000.0) * 4.8, 1)
    total_bob = round((default_st / 1000.0) * 3.5, 1)

    return {
        "filename": clean_name,
        "design_name": display_name,
        "repeat": repeat,
        "is_double_repeat": attrs["is_double_repeat"],
        "size_tag": attrs["size_tag"],
        "tag_heads": attrs["tag_heads"],
        "is_size_split": attrs["is_size_split"],
        "is_multi_color_repeat": attrs["is_multi_color_repeat"],
        "stitches": default_st,
        "height_mm": 0.0,
        "width_mm": width_mm,
        "total_bobbin_m": total_bob,
        "total_thread_m": total_top,
        "raw_thread_usage": f"{total_top:.1f}m",
        "thread_unit": "m",
        "sequins_total": 0,
        "color_preset": "2_colors",
        "thread_colors": update_image_thread_colors(default_st, "2_colors"),
        "stops_data": [],
        "phases": [],
        "avg_stitch_length_mm": 4.8,
        "is_image": True,
        "image_bytes": file_bytes,
        "image_size": (width, height)
    }
