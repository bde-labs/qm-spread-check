import io
import json
import os
import unittest
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple, Union

from qm_spread_check.cli import main
from qm_spread_check.model import TABLE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = os.path.join(ROOT, "samples")
NL = chr(10)
Doc = Dict[str, Any]
FEAT = {"negative_amortization": False, "interest_only": False, "balloon": False, "graduated_payment": False, "single_payment": False}


def sample(name: str) -> Doc:
    with open(os.path.join(SAMPLES, name), "r", encoding="utf-8") as handle:
        found: Doc = json.load(handle)
    return found


def loan(lid: str = "L1", **changes: Any) -> Doc:
    base: Doc = {"id": lid, "threshold_year": 2026, "lien": "first", "manufactured_home": False, "loan_amount": "300000.00", "apr": "7.000",
                 "apor": "6.000", "rate": {"type": "fixed", "rate": "7.000"}, "features": dict(FEAT),
                 "first_full_period_start": "2026-04-01", "term_end": "2056-04-01"}
    base.update(changes)
    return base


def arm(first: int = 36, every: int = 12, top: str = "12.000") -> Doc:
    return {"type": "arm", "initial_rate": "5.000", "first_change_payment": first, "change_every_payments": every,
            "first_cap": "2.000", "periodic_cap": "2.000", "lifetime_max": top}


def run(source: Union[Doc, str, bytes], *flags: str) -> Tuple[int, str, str]:
    if isinstance(source, dict):
        source = json.dumps(source if "loans" in source else {"loans": [source]})
    data = source if isinstance(source, bytes) else source.encode("utf-8")
    out, err = io.StringIO(), io.StringIO()
    code = main(list(flags) + ["t.json"], out, err, lambda path: data)
    return code, out.getvalue(), err.getvalue()


def rows(out: str, check: str, severity: Optional[str] = None, lid: str = "L1") -> List[str]:
    found = [r for r in out.split(NL) if r.startswith("t.json:%s %s " % (lid, check))]
    return [r for r in found if severity is None or (" %s: " % severity) in r]


def verdict(out: str, lid: str = "L1") -> str:
    return rows(out, "verdict", None, lid)[0].split(": ", 1)[1]


def amount_loan(amount: str, year: int = 2026, **changes: Any) -> Doc:
    return loan(loan_amount=amount, threshold_year=year, **changes)


def cat_of(**changes: Any) -> str:
    return rows(run(loan(**changes))[1], "tier")[0].split("category ")[1][0]


def apr_loan(apr: str, **changes: Any) -> Doc:
    return loan(apr=apr, rate={"type": "fixed", "rate": "6.000"}, **changes)


class QmSpreadCheckTests(unittest.TestCase):
    def test_table_has_the_five_rows(self) -> None:
        expected = {2022: ("114847", "68908"), 2023: ("124331", "74599"), 2024: ("130461", "78277"), 2025: ("134841", "80905"), 2026: ("137958", "82775")}
        self.assertEqual({y: (str(a), str(b)) for y, (a, b) in TABLE.items()}, expected)

    def test_table_is_data_not_derived(self) -> None:
        self.assertNotEqual(Decimal("134841") * Decimal("1.023"), TABLE[2026][0])
        self.assertEqual(Decimal("134841") * Decimal("1.023"), Decimal("137942.343"))

    def test_first_lien_upper_boundary_2026(self) -> None:
        self.assertEqual(cat_of(loan_amount="137958.00"), "A")
        self.assertEqual(cat_of(loan_amount="137957.99"), "B")

    def test_first_lien_lower_boundary_2026(self) -> None:
        self.assertEqual(cat_of(loan_amount="82775.00"), "B")
        self.assertEqual(cat_of(loan_amount="82774.99"), "C")

    def test_manufactured_home_boundaries_2026(self) -> None:
        self.assertEqual(cat_of(loan_amount="137957.99", manufactured_home=True), "D")
        self.assertIn("limit 6.5", rows(run(loan(loan_amount="137957.99", manufactured_home=True))[1], "tier")[0])
        self.assertEqual(cat_of(loan_amount="137958.00", manufactured_home=True), "A")
        self.assertIn("limit 2.25", rows(run(loan(loan_amount="137958.00", manufactured_home=True))[1], "tier")[0])

    def test_subordinate_boundaries_2026(self) -> None:
        self.assertEqual(cat_of(loan_amount="82775.00", lien="subordinate"), "E")
        self.assertEqual(cat_of(loan_amount="82774.99", lien="subordinate"), "F")

    def test_comment_two_base_tier_example(self) -> None:
        self.assertEqual(cat_of(loan_amount="75000.00", threshold_year=2022), "B")

    def test_year_changes_the_tier(self) -> None:
        self.assertEqual(cat_of(loan_amount="135000.00", threshold_year=2025), "A")
        self.assertEqual(cat_of(loan_amount="135000.00", threshold_year=2026), "B")

    def test_first_lien_a_spread_boundary(self) -> None:
        code, out, _ = run(apr_loan("8.249"))
        self.assertEqual((code, verdict(out)), (0, "general-qm=pass status=rebuttable-presumption"))
        code, out, _ = run(apr_loan("8.250"))
        self.assertEqual((code, verdict(out)), (1, "general-qm=fail"))
        self.assertEqual(len(rows(out, "spread", "fail")), 1)

    def test_safe_harbor_ends_at_one_and_a_half(self) -> None:
        self.assertEqual(verdict(run(apr_loan("7.499"))[1]), "general-qm=pass status=safe-harbor")
        self.assertEqual(verdict(run(apr_loan("7.500"))[1]), "general-qm=pass status=rebuttable-presumption")

    def test_subordinate_e_spread_boundary(self) -> None:
        code, out, _ = run(apr_loan("9.499", lien="subordinate", loan_amount="90000.00"))
        self.assertEqual((code, verdict(out)), (0, "general-qm=pass status=safe-harbor"))
        code, out, _ = run(apr_loan("9.500", lien="subordinate", loan_amount="90000.00"))
        self.assertEqual((code, verdict(out)), (1, "general-qm=fail"))

    def test_category_c_spread_boundary(self) -> None:
        self.assertEqual(verdict(run(apr_loan("10.000", loan_amount="70000.00"))[1]), "general-qm=pass status=rebuttable-presumption")
        self.assertEqual(verdict(run(apr_loan("12.500", loan_amount="70000.00"))[1]), "general-qm=fail")

    def test_arm_maximum_rate_example(self) -> None:
        _, out, _ = run(loan(rate=arm()))
        self.assertIn("is 11.000", rows(out, "max-rate-5yr", "info")[0])

    def test_arm_lifetime_cap_limits_the_maximum(self) -> None:
        _, out, _ = run(loan(rate=arm(top="10.000")))
        self.assertIn("is 10.000", rows(out, "max-rate-5yr", "info")[0])

    def test_step_maximum_rate(self) -> None:
        steps = {"type": "step", "steps": [{"from_payment": 1, "rate": "6.500"}, {"from_payment": 25, "rate": "7.000"}, {"from_payment": 60, "rate": "7.500"}]}
        _, out, _ = run(loan(rate=steps))
        self.assertIn("is 7.500", rows(out, "max-rate-5yr", "info")[0])

    def test_five_year_arm_changing_on_payment_sixty_counts(self) -> None:
        _, out, _ = run(loan(rate=arm(60, 12, "11.000")))
        self.assertIn("is 7.000", rows(out, "max-rate-5yr", "info")[0])
        self.assertEqual(len(rows(out, "max-rate-5yr", "info")), 1)

    def test_change_on_payment_sixty_one_is_outside_with_an_info_line(self) -> None:
        _, out, _ = run(loan(rate=arm(61, 12, "11.000")))
        found = rows(out, "max-rate-5yr", "info")
        self.assertIn("is 5.000", found[0])
        self.assertIn("payment 61 is outside the window", found[1])

    def test_fixed_rate_maximum(self) -> None:
        _, out, _ = run(loan(rate={"type": "fixed", "rate": "7.000"}))
        self.assertIn("is 7.000", rows(out, "max-rate-5yr", "info")[0])

    def test_declared_maximum_that_differs_is_an_error(self) -> None:
        code, out, _ = run(loan(rate=arm(), declared_max_rate_5yr="5.000"))
        self.assertEqual(code, 1)
        self.assertIn("expected 11.000, stated 5.000", rows(out, "max-rate-5yr", "error")[0])
        self.assertEqual(run(loan(rate=arm(), declared_max_rate_5yr="11.00"))[0], 0)

    def test_apr_below_the_maximum_rate_is_a_warning(self) -> None:
        code, out, _ = run(loan(rate=arm(), apr="6.000"))
        self.assertEqual(code, 0)
        self.assertIn("computed on the initial rate", rows(out, "max-rate-5yr", "warning")[0])

    def test_each_feature_alone_fails_with_its_reason(self) -> None:
        reasons = {"negative_amortization": "negative amortization", "interest_only": "interest-only", "balloon": "balloon",
                   "graduated_payment": "graduated payments defer principal", "single_payment": "single-payment"}
        for name, text in reasons.items():
            features = dict(FEAT)
            features[name] = True
            code, out, _ = run(loan(features=features))
            self.assertEqual((code, verdict(out)), (1, "general-qm=fail"))
            self.assertEqual(len(rows(out, "features", "fail")), 1)
            self.assertIn(text, rows(out, "features", "fail")[0])

    def test_term_of_thirty_years_passes_and_a_day_more_fails(self) -> None:
        self.assertEqual(run(loan(first_full_period_start="2014-04-01", term_end="2044-04-01"))[0], 0)
        code, out, _ = run(loan(first_full_period_start="2014-04-01", term_end="2044-04-02"))
        self.assertEqual(code, 1)
        self.assertIn("term ends 2044-04-02, after 2044-04-01", rows(out, "features", "fail")[0])

    def test_leap_day_start_allows_until_march_first(self) -> None:
        self.assertEqual(run(loan(first_full_period_start="2028-02-29", term_end="2058-03-01"))[0], 0)
        self.assertEqual(run(loan(first_full_period_start="2028-02-29", term_end="2058-03-02"))[0], 1)

    def test_valid_sample_exits_zero(self) -> None:
        code, out, _ = run(sample("valid.json"))
        self.assertEqual(code, 0)
        self.assertTrue(out.endswith("files: 1, loans: 5, pass: 5, fail: 0, errors: 0" + NL))
        self.assertEqual([verdict(out, i) for i in ("v-safe", "v-presumption", "v-cat-c", "v-mh-d", "v-second")],
                         ["general-qm=pass status=safe-harbor", "general-qm=pass status=rebuttable-presumption", "general-qm=pass status=rebuttable-presumption",
                          "general-qm=pass status=rebuttable-presumption", "general-qm=pass status=safe-harbor"])
        self.assertIn("category D", rows(out, "tier", "info", "v-mh-d")[0])

    def test_fail_sample_has_one_loan_per_failure_reason(self) -> None:
        code, out, _ = run(sample("fail.json"))
        self.assertEqual(code, 1)
        self.assertTrue(out.endswith("files: 1, loans: 8, pass: 1, fail: 7, errors: 1" + NL))
        for lid in ("f-spread", "f-negam", "f-io", "f-balloon", "f-graduated", "f-single", "f-term"):
            self.assertEqual(verdict(out, lid), "general-qm=fail")
        self.assertEqual(len(rows(out, "max-rate-5yr", "error", "f-arm")), 1)

    def test_json_output_has_summary_and_findings(self) -> None:
        code, out, _ = run(sample("fail.json"), "--json")
        doc = json.loads(out)
        self.assertEqual(code, 1)
        self.assertEqual(doc["summary"], "files: 1, loans: 8, pass: 1, fail: 7, errors: 1")
        self.assertEqual(set(doc["findings"][0]), {"file", "id", "check", "severity", "message"})

    def test_invalid_inputs_exit_two(self) -> None:
        missing = loan()
        del missing["apor"]
        negative = loan(loan_amount="-1.00")
        bad: List[Tuple[Union[Doc, str], str]] = [
            ("{not json", "invalid JSON"), (missing, "loan L1 is missing apor"), (loan(threshold_year=2027), "threshold_year must be a whole number from 2022 to 2026"),
            (negative, "loan_amount must be a non-negative string"), (loan(apr="abc"), "apr must be a non-negative string"),
            (loan(rate=arm(first=1)), "first_change_payment must be a whole number from 2 to 1200"),
            (loan(rate=arm(top="4.000")), "lifetime_max is below initial_rate"), (loan(term_end="2026-04-01"), "term_end must be after first_full_period_start"),
            (loan(term_end="2056-13-01"), "term_end is not a valid date"), (loan(lien="third"), "lien must be one of first, subordinate"),
            (loan(rate={"type": "step", "steps": [{"from_payment": 2, "rate": "6.000"}]}), "steps must start at payment 1"),
        ]
        for source, text in bad:
            code, out, err = run(source)
            self.assertEqual((code, out), (2, ""), text)
            self.assertIn(text, err)

    def test_float_nan_nesting_and_duplicate_ids_exit_two(self) -> None:
        self.assertIn("fraction or exponent", run('{"loans": [{"apr": 7.5}]}')[2])
        self.assertIn("invalid JSON constant", run('{"loans": [NaN]}')[2])
        self.assertIn("invalid JSON", run("[" * 5000)[2])
        code, out, err = run({"loans": [loan("A"), loan("A")]})
        self.assertEqual((code, out), (2, ""))
        self.assertIn("loan ids must be unique", err)

    def test_empty_bad_utf8_and_oversized_files_exit_two(self) -> None:
        self.assertIn("the file is empty", run("   ")[2])
        self.assertIn("not valid UTF-8", run(bytes([255, 254, 0]))[2])
        self.assertIn("over 200000 bytes", run(b" " * 200001)[2])

    def test_usage_errors_exit_two(self) -> None:
        for argv in ([], ["--json"], ["--nope", "x.json"], ["--json", "--json", "x.json"]):
            out, err = io.StringIO(), io.StringIO()
            self.assertEqual(main(argv, out, err, lambda path: b""), 2)
            self.assertEqual((out.getvalue(), err.getvalue()), ("", "error: expected [--json] FILE..." + NL))

    def test_two_files_report_in_order(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        data = {"a.json": json.dumps({"loans": [loan("A")]}).encode(), "b.json": json.dumps({"loans": [loan("B", apr="8.500")]}).encode()}
        code = main(["a.json", "b.json"], out, err, lambda path: data[path])
        lines = out.getvalue().split(NL)
        self.assertEqual(code, 1)
        self.assertTrue(lines[0].startswith("a.json:A tier"))
        self.assertTrue(lines[-2].startswith("files: 2, loans: 2, pass: 1, fail: 1"))
        self.assertTrue(any(line.startswith("b.json:B spread fail") for line in lines))



if __name__ == "__main__":
    unittest.main()
