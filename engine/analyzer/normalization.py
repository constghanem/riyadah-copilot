"""Numeric, Arabic-digit, currency, unit, and rounding normalization utilities."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

ARABIC_DIGIT_MAP = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

ARABIC_WORD_NUMBERS: dict[str, int] = {
    "واحد": 1,
    "واحدة": 1,
    "اثنان": 2,
    "اثنين": 2,
    "اثنتان": 2,
    "اثنتين": 2,
    "ثلاث": 3,
    "ثلاثة": 3,
    "أربع": 4,
    "أربعة": 4,
    "اربع": 4,
    "اربعة": 4,
    "خمس": 5,
    "خمسة": 5,
    "ست": 6,
    "ستة": 6,
    "سبع": 7,
    "سبعة": 7,
    "ثمان": 8,
    "ثماني": 8,
    "ثمانية": 8,
    "تسع": 9,
    "تسعة": 9,
    "عشر": 10,
    "عشرة": 10,
}


def normalize_digits(text: str) -> str:
    """Convert Arabic-Indic / Eastern Arabic numerals to ASCII digits."""
    return text.translate(ARABIC_DIGIT_MAP)


def parse_decimal(raw: str) -> Decimal | None:
    """Parse a formatted number string (with commas, currency words, etc.) into Decimal."""
    cleaned = normalize_digits(raw).strip()
    cleaned = cleaned.replace("،", ",").replace(",", "")
    cleaned = re.sub(r"\s*(ريالًا|ريالاً|ريال|ر\.س|SAR)\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.replace("%", "").strip()
    match = re.search(r"-?\d+(?:\.\d+)?", cleaned)
    if not match:
        return None
    try:
        return Decimal(match.group(0))
    except InvalidOperation:
        return None


def parse_scaled_amount(raw: str) -> tuple[Decimal | None, int | None, str]:
    """Parse an amount that may include 'مليون'/'million' or 'ألف'/'thousand'.

    Returns (value_in_base_units, display_decimals_in_scale, scale_unit).
    Example: '2.6 مليون' -> (Decimal('2600000'), 1, 'million')
             '1.90 مليون' -> (Decimal('1900000'), 2, 'million')
             '1,899,000' -> (Decimal('1899000'), 0, 'unit')
    """
    text = normalize_digits(raw).strip()
    is_million = bool(re.search(r"(مليون|million|\bM\b)", text, re.IGNORECASE))
    is_thousand = bool(re.search(r"(ألف|الف|آلاف|thousand|\bK\b)", text, re.IGNORECASE))

    cleaned = text.replace("،", ",").replace(",", "")
    match = re.search(r"-?\d+(?:\.\d+)?", cleaned)
    if not match:
        return None, None, "unit"

    num_str = match.group(0)
    decimals = len(num_str.split(".")[1]) if "." in num_str else 0
    try:
        base_num = Decimal(num_str)
    except InvalidOperation:
        return None, None, "unit"

    if is_million:
        return base_num * Decimal("1000000"), decimals, "million"
    if is_thousand:
        return base_num * Decimal("1000"), decimals, "thousand"
    return base_num, decimals, "unit"


def is_acceptable_rounding(
    reference_value: Decimal,
    displayed_raw: str,
) -> bool:
    """Check whether displayed_raw is an acceptable rounded representation of reference_value.

    Per SPEC Section 3.4:
    - If a slide displays '2.6 مليون' (1 decimal place in millions), round reference_value / 1e6
      to 1 decimal place and check exact match.
    - If a slide displays '1.90 مليون' (2 decimal places in millions), round reference_value / 1e6
      to 2 decimal places and check exact match.
    - Never apply arbitrary % tolerance to exact unit values.
    """
    displayed_val, decimals, scale = parse_scaled_amount(displayed_raw)
    if displayed_val is None or decimals is None:
        return False

    if scale == "million":
        divisor = Decimal("1000000")
    elif scale == "thousand":
        divisor = Decimal("1000")
    else:
        return reference_value == displayed_val

    quant = Decimal("1") if decimals == 0 else Decimal("1").scaleb(-decimals)
    ref_scaled = (reference_value / divisor).quantize(quant, rounding=ROUND_HALF_UP)
    disp_scaled = (displayed_val / divisor).quantize(quant, rounding=ROUND_HALF_UP)
    return ref_scaled == disp_scaled


def extract_arabic_count(phrase: str) -> int | None:
    """Extract an integer count from Arabic numerals, dual nouns (مسارين), or number words."""
    norm = normalize_digits(phrase)
    digit_match = re.search(r"\b(\d+)\b", norm)
    if digit_match:
        return int(digit_match.group(1))
    # Dual forms like مسارين / مساران / وحدتين / وحدتان
    if re.search(r"(مسارين|مساران|وحدتين|وحدتان|شريكين|شريكان)", norm):
        return 2
    for word, val in ARABIC_WORD_NUMBERS.items():
        if re.search(rf"(?:^|\s){re.escape(word)}(?:\s|$)", norm):
            return val
    return None
