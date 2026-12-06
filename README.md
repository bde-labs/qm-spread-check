# qm-spread-check

Test whether a mortgage passes the General QM price test (APR minus APOR) and which protection level it gets.

[![Checks](https://github.com/bde-labs/qm-spread-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/qm-spread-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/qm-spread-check qm-spread-check loans.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/qm-spread-check
qm-spread-check loans.json

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/qm-spread-check.git && cd qm-spread-check
python3 -B -m qm_spread_check samples/valid.json
python3 -B -m qm_spread_check samples/fail.json
bash check
```

Output of `python3 -B -m qm_spread_check samples/valid.json | tail -5` (exit code 0):

```text
samples/valid.json:v-second tier info: category E, limit 3.5 (2026 tiers: upper 137958.00, lower 82775.00; subordinate lien)
samples/valid.json:v-second spread info: safe-harbor: APR 8.000 minus APOR 6.000 is 2.000 points (limit 3.5, fails at or above)
samples/valid.json:v-second max-rate-5yr info: highest rate over payments 1-60 is 8.000
samples/valid.json:v-second verdict info: general-qm=pass status=safe-harbor
files: 1, loans: 5, pass: 5, fail: 0, errors: 0
```

An offline tester that says whether a made-up mortgage passes the General QM price test of 12 CFR 1026.43(e)(2)(vi), and with which protection level. Engineering demo on made-up data: not legal advice and not a compliance review. It only reads files.

```
python3 -B -m qm_spread_check [--json] FILE...
bash check
```

Each file is JSON `{"loans": [...]}`. Rates and amounts are decimal strings. The APR and the APOR are **inputs**: the tool does not compute an APR or download rate tables. `threshold_year` is an input too, because which transaction date selects the year is not decided here.

## What it checks

1. **tier**: the category A to F from the loan amount, the lien, the manufactured-home flag and the year (2022 to 2026 table), with its limit: 2.25, 3.5 or 6.5 points.
2. **spread**: APR minus APOR to 3 places. The loan fails at or above the limit ("or more", so equal fails). A pass is `safe-harbor` below 1.5 points (first lien) or 3.5 (subordinate), else `rebuttable-presumption`.
3. **max-rate-5yr**: the highest rate over payments 1 to 60 from the fixed, arm or step terms. A declared figure that differs is an `error`; an APR below that rate is a `warning`. A change on payment 61 is treated as outside the window and gets an `info` line.
4. **features**: negative amortization, interest-only, balloon, graduated payment and single payment each fail with a named reason. A term ending more than 30 years after the first full period fails (a 29 February start counts to 1 March).

Output is one line per finding, `<file>:<id> <check> <severity>: <message>`, a `verdict` line per loan (`general-qm=pass status=...` or `general-qm=fail`) and a summary. Exit 1 if any `error` or any `fail`, 0 otherwise, 2 for unreadable or invalid input.

## Limits

A pass does not mean a loan is a Qualified Mortgage: points and fees, ability-to-repay underwriting and verification under 1026.43(e)(2)(iii) to (v) are not tested, and the APR is the caller's figure. The tier table is data, not derived from the index rule. Not covered: small-creditor, balloon, seasoned and agency QMs, and HOEPA.

## Contributing

Bug reports and new synthetic loans (tier boundaries, ARM rate paths, product features) are welcome. Open an issue at https://github.com/bde-labs/qm-spread-check/issues or start a conversation at https://github.com/bde-labs/qm-spread-check/discussions. Run `bash check` before you send a pull request.
