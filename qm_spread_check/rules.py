from datetime import date
from decimal import Decimal
from typing import List, Tuple

from .model import FEATURES, LIMITS, REASONS, TABLE, WINDOW, Loan, RateTerms, Rows, plain, places

PRESUMPTION = {"first": Decimal("1.5"), "subordinate": Decimal("3.5")}


def category(loan: Loan) -> str:
    upper, lower = TABLE[loan.year]
    if loan.lien == "subordinate":
        return "E" if loan.amount >= lower else "F"
    if loan.amount >= upper:
        return "A"
    if loan.manufactured:
        return "D"
    return "B" if loan.amount >= lower else "C"


def max_rate(terms: RateTerms) -> Tuple[Decimal, bool]:
    """Highest rate over payments 1-60, and whether a change falls on payment 61."""
    if terms.kind == "fixed":
        return terms.rate, False
    if terms.kind == "step":
        inside = [r for p, r in terms.steps if p <= WINDOW]
        return max(inside), any(p == WINDOW + 1 for p, r in terms.steps)
    current, payment, first, at_edge = terms.rate, terms.first_change, True, False
    while payment <= WINDOW + 1:
        if payment == WINDOW + 1:
            at_edge = True
        else:
            current = min(current + (terms.first_cap if first else terms.periodic_cap), terms.lifetime_max)
        first, payment = False, payment + terms.every
    return current, at_edge


def tier_rows(loan: Loan) -> Tuple[Rows, str]:
    cat = category(loan)
    upper, lower = TABLE[loan.year]
    text = "category %s, limit %s (%d tiers: upper %s, lower %s; %s lien%s)" % (
        cat, plain(LIMITS[cat]), loan.year, places(upper, 2), places(lower, 2), loan.lien, ", manufactured home" if loan.manufactured else "")
    return [("tier", "info", text)], cat


def spread_rows(loan: Loan, cat: str) -> Tuple[Rows, str]:
    spread, limit = loan.apr - loan.apor, LIMITS[cat]
    text = "APR %s minus APOR %s is %s points (limit %s, fails at or above)" % (places(loan.apr, 3), places(loan.apor, 3), places(spread, 3), plain(limit))
    if spread >= limit:
        return [("spread", "fail", "price test failed: " + text)], "fail"
    status = "rebuttable-presumption" if spread >= PRESUMPTION[loan.lien] else "safe-harbor"
    return [("spread", "info", "%s: %s" % (status, text))], status


def rate_rows(loan: Loan) -> Rows:
    rows: Rows = []
    top, edge = max_rate(loan.terms)
    rows.append(("max-rate-5yr", "info", "highest rate over payments 1-%d is %s" % (WINDOW, places(top, 3))))
    if edge:
        rows.append(("max-rate-5yr", "info", "a change on payment %d is outside the window; the commentary does not settle that boundary" % (WINDOW + 1)))
    if loan.declared_max is not None and loan.declared_max != top:
        rows.append(("max-rate-5yr", "error", "declared_max_rate_5yr: expected %s, stated %s" % (places(top, 3), places(loan.declared_max, 3))))
    if loan.apr < top:
        rows.append(("max-rate-5yr", "warning", "APR %s is below the maximum rate %s; the APR looks computed on the initial rate" % (places(loan.apr, 3), places(top, 3))))
    return rows


def thirty_years(start: date) -> date:
    try:
        return date(start.year + 30, start.month, start.day)
    except ValueError:
        return date(start.year + 30, 3, 1)


def feature_rows(loan: Loan) -> Rows:
    rows: Rows = [("features", "fail", "not a General QM: " + REASONS[name]) for name in FEATURES if loan.features[name]]
    limit = thirty_years(loan.start)
    if loan.end > limit:
        rows.append(("features", "fail", "not a General QM: term ends %s, after %s, 30 years from the first full period (1026.43(e)(2)(ii))" % (loan.end.isoformat(), limit.isoformat())))
    return rows


def check_loan(loan: Loan) -> Rows:
    rows, cat = tier_rows(loan)
    more, status = spread_rows(loan, cat)
    rows = rows + more + rate_rows(loan) + feature_rows(loan)
    if any(sev == "fail" for _, sev, _ in rows):
        rows.append(("verdict", "fail", "general-qm=fail"))
    else:
        rows.append(("verdict", "info", "general-qm=pass status=%s" % status))
    return rows
