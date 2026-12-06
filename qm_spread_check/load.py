import json
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, NoReturn, Optional, Tuple

from .model import FEATURES, TABLE, InputError, Loan, RateTerms


def refuse_constant(name: str) -> NoReturn:
    raise InputError("invalid JSON constant")


def refuse_float(text: str) -> NoReturn:
    raise InputError("a number with a fraction or exponent is not allowed; money and rates are strings")


def parse_json(text: str) -> Any:
    try:
        return json.loads(text, parse_constant=refuse_constant, parse_float=refuse_float)
    except (ValueError, RecursionError):
        raise InputError("invalid JSON")


def need(node: Any, key: str, where: str) -> Any:
    if not isinstance(node, dict):
        raise InputError("%s must be an object" % where)
    if key not in node:
        raise InputError("%s is missing %s" % (where, key))
    return node[key]


def whole(value: Any, name: str, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < low or value > high:
        raise InputError("%s must be a whole number from %d to %d" % (name, low, high))
    return value


def flag(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        raise InputError("%s must be true or false" % name)
    return value


def choice(value: Any, name: str, allowed: Tuple[str, ...]) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise InputError("%s must be one of %s" % (name, ", ".join(allowed)))
    return value


def decimal_text(value: Any, name: str, places: int, whole_digits: int) -> Decimal:
    if not isinstance(value, str) or value == "":
        raise InputError("%s must be a non-negative string such as 12.50" % name)
    head, dot, tail = value.partition(".")
    digits = head + tail
    if head == "" or (dot == "." and tail == "") or not digits.isascii() or not digits.isdigit() or "." in tail:
        raise InputError("%s must be a non-negative string such as 12.50" % name)
    if len(head) > whole_digits or len(tail) > places:
        raise InputError("%s has too many digits" % name)
    return Decimal(value)


def amount(value: Any, name: str) -> Decimal:
    return decimal_text(value, name, 2, 10)


def rate(value: Any, name: str) -> Decimal:
    return decimal_text(value, name, 4, 3)


def load_date(value: Any, name: str) -> date:
    if not isinstance(value, str) or len(value) != 10 or value[4] != "-" or value[7] != "-" or not (value[:4] + value[5:7] + value[8:]).isdigit() or not value.isascii():
        raise InputError("%s must be YYYY-MM-DD" % name)
    try:
        found = date(int(value[:4]), int(value[5:7]), int(value[8:]))
    except ValueError:
        raise InputError("%s is not a valid date" % name)
    if not 1990 <= found.year <= 2100:
        raise InputError("%s must be from 1990 to 2100" % name)
    return found


def load_rate(node: Any) -> RateTerms:
    kind = choice(need(node, "type", "rate"), "rate type", ("fixed", "arm", "step"))
    zero = Decimal(0)
    if kind == "fixed":
        return RateTerms(kind, rate(need(node, "rate", "rate"), "rate"), 0, 0, zero, zero, zero, [])
    if kind == "arm":
        initial = rate(need(node, "initial_rate", "rate"), "initial_rate")
        first = whole(need(node, "first_change_payment", "rate"), "first_change_payment", 2, 1200)
        every = whole(need(node, "change_every_payments", "rate"), "change_every_payments", 1, 1200)
        top = rate(need(node, "lifetime_max", "rate"), "lifetime_max")
        if top < initial:
            raise InputError("lifetime_max is below initial_rate")
        return RateTerms(kind, initial, first, every, rate(need(node, "first_cap", "rate"), "first_cap"),
                         rate(need(node, "periodic_cap", "rate"), "periodic_cap"), top, [])
    items = need(node, "steps", "rate")
    if not isinstance(items, list) or not 1 <= len(items) <= 50:
        raise InputError("steps must be a list of 1 to 50 entries")
    steps = [(whole(need(s, "from_payment", "step"), "from_payment", 1, 1200), rate(need(s, "rate", "step"), "step rate")) for s in items]
    if steps[0][0] != 1 or any(steps[i][0] >= steps[i + 1][0] for i in range(len(steps) - 1)):
        raise InputError("steps must start at payment 1 and rise in from_payment")
    return RateTerms(kind, steps[0][1], 0, 0, zero, zero, zero, steps)


def load_features(node: Any, where: str) -> Dict[str, bool]:
    return {name: flag(need(node, name, where), name) for name in FEATURES}


def load_loan(node: Any, index: int) -> Loan:
    where = "loan %d" % (index + 1)
    loan_id = need(node, "id", where)
    if not isinstance(loan_id, str) or loan_id == "" or len(loan_id) > 40 or not loan_id.isprintable() or " " in loan_id:
        raise InputError("%s id must be a short word without spaces" % where)
    where = "loan " + loan_id
    year = whole(need(node, "threshold_year", where), "threshold_year", min(TABLE), max(TABLE))
    declared: Optional[Decimal] = None
    if node.get("declared_max_rate_5yr") is not None:
        declared = rate(node["declared_max_rate_5yr"], "declared_max_rate_5yr")
    start = load_date(need(node, "first_full_period_start", where), "first_full_period_start")
    end = load_date(need(node, "term_end", where), "term_end")
    if end <= start:
        raise InputError("%s: term_end must be after first_full_period_start" % where)
    return Loan(loan_id, year, choice(need(node, "lien", where), "lien", ("first", "subordinate")),
                flag(need(node, "manufactured_home", where), "manufactured_home"), amount(need(node, "loan_amount", where), "loan_amount"),
                rate(need(node, "apr", where), "apr"), rate(need(node, "apor", where), "apor"), load_rate(need(node, "rate", where)),
                declared, load_features(need(node, "features", where), "features"), start, end)


def load_loans(text: str) -> List[Loan]:
    items = need(parse_json(text), "loans", "the file")
    if not isinstance(items, list) or not 1 <= len(items) <= 200:
        raise InputError("loans must be a list of 1 to 200 entries")
    found = [load_loan(item, i) for i, item in enumerate(items)]
    if len(set(x.loan_id for x in found)) != len(found):
        raise InputError("loan ids must be unique")
    return found
