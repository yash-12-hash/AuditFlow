import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

COUNTRY_ALIASES: dict[str, str] = {
    "de": "DE",
    "deu": "DE",
    "germany": "DE",
    "deutschland": "DE",
    "federal republic of germany": "DE",
    "in": "IN",
    "ind": "IN",
    "india": "IN",
    "republic of india": "IN",
    "vn": "VN",
    "vnm": "VN",
    "vietnam": "VN",
    "viet nam": "VN",
    "us": "US",
    "usa": "US",
    "united states": "US",
    "united states of america": "US",
    "cn": "CN",
    "chn": "CN",
    "china": "CN",
    "peoples republic of china": "CN",
    "gb": "GB",
    "gbr": "GB",
    "uk": "GB",
    "united kingdom": "GB",
    "jp": "JP",
    "jpn": "JP",
    "japan": "JP",
    "ae": "AE",
    "are": "AE",
    "uae": "AE",
    "united arab emirates": "AE",
    "sg": "SG",
    "sgp": "SG",
    "singapore": "SG",
    "fr": "FR",
    "fra": "FR",
    "france": "FR",
    "it": "IT",
    "ita": "IT",
    "italy": "IT",
    "kr": "KR",
    "kor": "KR",
    "south korea": "KR",
    "republic of korea": "KR",
}

WEIGHT_FACTORS_TO_KG: dict[str, Decimal] = {
    "kg": Decimal("1"),
    "kgs": Decimal("1"),
    "kilogram": Decimal("1"),
    "kilograms": Decimal("1"),
    "g": Decimal("0.001"),
    "gram": Decimal("0.001"),
    "grams": Decimal("0.001"),
    "mt": Decimal("1000"),
    "tonne": Decimal("1000"),
    "tonnes": Decimal("1000"),
    "metric tonne": Decimal("1000"),
    "metric tonnes": Decimal("1000"),
    "lb": Decimal("0.45359237"),
    "lbs": Decimal("0.45359237"),
}

QUANTITY_UNIT_ALIASES: dict[str, str] = {
    "unit": "units",
    "units": "units",
    "pc": "pieces",
    "pcs": "pieces",
    "piece": "pieces",
    "pieces": "pieces",
    "carton": "cartons",
    "cartons": "cartons",
    "ctn": "cartons",
    "ctns": "cartons",
    "box": "boxes",
    "boxes": "boxes",
    "set": "sets",
    "sets": "sets",
    "kg": "kg",
    "kgs": "kg",
    "mt": "mt",
    "tonne": "mt",
    "tonnes": "mt",
}

CURRENCY_ALIASES: dict[str, str] = {
    "$": "USD",
    "us$": "USD",
    "usd": "USD",
    "€": "EUR",
    "eur": "EUR",
    "₹": "INR",
    "rs": "INR",
    "inr": "INR",
    "£": "GBP",
    "gbp": "GBP",
    "jpy": "JPY",
    "aed": "AED",
    "sgd": "SGD",
}


def normalize_whitespace_unicode(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = unicodedata.normalize("NFKC", value)
    cleaned = re.sub(r"\s+", " ", normalized).strip()
    return cleaned or None


def normalize_country(value: str | None) -> str | None:
    cleaned = normalize_whitespace_unicode(value)
    if not cleaned:
        return None
    key = re.sub(r"[^a-z\s]", "", cleaned.lower()).strip()
    if key in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[key]
    if len(cleaned) == 2 and cleaned.isalpha():
        return cleaned.upper()
    return cleaned.upper()


def normalize_currency(value: str | None) -> str | None:
    cleaned = normalize_whitespace_unicode(value)
    if not cleaned:
        return None
    key = cleaned.lower()
    return CURRENCY_ALIASES.get(key, cleaned.upper())


def parse_decimal(value: str | int | float | Decimal | None) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    s = normalize_whitespace_unicode(str(value))
    if not s:
        return None
    s = re.sub(r"[,$\€₹£\s]", "", s)
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def normalize_weight_to_kg(
    value: str | Decimal | None, unit: str | None
) -> tuple[Decimal | None, str | None]:
    dec = parse_decimal(value)
    if dec is None:
        return None, None
    u = (normalize_whitespace_unicode(unit) or "kg").lower()
    factor = WEIGHT_FACTORS_TO_KG.get(u)
    if factor is None:
        return dec, u
    return (dec * factor).quantize(Decimal("0.0001")), "kg"


def normalize_quantity_unit(unit: str | None) -> str | None:
    cleaned = normalize_whitespace_unicode(unit)
    if not cleaned:
        return None
    return QUANTITY_UNIT_ALIASES.get(cleaned.lower(), cleaned.lower())


def normalize_identifier(value: str | None) -> str | None:
    cleaned = normalize_whitespace_unicode(value)
    if not cleaned:
        return None
    return re.sub(r"[\s\-]", "", cleaned).upper()


def normalize_party_name(value: str | None) -> str | None:
    cleaned = normalize_whitespace_unicode(value)
    if not cleaned:
        return None
    lowered = cleaned.lower()
    lowered = re.sub(
        r"\b(pvt|private|ltd|limited|inc|llc|gmbh|co|corp|corporation)\b\.?", "", lowered
    )
    lowered = re.sub(r"[^a-z0-9\s]", " ", lowered)
    return re.sub(r"\s+", " ", lowered).strip().upper() or cleaned.upper()


@dataclass
class ParsedDateResult:
    iso_date: date | None
    ambiguous: bool
    raw: str


def normalize_date(value: str | None) -> ParsedDateResult | None:
    cleaned = normalize_whitespace_unicode(value)
    if not cleaned:
        return None

    # ISO YYYY-MM-DD
    m_iso = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", cleaned)
    if m_iso:
        try:
            d = date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
            return ParsedDateResult(iso_date=d, ambiguous=False, raw=cleaned)
        except ValueError:
            return ParsedDateResult(iso_date=None, ambiguous=True, raw=cleaned)

    # Named month: 12 Jan 2026 or Jan 12, 2026
    for fmt in ("%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y"):
        try:
            d = datetime.strptime(cleaned, fmt).date()
            return ParsedDateResult(iso_date=d, ambiguous=False, raw=cleaned)
        except ValueError:
            pass

    # Slash or dash: DD/MM/YYYY vs MM/DD/YYYY
    m_slash = re.fullmatch(r"(\d{1,2})[\/\-](\d{1,2})[\/\-](\d{4})", cleaned)
    if m_slash:
        a, b, y = int(m_slash.group(1)), int(m_slash.group(2)), int(m_slash.group(3))
        if a <= 12 and b <= 12 and a != b:
            # Ambiguous between DD/MM and MM/DD -> require review
            return ParsedDateResult(iso_date=None, ambiguous=True, raw=cleaned)
        try:
            if a > 12:
                return ParsedDateResult(iso_date=date(y, b, a), ambiguous=False, raw=cleaned)
            if b > 12:
                return ParsedDateResult(iso_date=date(y, a, b), ambiguous=False, raw=cleaned)
            return ParsedDateResult(iso_date=date(y, b, a), ambiguous=False, raw=cleaned)
        except ValueError:
            return ParsedDateResult(iso_date=None, ambiguous=True, raw=cleaned)

    return ParsedDateResult(iso_date=None, ambiguous=True, raw=cleaned)


def normalize_field_value(
    field_name: str, raw_value: str | None, unit: str | None = None
) -> tuple[str | None, str | None]:
    """Return (normalized_value_str, normalized_unit)."""
    if raw_value is None:
        return None, unit
    if field_name in {"country_of_origin", "destination_country"}:
        return normalize_country(raw_value), None
    if field_name == "currency":
        return normalize_currency(raw_value), None
    if field_name in {"gross_weight", "net_weight"}:
        kg, u = normalize_weight_to_kg(raw_value, unit)
        return (str(kg) if kg is not None else None), u
    if field_name in {"item_quantity", "package_count", "unit_price", "total_invoice_value"}:
        dec = parse_decimal(raw_value)
        norm_u = normalize_quantity_unit(unit) if field_name == "item_quantity" else unit
        return (str(dec) if dec is not None else None), norm_u
    if field_name in {"container_number", "transport_id", "invoice_number", "shipment_reference"}:
        return normalize_identifier(raw_value), None
    if field_name in {"exporter_name", "importer_name", "consignor_name", "consignee_name"}:
        return normalize_party_name(raw_value), None
    if "date" in field_name:
        parsed = normalize_date(raw_value)
        if parsed and parsed.iso_date:
            return parsed.iso_date.isoformat(), None
        return normalize_whitespace_unicode(raw_value), None
    return normalize_whitespace_unicode(raw_value), unit
