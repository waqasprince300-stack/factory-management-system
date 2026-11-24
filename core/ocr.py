"""
Windows Native OCR Engine for Embroidery Worksheets.
Extracts Design Name, Stitches, Repeat, Dimensions, Total Thread/Bobbin, and Thread Colors from photo / image uploads.
Powered by Windows.Media.Ocr.OcrEngine (zero external binaries, ~0.5s execution).
Supports PNG, JPG, JPEG, WEBP across various orientations, lighting conditions, and Wilcom versions.
"""

import io
import os
import re
import subprocess
import tempfile
from PIL import Image, ImageOps, ImageEnhance
from core.parser import extract_repeat_from_text, extract_part_attributes, sanitize_filename


RUNNER_PS1 = os.path.join(os.path.dirname(__file__), "ocr_runner.ps1")


def _run_native_ocr(pil_image: Image.Image) -> str:
    """
    Saves image to temp file and runs Windows.Media.Ocr via PowerShell runner.
    """
    if not os.path.exists(RUNNER_PS1):
        return ""

    tmp_img = None
    try:
        img = pil_image
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        # Limit max dimension to 2800px to ensure fast & reliable Windows OCR
        max_dim = max(img.width, img.height)
        if max_dim > 2800:
            scale = 2800.0 / max_dim
            img = img.resize((int(img.width * scale), int(img.height * scale)), Image.Resampling.LANCZOS)

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            tmp_img = f.name
            img.save(tmp_img, "PNG")

        res = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", RUNNER_PS1, "-ImagePath", tmp_img],
            capture_output=True,
            text=True,
            timeout=8
        )
        return res.stdout.strip()
    except Exception:
        return ""
    finally:
        if tmp_img and os.path.exists(tmp_img):
            try:
                os.remove(tmp_img)
            except Exception:
                pass


def is_wilcom_text(text: str) -> bool:
    """
    Checks if recognized text has standard Wilcom Production Worksheet signatures.
    """
    return bool(re.search(
        r'\b(production\s*worksheet|wilcom|stitches|colorway|stop\s*sequence|total\s*thread|color\s*film)\b',
        text,
        re.I
    ))


def _smart_ocr_pass(pil_img: Image.Image) -> str:
    """
    Runs OCR on full image. If middle embroidery drawing creates clutter or returns < 80 chars,
    crops top (header) and bottom (thread table) where Wilcom text is concentrated.
    """
    txt = _run_native_ocr(pil_img)
    if is_wilcom_text(txt) and len(txt) > 80:
        return txt

    w, h = pil_img.size
    top = pil_img.crop((0, 0, w, int(h * 0.35)))
    txt_top = _run_native_ocr(top)
    if is_wilcom_text(txt_top) or re.search(r'\bstitches', txt_top, re.I):
        bot = pil_img.crop((0, int(h * 0.65), w, h))
        txt_bot = _run_native_ocr(bot)
        return txt_top + "\n" + txt_bot

    return txt


def get_upright_image_and_ocr(file_bytes: bytes) -> tuple[Image.Image, str, bytes]:
    """
    Robust image loader with auto-orientation recovery and contrast enhancement.
    Tests orientations (0, 270, 90, 180 degrees) if text is unreadable or sideways.
    Returns: (upright_pil_image, recognized_text, upright_image_bytes).
    """
    Image.MAX_IMAGE_PIXELS = 150_000_000
    img = Image.open(io.BytesIO(file_bytes))
    try:
        img = ImageOps.exif_transpose(img)
    except Exception:
        pass
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")

    # Pass 1: Initial orientation
    txt0 = _smart_ocr_pass(img)
    if is_wilcom_text(txt0) or re.search(r'\bstitches', txt0, re.I):
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=90)
        return img, txt0, buf.getvalue()

    # Pass 2: Check landscape rotations (90 deg / 270 deg) for phone photos
    # 270 deg restores 90 deg clockwise rotated photos
    img_270 = img.rotate(270, expand=True)
    txt_270 = _smart_ocr_pass(img_270)
    if is_wilcom_text(txt_270) or re.search(r'\bstitches', txt_270, re.I):
        buf = io.BytesIO()
        img_270.save(buf, format="JPEG", quality=90)
        return img_270, txt_270, buf.getvalue()

    # 90 deg restores 270 deg rotated photos
    img_90 = img.rotate(90, expand=True)
    txt_90 = _smart_ocr_pass(img_90)
    if is_wilcom_text(txt_90) or re.search(r'\bstitches', txt_90, re.I):
        buf = io.BytesIO()
        img_90.save(buf, format="JPEG", quality=90)
        return img_90, txt_90, buf.getvalue()

    # Pass 3: Upside down (180 deg)
    img_180 = img.rotate(180, expand=True)
    txt_180 = _smart_ocr_pass(img_180)
    if is_wilcom_text(txt_180) or re.search(r'\bstitches', txt_180, re.I):
        buf = io.BytesIO()
        img_180.save(buf, format="JPEG", quality=90)
        return img_180, txt_180, buf.getvalue()

    # Pass 4: Low-contrast / dim photo enhancement
    enh = ImageEnhance.Contrast(img).enhance(1.8)
    txt_enh = _smart_ocr_pass(enh)
    if is_wilcom_text(txt_enh) or re.search(r'\bstitches', txt_enh, re.I):
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=90)
        return img, txt_enh, buf.getvalue()

    # Fallback to initial
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return img, txt0, buf.getvalue()


def extract_text_from_image(image_bytes: bytes) -> str:
    """
    Public API: runs OCR with auto-orientation and returns text.
    """
    if not image_bytes:
        return ""
    try:
        _, txt, _ = get_upright_image_and_ocr(image_bytes)
        return txt
    except Exception:
        return ""


def parse_wilcom_image_ocr(file_bytes: bytes, filename: str) -> dict:
    """
    Parses an uploaded image using Windows OCR. If it's a Wilcom Production Worksheet photo,
    automatically extracts Stitches, Repeat, Design Name, Dimensions, Total Thread/Bobbin,
    and Thread Colors. Falls back gracefully if image is not a Wilcom worksheet.
    """
    clean_name = sanitize_filename(filename)
    base_name = clean_name.rsplit(".", 1)[0]

    # Clean generic photo filenames
    if re.search(r'^(?:whatsapp image|img_|screenshot|image|photo)\b', base_name, re.I):
        display_name = "Part (Photo)"
    else:
        display_name = base_name

    repeat = extract_repeat_from_text(base_name)

    # 1. Run Windows OCR with auto-orientation recovery
    upright_img, ocr_text, oriented_bytes = get_upright_image_and_ocr(file_bytes)

    detected_stitches = None
    detected_name = None
    detected_repeat = None
    width_mm = 0.0
    height_mm = 0.0
    detected_total_thread_m = None
    detected_total_bobbin_m = None
    is_wilcom = False
    ocr_threads = []

    if ocr_text:
        is_wilcom = is_wilcom_text(ocr_text)

        # 2. Stitches detection:
        # Handles: 'Stitches: 352,085', 'Stitches: 352 085', 'Stitches 352,085', 'Stitches: 45000'
        st_m = re.search(r'\bstitches?[\s:\.\-]+([0-9][0-9,\.\s]{2,12}[0-9])', ocr_text, re.I)
        if st_m:
            raw_st = st_m.group(1).replace(",", "").replace(" ", "").strip()
            # If period was used as thousands separator (e.g. 352.085)
            if "." in raw_st and len(raw_st.rsplit(".", 1)[1]) == 3:
                raw_st = raw_st.replace(".", "")
            else:
                raw_st = raw_st.split(".")[0]
            if raw_st.isdigit() and int(raw_st) >= 100:
                detected_stitches = int(raw_st)

        if not detected_stitches:
            # Fallback: look for large numbers with commas like '128,302' or '352,085'
            comma_nums = re.findall(r'\b\d{1,3},\d{3}\b', ocr_text)
            if comma_nums:
                detected_stitches = max(int(cn.replace(",", "")) for cn in comma_nums)

        # 3. Design Name detection
        # Wilcom header format: 'Design: <Name> (<Repeat>)'
        dn_m = re.search(
            r'design:\s*(.*?)(?=\s*(?:title:|stitches:|authors:|machine|colors:|colorway:|zoom:|height:|width:|stop\s*sequence|thread\s*usage|$))',
            ocr_text,
            re.I
        )
        if dn_m:
            raw_cand = dn_m.group(1).strip()
            # If repeat or size bracket exists: 'G2519 Lawan Panel (1 R) Same 3100...' -> take up to bracket!
            bm = re.search(r'^(.*?[\]\)\}])(?:\s+.*)?$', raw_cand)
            if bm:
                cand_dn = bm.group(1).strip()
            else:
                # Truncate before stop sequence / thread keywords
                cand_dn = re.split(r'\s+(?:same\s*dark|same\s*up|same|bor|tilla|\d+\.)\b', raw_cand, flags=re.I)[0].strip()

            # Clean bullet characters and leading/trailing punctuation
            cand_dn = re.sub(r'[•·\*]+', ' ', cand_dn).strip()
            cand_dn = cand_dn.strip(" :,-_")

            # Extract repeat from design name if present (e.g. 'G2519 Lawan Panel (1 R)')
            rep_in_dn = extract_repeat_from_text(cand_dn)
            if rep_in_dn and rep_in_dn != 1.0:
                detected_repeat = rep_in_dn

            # Clean brackets for display name
            cand_clean = re.sub(r'[\(\[\{].*?[\)\]\}]', '', cand_dn).strip()
            if len(cand_clean) >= 3 and not cand_clean.lower().startswith("embroidery"):
                detected_name = cand_clean

        # 4. Repeat detection from OCR text (e.g. '2-R', '2 R', 'Half R', '(1 R)')
        if not detected_repeat:
            rep_from_ocr = extract_repeat_from_text(ocr_text)
            if rep_from_ocr and rep_from_ocr != 1.0:
                detected_repeat = rep_from_ocr
            elif repeat != 1.0:
                detected_repeat = repeat
            else:
                detected_repeat = rep_from_ocr

        # 5. Dimensions (Height & Width mm)
        mm_matches = re.findall(r'([\d\.]+)\s*mm\b', ocr_text, re.I)
        if len(mm_matches) >= 2:
            try:
                v1, v2 = float(mm_matches[0]), float(mm_matches[1])
                height_mm = max(v1, v2)
                width_mm = min(v1, v2)
            except Exception:
                pass

        # 6. Total Thread and Bobbin from Worksheet Header
        # In Wilcom sheets, labels and values may be grouped or separate:
        # e.g., 'Total thread: 2057.79m' OR 'Total thread: Total bobbin: ... 2057.79m 795.45m'
        tt_idx = ocr_text.lower().find("total thread")
        if tt_idx != -1:
            snippet = ocr_text[tt_idx:tt_idx + 260]
            m_list = re.findall(r'(\d+(?:\.\d+)?)\s*(m|ft)\b', snippet, re.I)
            if len(m_list) >= 2:
                v1, v2 = float(m_list[0][0]), float(m_list[1][0])
                u1 = m_list[0][1].lower()
                if "ft" in u1:
                    v1 = round(v1 * 0.3048, 1)
                    v2 = round(v2 * 0.3048, 1)
                detected_total_thread_m = max(v1, v2)
                detected_total_bobbin_m = min(v1, v2)
            elif len(m_list) == 1:
                v1 = float(m_list[0][0])
                if "ft" in m_list[0][1].lower():
                    v1 = round(v1 * 0.3048, 1)
                detected_total_thread_m = v1

        # 7. Thread Colors Extraction from Stop Sequence / Color Film
        # Collect non-thread numbers to exclude (years, dimensions, design number, stops, trims)
        bad_numbers = set()
        for ym in re.finditer(r'\b(20[12]\d|199\d)\b', ocr_text):  # years like 2026, 2025
            bad_numbers.add(ym.group(1))
        for mmm in re.finditer(r'(\d+)\.?\d*\s*mm\b', ocr_text, re.I):  # dimensions like 1273 mm, 329 mm
            bad_numbers.add(mmm.group(1))
        for tm in re.finditer(r'(\d+)(?:\.\d+)?\s*(?:m|ft)\b', ocr_text, re.I):  # meters / feet usage
            bad_numbers.add(tm.group(1))
        for dm in re.finditer(r'\b\d{1,2}/\d{1,2}/(\d{4})\b', ocr_text):
            bad_numbers.add(dm.group(1))
        for meta_m in re.finditer(r'(?:color changes|stops|trims|colors)\s*[:\.\-]?\s*(\d+)', ocr_text, re.I):
            bad_numbers.add(meta_m.group(1))
        # Exclude design number digits (e.g. 2519 from G2519, 2388)
        if detected_name:
            for dnm in re.finditer(r'\b\d{3,5}\b', detected_name):
                bad_numbers.add(dnm.group(0))
        for fnm in re.finditer(r'\b\d{3,5}\b', base_name):
            bad_numbers.add(fnm.group(0))
        if detected_stitches:
            bad_numbers.add(str(detected_stitches)[:4])

        # Scan for known thread shades: Same, Same Dark, Same Up, Tilla, Bor, and valid shade codes
        known_shades = []
        seen_shades = set()
        for m in re.finditer(r'\b(same\s*dark|same\s*up|same\s*lite|same|tilla|bor|boring|\d{3,5})\b', ocr_text, re.I):
            word = m.group(1).strip()
            canonical = None
            if word.lower() == "same dark":
                canonical = "Same Dark"
            elif word.lower() == "same up":
                canonical = "Same Up"
            elif word.lower() == "same lite":
                canonical = "Same Lite"
            elif word.lower() == "same":
                canonical = "Same"
            elif word.lower() in ("bor", "boring"):
                canonical = "Bor"
            elif word.lower() == "tilla":
                canonical = "Tilla"
            elif word.isdigit():
                if word not in bad_numbers and len(word) == 4:
                    canonical = word

            if canonical and canonical not in seen_shades:
                seen_shades.add(canonical)
                known_shades.append(canonical)

        if known_shades:
            # Sort shades: Same first, then Same variants, then shade numbers, then Bor / Tilla accents
            sorted_shades = sorted(known_shades, key=lambda x: (
                0 if x == "Same" else (1 if "same" in x.lower() else (3 if x == "Bor" else 2))
            ))
            tot_st = detected_stitches or 60000
            tot_top_m = detected_total_thread_m or round((tot_st / 1000.0) * 4.8, 1)

            # Check if individual meters are printed in Thread usage table (e.g. 470.44m 337.46m ...)
            nl_idx = ocr_text.lower().find("name length")
            if nl_idx == -1:
                nl_idx = ocr_text.lower().find("thread usage")
            if nl_idx != -1:
                nl_snippet = ocr_text[nl_idx:nl_idx + 450]
                extracted_lengths = [
                    float(x[0]) for x in re.findall(r'(\d+(?:\.\d+)?)\s*(m|ft)\b', nl_snippet, re.I)
                    if float(x[0]) not in bad_numbers
                ]
            else:
                extracted_lengths = []

            # If extracted meters match shade count or close to it:
            if len(extracted_lengths) >= len(sorted_shades):
                # Sort extracted lengths descending (largest for Same/base color, smallest for accents/bor)
                sorted_lens = sorted(extracted_lengths[:len(sorted_shades)], reverse=True)
            else:
                share_m = round(tot_top_m / max(1, len(sorted_shades)), 1)
                sorted_lens = [share_m] * len(sorted_shades)

            for idx, sh in enumerate(sorted_shades):
                sh_len = sorted_lens[idx] if idx < len(sorted_lens) else round(tot_top_m / len(sorted_shades), 1)
                ocr_threads.append({
                    "needle": idx + 1,
                    "code": sh,
                    "name": sh,
                    "length_m": sh_len,
                    "raw_length": f"{sh_len:.1f}m"
                })

    final_st = detected_stitches if (detected_stitches and detected_stitches > 0) else 60000
    final_rep = detected_repeat if (detected_repeat and detected_repeat > 0) else repeat
    final_name = detected_name if detected_name else display_name

    attrs = extract_part_attributes(final_name, final_rep, width_mm)

    total_top = detected_total_thread_m or round((final_st / 1000.0) * 4.8, 1)
    total_bob = detected_total_bobbin_m or round((final_st / 1000.0) * 3.5, 1)

    if not ocr_threads:
        from core.parser import update_image_thread_colors
        ocr_threads = update_image_thread_colors(final_st, "2_colors")

    from core.parser import extract_stop_sequence_phases
    stops_data, phases, avg_len = extract_stop_sequence_phases(ocr_text or "", total_top, final_st)

    return {
        "filename": clean_name,
        "design_name": final_name,
        "repeat": final_rep,
        "is_double_repeat": attrs["is_double_repeat"],
        "size_tag": attrs["size_tag"],
        "tag_heads": attrs["tag_heads"],
        "is_size_split": attrs["is_size_split"],
        "is_multi_color_repeat": attrs["is_multi_color_repeat"],
        "stitches": final_st,
        "height_mm": height_mm,
        "width_mm": width_mm,
        "total_bobbin_m": total_bob,
        "total_thread_m": total_top,
        "raw_thread_usage": f"{total_top:.1f}m",
        "thread_unit": "m",
        "sequins_total": 0,
        "color_preset": "auto_ocr" if (detected_stitches or is_wilcom) else "2_colors",
        "thread_colors": ocr_threads,
        "stops_data": stops_data,
        "phases": phases,
        "avg_stitch_length_mm": avg_len or round((total_top * 1000.0) / max(1, final_st), 1),
        "is_image": True,
        "is_ocr_detected": bool(detected_stitches or (ocr_text and is_wilcom)),
        "ocr_text": ocr_text,
        "image_bytes": oriented_bytes,
        "image_size": upright_img.size,
    }
