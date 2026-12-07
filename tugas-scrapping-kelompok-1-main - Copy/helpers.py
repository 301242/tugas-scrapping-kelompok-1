# -*- coding: utf-8 -*-
"""Fungsi bantu yang dipakai bersama oleh scraping.py dan app.py.

Dengan memusatkan logika pembersihan teks dan pengelompokan periode di sini,
hasil scraping dan tampilan dashboard selalu konsisten.
"""

import math
import re

# Penanda sitasi Wikipedia, mis. "[ 12 ]", "[ a ]", "[ citation needed ]".
_CITATION_RE = re.compile(
    r"\[\s*(?:\d{1,3}|[a-z]|[a-z ]{3,40}\?|[a-z ]{3,40}needed)\s*\]",
    re.IGNORECASE,
)

# Pola teks tanggal.
_YEAR_RE = re.compile(r"(?<!\d)(1\d{3}|20\d{2})(?!\d)")
_BC_RE = re.compile(r"\b(?:BCE?|B\.C\.)", re.IGNORECASE)
_PLAIN_YEAR_RE = re.compile(r"[~c.\s]*(\d{3})\s*", re.IGNORECASE)
_ANCIENT_RE = re.compile(r"antiquity|ancient|medieval|century|\bBCE?\b", re.IGNORECASE)

# Label kelompok periode yang tampil di dashboard.
PRE_1900 = "Sebelum 1900"
PRE_CENTURY_13 = "Sebelum abad ke-13"
NO_YEAR = "Tanpa tahun"


def clean_text(value) -> str:
    """Rapikan teks hasil scraping.

    - menghapus penanda sitasi seperti "[ 3 ]" dan "[ citation needed ]"
    - merapikan spasi berlebih sebelum tanda baca dan di dalam tanda kurung
    Fungsi ini aman dipanggil berulang kali pada teks yang sama.
    """
    if value is None:
        return ""
    text = _CITATION_RE.sub("", str(value))
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s+([,.;:!?%)\]])", r"\1", text)
    text = re.sub(r"([(\[])\s+", r"\1", text)
    text = re.sub(r"\s+'s\b", "'s", text)
    return text.strip()


def extract_year(value):
    """Ambil tahun dari teks tanggal. Mengembalikan int atau None.

    Tanggal SM ("384 BC") dan penanda abad ("9th century") sengaja dianggap
    tidak memiliki tahun pasti.
    """
    text = "" if value is None else str(value)
    if _BC_RE.search(text):
        return None
    match = _YEAR_RE.search(text)
    if match:
        return int(match.group(1))
    if "century" not in text.lower():
        plain = _PLAIN_YEAR_RE.fullmatch(text)  # mis. "260" atau "~800"
        if plain:
            return int(plain.group(1))
    return None


def _is_number(year) -> bool:
    """True jika ``year`` berupa angka valid (None, NaN, dan pd.NA dianggap kosong)."""
    if year is None:
        return False
    try:
        return not math.isnan(float(year))
    except (TypeError, ValueError):
        return False


def decade_label(year, date_text="") -> str:
    """Kelompok dekade, mis. 1975 -> "1970-an"."""
    if _is_number(year):
        year = int(year)
        return PRE_1900 if year < 1900 else f"{year // 10 * 10}-an"
    return PRE_1900 if _ANCIENT_RE.search(str(date_text)) else NO_YEAR


def century_label(year, date_text="") -> str:
    """Kelompok abad, mis. 1975 -> "Abad ke-20"."""
    if _is_number(year):
        century = (int(year) - 1) // 100 + 1
        return f"Abad ke-{century}" if century >= 13 else PRE_CENTURY_13
    return PRE_CENTURY_13 if _ANCIENT_RE.search(str(date_text)) else NO_YEAR
