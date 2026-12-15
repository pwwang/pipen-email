# Fix-to-property-test mapping — pipen-email

- **Repo:** pipen-email
- **Branch:** property-tests
- **Base:** origin/master (`d929368636d24369b32bd2d30191ae00a75747c4`)
- **Run command:** `/home/pwwang/github/pipen-email/.venv/bin/python -m pytest tests/property -p no:cacheprovider -o addopts="" -q`
- **Test count:** 0 mapped property tests (`mapping.json` has an empty `tests` list); the supplementary unmapped suite contains 6 property tests.

## Per-test sections

None. `/home/pwwang/github/.opt-run/property/pipen-email/fixes.json` has
`"fix_commits": []`, so no test has a `primary_fix` or `pre_fix_commit` and
no pre-fix verification is claimed.

## Per-commit table

`fixes.json` lists zero commits; there are no rows.

| sha | date | module | subject | test / reason |
|-----|------|--------|---------|---------------|

## Unmapped supplementary suite

These tests exercise general current-code invariants and are intentionally
not tied to a fix commit because the input contains none:

- `tests/property/test_plugin_invariants.py::test_get_recipients_flattens_in_order_without_mutating_config`
- `tests/property/test_plugin_invariants.py::test_on_init_is_idempotent_and_preserves_overrides`
- `tests/property/test_plugin_invariants.py::test_send_email_headers_prefix_and_timeout`
- `tests/property/test_plugin_invariants.py::test_send_email_without_recipients_never_opens_smtp`
- `tests/property/test_plugin_invariants.py::test_job_hooks_accumulate_order_and_proc_done_clears`
- `tests/property/test_plugin_invariants.py::test_pipeline_body_reports_names_in_order`

## Pre-fix verification (parent run)

Each test's `pre_fix_commit` was checked out in a temporary git worktree, `tests/property/` was copied there, and the test was run with the repository venv (`PYTHONPATH=<worktree>`). "failed" = an assertion failed on pre-fix code; "errored" = collection/import error because a symbol or API used by the test did not exist yet at the pre-fix commit. Raw results: `tests/property/verification.json`.

| test nodeid | pre-fix commit | result at pre-fix | observed |
|---|---|---|---|

Summary: 0 mapped tests; .
