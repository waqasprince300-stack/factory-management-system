"""
Windows Native OCR Engine for Embroidery Worksheets.
Extracts Design Name, Stitches, Repeat, Dimensions and Thread Colors from photo / image uploads.
Powered by Windows.Media.Ocr.OcrEngine (zero external binaries, ~0.5s execution).
"""

import io
import os
import re
import subprocess
import tempfile
from PIL import Image, ImageOps
from core.parser import extract_repeat_from_text, extract_part_attributes, sanitize_filename


RUNNER_PS1 = os.path.join(os.path.dirname(__file__), "ocr_runner.ps1")


def extract_text_from_image(image_bytes: bytes) -> str:
    """
    Runs Windows native OCR on image bytes and returns recognized plain text.
    """
    if not image_bytes or not os.path.exists(RUNNER_PS1):
        return ""

    tmp_img = None
    try:
        img = Image.open(io.BytesIO(image_bytes))
        img = ImageOps.exif_transpose(img)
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
    except Exception as e:
        return ""
    finally:
        if tmp_img and os.path.exists(tmp_img):
            try:
                os.remove(tmp_img)
            except:
                pass


def parse_wilcom_image_ocr(file_bytes: bytes, filename: str) -> dict:
    """
    Parses an uploaded image using OCR. If it's a Wilcom Production Worksheet photo,
    automatically extracts Stitches, Repeat, Design Name, Dimensions, and Thread Colors.
    Falls back gracefully if OCR text is not from a Wilcom worksheet.
    """
    clean_name = sanitize_filename(filename)
    base_name = clean_name.rsplit(".", 1)[0]

    # Clean generic photo filenames
    if re.search(r'^(?:whatsapp image|img_|screenshot|image|photo)\b', base_name, re.I):
        display_name = "Part (Photo)"
    else:
        display_name = base_name

    repeat = extract_repeat_from_text(base_name)

    # 1. Run Windows OCR
    ocr_text = extract_text_from_image(file_bytes)

    detected_stitches = None
    detected_name = None
    detected_repeat = None
    width_mm = 0.0
    height_mm = 0.0
    is_wilcom = False
    ocr_threads = []

    if ocr_text:
        # Check if text looks like a Wilcom worksheet
        is_wilcom = bool(re.search(r'\b(production\s*worksheet|wilcom|stitches|colorway|stop\s*sequence|total\s*thread)\b', ocr_text, re.I))

        # Stitches detection: look for 'Stitches:' pattern first
        st_m = re.search(r'stitches:[^\d\n\r]*([\d,]{4,10})', ocr_text, re.I | re.DOTALL)
        if st_m:
            detected_stitches = int(st_m.group(1).replace(",", "").strip())
        else:
            # Fallback: look for large numbers with commas like '144,252' or '352,085'
            comma_nums = re.findall(r'\b\d{1,3},\d{3}\b', ocr_text)
            if comma_nums:
                # The largest comma number is usually the stitch count
                detected_stitches = max(int(cn.replace(",", "")) for cn in comma_nums)

        # Design Name detection
        dn_m = re.search(r'design:\s*(.*?)(?=\s*(?:bor\b|title:|stitches:|authors:|machine|colors:|\n|\r))', ocr_text, re.I)
        if dn_m:
            cand_dn = dn_m.group(1).strip()
            # Clean unwanted suffix words
            cand_dn = re.sub(r'[\(\[\{].*?[\)\]\}]', '', cand_dn).strip()
            if len(cand_dn) >= 3 and not cand_dn.lower().startswith("embroidery"):
                detected_name = cand_dn

        # Repeat detection from OCR text (e.g. '2-R', '2 R', 'Half R', '(1 R)')
        rep_from_ocr = extract_repeat_from_text(ocr_text)
        if rep_from_ocr and rep_from_ocr != 1.0:
            detected_repeat = rep_from_ocr
        elif repeat != 1.0:
            detected_repeat = repeat
        else:
            detected_repeat = rep_from_ocr

        # Dimensions
        mm_matches = re.findall(r'([\d\.]+)\s*mm\b', ocr_text, re.I)
        if len(mm_matches) >= 2:
            try:
                v1, v2 = float(mm_matches[0]), float(mm_matches[1])
                height_mm = max(v1, v2)
                width_mm = min(v1, v2)
            except:
                pass

        # Thread Colors Extraction from Stop Sequence / Color Film
        # Scan for known thread shades: Same, Same Dark, Same Up, Tilla, Bor, and 4-digit codes
        known_shades = set()
        for m in re.finditer(r'\b(same\s*dark|same\s*up|same\s*lite|same|tilla|bor|boring|\d{4})\b', ocr_text, re.I):
            word = m.group(1).strip()
            # Normalize casing
            if word.lower() == "same dark":
                known_shades.add("Same Dark")
            elif word.lower() == "same up":
                known_shades.add("Same Up")
            elif word.lower() == "same lite":
                known_shades.add("Same Lite")
            elif word.lower() == "same":
                known_shades.add("Same")
            elif word.lower() in ("bor", "boring"):
                known_shades.add("Bor")
            elif word.lower() == "tilla":
                known_shades.add("Tilla")
            elif word.isdigit():
                known_shades.add(word)

        if known_shades:
            # Sort shades: Same first, then numbers, then Bor
            sorted_shades = sorted(list(known_shades), key=lambda x: (
                0 if "same" in x.lower() else (1 if x.isdigit() else 2)
            ))
            tot_st = detected_stitches or 60000
            tot_top_m = round((tot_st / 1000.0) * 4.8, 1)
            share_m = round(tot_top_m / max(1, len(sorted_shades)), 1)
            for idx, sh in enumerate(sorted_shades):
                ocr_threads.append({
                    "needle": idx + 1,
                    "code": sh,
                    "name": sh,
                    "length_m": share_m,
                    "raw_length": f"{share_m:.1f}m"
                })

    final_st = detected_stitches if (detected_stitches and detected_stitches > 0) else 60000
    final_rep = detected_repeat if (detected_repeat and detected_repeat > 0) else repeat
    final_name = detected_name if detected_name else display_name

    attrs = extract_part_attributes(final_name, final_rep, width_mm)

    total_top = round((final_st / 1000.0) * 4.8, 1)
    total_bob = round((final_st / 1000.0) * 3.5, 1)

    if not ocr_threads:
        from core.parser import update_image_thread_colors
        ocr_threads = update_image_thread_colors(final_st, "2_colors")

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
        "color_preset": "2_colors",
        "thread_colors": ocr_threads,
        "is_image": True,
        "is_ocr_detected": bool(detected_stitches or (ocr_text and is_wilcom)),
        "ocr_text": ocr_text,
        "image_bytes": file_bytes,
    }
