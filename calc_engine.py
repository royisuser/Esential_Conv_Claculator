"""
FPPL SiteCalc — Construction & Currency Unit Engine.
Supports bidirectional conversion for Length, Area, Volume, and Currency,
plus raw arithmetic and tagged variable recall (@tag / #tag).
"""

from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

FT_TO_M = 0.3048
IN_TO_M = 0.0254
YD_TO_M = 0.9144
SQFT_TO_SQM = FT_TO_M ** 2
SQYD_TO_SQM = YD_TO_M ** 2
ACRE_TO_SQM = 4046.8564224
CUFT_TO_CUM = FT_TO_M ** 3
BRASS_TO_CUM = 100.0 * CUFT_TO_CUM
LITER_TO_CUM = 0.001

APP_DIR = Path(__file__).resolve().parent
RATES_FILE = APP_DIR / "currency_rates.json"

# Offline fallback rates relative to 1 USD
DEFAULT_FX_RATES: Dict[str, float] = {
    "USD": 1.0,
    "INR": 84.50,
    "EUR": 0.92,
    "GBP": 0.79,
    "AED": 3.6725,
    "SGD": 1.34,
    "SAR": 3.75,
    "JPY": 152.0,
}

CATEGORY_UNITS: Dict[str, List[str]] = {
    "LEN": ["ft", "ft-in", "m", "mm", "cm", "in", "yd"],
    "AREA": ["sq.ft", "sq.m", "sq.yd", "acre"],
    "VOL": ["cu.ft", "cu.m", "brass", "L"],
    "CURR": ["INR", "USD", "AED", "EUR", "GBP", "SGD", "SAR", "JPY"],
}

DEFAULT_PAIR: Dict[str, Tuple[str, str]] = {
    "LEN": ("ft", "m"),
    "AREA": ("sq.ft", "sq.m"),
    "VOL": ("cu.ft", "cu.m"),
    "CURR": ("INR", "USD"),
}

UNIT_LABELS: Dict[str, str] = {
    "ft": "Feet (ft)",
    "ft-in": "Feet & Inches (ft-in)",
    "m": "Meters (m)",
    "mm": "Millimeters (mm)",
    "cm": "Centimeters (cm)",
    "in": "Inches (in)",
    "yd": "Yards (yd)",
    "sq.ft": "Square Feet (sq.ft)",
    "sq.m": "Square Meters (sq.m)",
    "sq.yd": "Square Yards (sq.yd)",
    "acre": "Acres (acre)",
    "cu.ft": "Cubic Feet (cu.ft)",
    "cu.m": "Cubic Meters (cu.m)",
    "brass": "Brass (100 cu.ft)",
    "L": "Liters (L)",
    "INR": "Indian Rupee (INR ₹)",
    "USD": "US Dollar (USD $)",
    "AED": "UAE Dirham (AED)",
    "EUR": "Euro (EUR €)",
    "GBP": "British Pound (GBP £)",
    "SGD": "Singapore Dollar (SGD)",
    "SAR": "Saudi Riyal (SAR)",
    "JPY": "Japanese Yen (JPY ¥)",
}

CURRENCY_SYMBOLS: Dict[str, str] = {
    "INR": "₹",
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "AED": "AED ",
    "SGD": "S$",
    "SAR": "SAR ",
    "JPY": "¥",
}


class CalcError(Exception):
    """Raised on invalid syntax or incompatible unit operations."""


@dataclass(frozen=True)
class Qty:
    """
    Quantity stored in base units:
      dim=0: scalar
      dim=1: meters (m)
      dim=2: square meters (m^2)
      dim=3: cubic meters (m^3)
      dim=4: currency in USD
    """
    val: float
    dim: int


def dim_name(dim: int) -> str:
    return {
        0: "Scalar",
        1: "Length",
        2: "Area",
        3: "Volume",
        4: "Currency",
    }.get(dim, f"Dim({dim})")


def load_fx_rates() -> Dict[str, float]:
    rates = dict(DEFAULT_FX_RATES)
    if RATES_FILE.exists():
        try:
            data = json.loads(RATES_FILE.read_text(encoding="utf-8"))
            for k, v in data.get("rates", {}).items():
                if k in rates and isinstance(v, (int, float)) and v > 0:
                    rates[k] = float(v)
        except (OSError, json.JSONDecodeError):
            pass
    return rates


def fetch_live_fx_rates() -> Optional[Dict[str, float]]:
    """Fetch latest USD-based FX rates and cache locally. Returns None on failure."""
    url = "https://open.er-api.com/v6/latest/USD"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "FPPL-SiteCalc/1.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        api_rates = payload.get("rates", {})
        if not api_rates:
            return None
        updated = dict(DEFAULT_FX_RATES)
        for k in updated:
            if k in api_rates and api_rates[k] > 0:
                updated[k] = float(api_rates[k])
        RATES_FILE.write_text(
            json.dumps({"base": "USD", "updated": payload.get("time_last_update_utc", ""), "rates": updated}, indent=2),
            encoding="utf-8",
        )
        return updated
    except Exception:
        return None


def unit_to_base_scale(unit: str, fx_rates: Dict[str, float]) -> Tuple[int, float]:
    """Return (dim, multiplier_to_base) for a given unit label."""
    u = unit.strip()
    ul = u.lower()
    if ul in ("ft", "ft-in", "'"):
        return 1, FT_TO_M
    if ul in ("in", '"'):
        return 1, IN_TO_M
    if ul == "m":
        return 1, 1.0
    if ul == "mm":
        return 1, 0.001
    if ul == "cm":
        return 1, 0.01
    if ul == "yd":
        return 1, YD_TO_M
    if ul in ("sq.ft", "sqft", "sft", "sf"):
        return 2, SQFT_TO_SQM
    if ul in ("sq.m", "sqm", "m2", "m²"):
        return 2, 1.0
    if ul in ("sq.yd", "sqyd"):
        return 2, SQYD_TO_SQM
    if ul == "acre":
        return 2, ACRE_TO_SQM
    if ul in ("cu.ft", "cuft", "cft", "cf"):
        return 3, CUFT_TO_CUM
    if ul in ("cu.m", "cum", "m3", "m³"):
        return 3, 1.0
    if ul == "brass":
        return 3, BRASS_TO_CUM
    if ul == "l":
        return 3, LITER_TO_CUM
    uu = u.upper()
    if uu in fx_rates:
        # 1 unit of currency = (1 / rate) USD
        return 4, 1.0 / fx_rates[uu]
    raise CalcError(f"Unknown unit '{unit}'")


def format_ft_in(feet: float) -> str:
    """Format decimal feet into feet-inches (e.g. 16.75 -> 16' 9\")."""
    sign = "-" if feet < 0 else ""
    total_in = abs(feet) * 12.0
    ft_part = int(total_in // 12)
    in_part = total_in - (ft_part * 12)
    in_rounded = round(in_part, 2)
    if in_rounded >= 12.0:
        ft_part += 1
        in_rounded = 0.0
    if abs(in_rounded - round(in_rounded)) < 1e-6:
        in_str = f"{int(round(in_rounded))}"
    else:
        in_str = f"{in_rounded:g}"
    return f"{sign}{ft_part}' {in_str}\""


def format_num(val: float, decimals: int = 3) -> str:
    if abs(val) < 1e-12:
        return "0"
    rounded = round(val, decimals)
    if abs(rounded - round(rounded)) < 1e-9:
        return f"{int(round(rounded)):,}"
    s = f"{rounded:,.{decimals}f}"
    return s.rstrip("0").rstrip(".")


def qty_to_unit_str(qty: Qty, target_unit: str, fx_rates: Dict[str, float]) -> Tuple[str, str]:
    """
    Convert Qty to target_unit.
    Returns (plain_value_str, value_with_unit_str).
    """
    if qty.dim == 0 or target_unit == "RAW":
        s = format_num(qty.val, 4)
        return s, s

    t_dim, scale = unit_to_base_scale(target_unit, fx_rates)
    if qty.dim != t_dim:
        # Cross-dimension fallback (e.g., user multiplied ft * ft in LEN mode)
        return format_qty_auto(qty, fx_rates)

    converted = qty.val / scale
    if target_unit == "ft-in":
        fi = format_ft_in(converted)
        return fi, fi

    decimals = 2 if t_dim in (2, 4) else 3
    if target_unit in ("mm", "JPY"):
        decimals = 1
    num_s = format_num(converted, decimals)
    if t_dim == 4:
        sym = CURRENCY_SYMBOLS.get(target_unit.upper(), "")
        return num_s, f"{sym}{num_s} {target_unit.upper()}".strip()
    return num_s, f"{num_s} {target_unit}"


def format_qty_auto(qty: Qty, fx_rates: Dict[str, float]) -> Tuple[str, str]:
    """Fallback formatter when expression dimension differs from target unit."""
    if qty.dim == 1:
        s = format_num(qty.val / FT_TO_M, 3)
        return s, f"{s} ft"
    if qty.dim == 2:
        s = format_num(qty.val / SQFT_TO_SQM, 2)
        return s, f"{s} sq.ft"
    if qty.dim == 3:
        s = format_num(qty.val / CUFT_TO_CUM, 2)
        return s, f"{s} cu.ft"
    if qty.dim == 4:
        s = format_num(qty.val * fx_rates.get("INR", 84.5), 2)
        return s, f"₹{s} INR"
    s = format_num(qty.val, 4)
    return s, s


# Token specification for expression lexer
_TOKEN_RE = re.compile(
    r"""
    \s*
    (
        [@#][A-Za-z0-9_]+                                         # @tag or #tag
      | \d+(?:\.\d+)?\s*'\s*\d+(?:\.\d+)?\s*"?                    # 12'6" or 12'6
      | \d+(?:\.\d+)?\s*(?:cu\.?ft|cuft|cft|cf|cu\.?m|cum|m3|m³)  # volume units
      | \d+(?:\.\d+)?\s*(?:sq\.?ft|sqft|sft|sf|sq\.?m|sqm|m2|m²|sq\.?yd|sqyd)
      | \d+(?:\.\d+)?\s*(?:brass|acre|mm|cm|yd|ft|in|m|l|'|")
      | \d+(?:\.\d+)?\s*(?:inr|usd|eur|gbp|aed|sgd|sar|jpy)       # currencies
      | \d+(?:\.\d+)?                                             # bare number (allows commas stripped earlier)
      | [+\-*/()]
    )
    """,
    re.VERBOSE | re.IGNORECASE,
)


def _parse_literal(
    tok: str,
    default_dim: int,
    default_scale: float,
    fx_rates: Dict[str, float],
) -> Tuple[Qty, bool]:
    t = tok.strip()
    tl = t.lower()

    # Feet-inches: e.g. 12'6" or 12'6
    m_fi = re.fullmatch(r"(\d+(?:\.\d+)?)\s*'\s*(\d+(?:\.\d+)?)\s*\"?", tl)
    if m_fi:
        ft = float(m_fi.group(1))
        inch = float(m_fi.group(2))
        return Qty(ft * FT_TO_M + inch * IN_TO_M, 1), False

    # Number + explicit unit
    m_u = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([a-z'\"][a-z0-9.²³'\"]*)", tl)
    if m_u:
        num = float(m_u.group(1))
        u = m_u.group(2)
        dim, scale = unit_to_base_scale(u, fx_rates)
        return Qty(num * scale, dim), False

    # Bare number
    num = float(tl)
    if default_dim == 0:
        return Qty(num, 0), True
    return Qty(num * default_scale, default_dim), True


class _Parser:
    def __init__(
        self,
        tokens: list[str],
        default_dim: int,
        default_scale: float,
        tags: Dict[str, Qty],
        fx_rates: Dict[str, float],
    ):
        self.tokens = tokens
        self.pos = 0
        self.default_dim = default_dim
        self.default_scale = default_scale
        self.tags = tags
        self.fx_rates = fx_rates

    def peek(self) -> Optional[str]:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def consume(self) -> str:
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def parse(self) -> Qty:
        if not self.tokens:
            raise CalcError("Empty expression")
        res, _ = self._expr()
        if self.pos < len(self.tokens):
            raise CalcError(f"Unexpected token '{self.tokens[self.pos]}'")
        return res

    def _expr(self) -> Tuple[Qty, bool]:
        left, left_bare = self._term()
        while self.peek() in ("+", "-"):
            op = self.consume()
            right, _ = self._term()
            if left.dim != right.dim:
                raise CalcError(f"Cannot {op} {dim_name(left.dim)} and {dim_name(right.dim)}")
            left = Qty(left.val + right.val, left.dim) if op == "+" else Qty(left.val - right.val, left.dim)
            left_bare = False
        return left, left_bare

    def _term(self) -> Tuple[Qty, bool]:
        left, left_bare = self._factor()
        while self.peek() in ("*", "/"):
            op = self.consume()
            right, right_bare = self._factor()
            if right_bare and left.dim > 0:
                raw_val = right.val / self.default_scale if self.default_scale else right.val
                if op == "*":
                    left = Qty(left.val * raw_val, left.dim)
                else:
                    if abs(raw_val) < 1e-15:
                        raise CalcError("Division by zero")
                    left = Qty(left.val / raw_val, left.dim)
            else:
                if op == "*":
                    if left.dim > 0 and right.dim > 0 and (left.dim + right.dim > 3):
                        raise CalcError("Incompatible unit multiplication")
                    left = Qty(left.val * right.val, left.dim + right.dim)
                else:
                    if abs(right.val) < 1e-15:
                        raise CalcError("Division by zero")
                    if left.dim < right.dim:
                        raise CalcError(f"Cannot divide {dim_name(left.dim)} by {dim_name(right.dim)}")
                    left = Qty(left.val / right.val, left.dim - right.dim)
            left_bare = False
        return left, left_bare

    def _factor(self) -> Tuple[Qty, bool]:
        tok = self.peek()
        if tok is None:
            raise CalcError("Unexpected end of expression")
        if tok == "+":
            self.consume()
            return self._factor()
        if tok == "-":
            self.consume()
            q, bare = self._factor()
            return Qty(-q.val, q.dim), bare
        if tok == "(":
            self.consume()
            q, _ = self._expr()
            if self.peek() != ")":
                raise CalcError("Missing closing ')'")
            self.consume()
            return q, False
        self.consume()
        if tok.startswith("@") or tok.startswith("#"):
            key = tok[1:].lower()
            if key not in self.tags:
                raise CalcError(f"Unknown tag '{tok}'")
            return self.tags[key], False
        return _parse_literal(tok, self.default_dim, self.default_scale, self.fx_rates)


def tokenize(expr: str) -> list[str]:
    # Strip thousands commas inside numbers like 1,250.50 -> 1250.50
    cleaned = re.sub(r"(?<=\d),(?=\d)", "", expr)
    tokens: list[str] = []
    idx = 0
    n = len(cleaned)
    while idx < n:
        if cleaned[idx].isspace():
            idx += 1
            continue
        m = _TOKEN_RE.match(cleaned, idx)
        if not m:
            raise CalcError(f"Invalid syntax near '{cleaned[idx:idx+10]}'")
        tokens.append(m.group(1))
        idx = m.end()
    return tokens


def extract_inline_tag(expr: str) -> Tuple[str, Optional[str]]:
    """
    Extract optional runtime tag from expression:
      - Trailing: '12.5 + 4.2 @gf1' or '12.5 #gf1' -> ('12.5 + 4.2', 'gf1')
      - Prefix:   'gf1 = 12.5 + 4.2'             -> ('12.5 + 4.2', 'gf1')
    Returns (clean_expr, tag_or_None).
    """
    s = expr.strip()
    # Prefix: tag = expr
    m_pre = re.fullmatch(r"([A-Za-z][A-Za-z0-9_]{0,23})\s*=\s*(.+)", s)
    if m_pre:
        return m_pre.group(2).strip(), m_pre.group(1)

    # Trailing: <expr> @tag  (must have whitespace before @/# and not follow an operator)
    m_post = re.match(r"^(.*\S)\s+[@#]([A-Za-z0-9_]{1,24})\s*$", s)
    if m_post:
        head = m_post.group(1).rstrip()
        if head and head[-1] not in "+-*/(":
            return head, m_post.group(2)

    return s, None


def evaluate(
    expr: str,
    active_unit: str = "ft",
    convert_on: bool = True,
    tags: Optional[Dict[str, Qty]] = None,
    fx_rates: Optional[Dict[str, float]] = None,
) -> Qty:
    """Evaluate expression where bare numbers use active_unit (or scalar if convert_on=False)."""
    rates = fx_rates or DEFAULT_FX_RATES
    if not convert_on or active_unit == "RAW":
        dim, scale = 0, 1.0
    else:
        dim, scale = unit_to_base_scale(active_unit, rates)
    tokens = tokenize(expr)
    parser = _Parser(tokens, default_dim=dim, default_scale=scale, tags=tags or {}, fx_rates=rates)
    return parser.parse()
