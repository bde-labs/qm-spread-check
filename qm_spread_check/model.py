from datetime import date
from decimal import Context, Decimal, ROUND_HALF_UP
from typing import Dict, List, NamedTuple, Optional, Tuple

MAX_FILE_BYTES = 200000
CTX = Context(prec=40, rounding=ROUND_HALF_UP)
WINDOW = 60
FEATURES = ("negative_amortization", "interest_only", "balloon", "graduated_payment", "single_payment")
REASONS = {"negative_amortization": "negative amortization (1026.43(e)(2)(i))",
           "interest_only": "interest-only payments (1026.43(e)(2)(i))",
           "balloon": "balloon payment (1026.43(e)(2)(i))",
           "graduated_payment": "graduated payments defer principal (1026.43(e)(2)(i), comment (i)-1)",
           "single_payment": "single-payment loan (1026.43(e)(2)(i))"}
# threshold year -> (upper, lower) loan amounts; comment 43(e)(2)(vi)-3.i-v
TABLE: Dict[int, Tuple[Decimal, Decimal]] = {
    2022: (Decimal("114847"), Decimal("68908")), 2023: (Decimal("124331"), Decimal("74599")),
    2024: (Decimal("130461"), Decimal("78277")), 2025: (Decimal("134841"), Decimal("80905")),
    2026: (Decimal("137958"), Decimal("82775")),
}
LIMITS = {"A": Decimal("2.25"), "B": Decimal("3.5"), "C": Decimal("6.5"), "D": Decimal("6.5"), "E": Decimal("3.5"), "F": Decimal("6.5")}


class InputError(Exception):
    pass


class RateTerms(NamedTuple):
    kind: str
    rate: Decimal
    first_change: int
    every: int
    first_cap: Decimal
    periodic_cap: Decimal
    lifetime_max: Decimal
    steps: List[Tuple[int, Decimal]]


class Loan(NamedTuple):
    loan_id: str
    year: int
    lien: str
    manufactured: bool
    amount: Decimal
    apr: Decimal
    apor: Decimal
    terms: RateTerms
    declared_max: Optional[Decimal]
    features: Dict[str, bool]
    start: date
    end: date


class Finding(NamedTuple):
    file: str
    loan_id: str
    check: str
    severity: str
    message: str


Row = Tuple[str, str, str]
Rows = List[Row]


def places(value: Decimal, count: int) -> str:
    return format(value.quantize(Decimal(1).scaleb(-count), rounding=ROUND_HALF_UP, context=CTX), "f")


def plain(value: Decimal) -> str:
    return format(value, "f")
