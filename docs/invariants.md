# Implicit invariants — `pipen-email`

Scope: `pipen-email` notification plugin.

Status legend: **proven** = step-by-step argument from cited lines (plus tests where noted); **argued-only** = argued from cited lines and/or a bounded hypothesis search, not a proof; **counterexample found** = minimized failing case saved as an `xfail` test in `tests/test_invariants.py`; **unverified** = not established.

| ID | Invariant | Location | Status | Opt-relevant | Evidence |
|----|-----------|----------|--------|--------------|----------|
| INV-1 | `_get_recipients` flattens TO/CC/BCC in that order: comma-separated strings are split and stripped, lists/tuples extended as-is, empty/None skipped | `pipen_email.py:99-111` | proven | No | Argument: loops `('email_to','email_cc','email_bcc')` (103), skips falsy (105-106), splits str on ',' with strip (107-108), extends list/tuple (109-110). Passing test `test_get_recipients`. |
| INV-2 | When no recipients are configured, no email is sent and `_send_email` returns False | `pipen_email.py:139-150` | proven | No | Argument: `_send_email` computes recipients (139-145), and at 147-150 debug-logs and returns False when empty before constructing `EmailMessage`. Passing test `test_send_email_no_recipients_returns_false`. |
| INV-3 | Per-process job status tracking is reset before the next process | `pipen_email.py:48-52, 309-323` | argued-only | No | Argument: `_clear_for_next_process` clears every bucket and resets `tick` (48-52) and is called from `on_proc_shutdown` (309-323). If a process has no shutdown hook (abnormal exits), stale statuses could carry; argued-only. |
| INV-4 | Plugin priority 0 places email after core (-1000) and before most other plugins | `pipen_email.py:33` | argued-only | No | Argument: `priority = 0` (33); simplug sorts ascending by priority (simplug/__init__.py:948-956). Depends on other plugins' priorities (argued-only cross-repo). |

## Details
### INV-1
- Invariant: `_get_recipients` flattens TO/CC/BCC in that order: comma-separated strings are split and stripped, lists/tuples extended as-is, empty/None skipped
- Location: `pipen_email.py:99-111`
- Status: **proven**
- Optimization relevance: No
- Evidence: Argument: loops `('email_to','email_cc','email_bcc')` (103), skips falsy (105-106), splits str on ',' with strip (107-108), extends list/tuple (109-110). Passing test `test_get_recipients`.

### INV-2
- Invariant: When no recipients are configured, no email is sent and `_send_email` returns False
- Location: `pipen_email.py:139-150`
- Status: **proven**
- Optimization relevance: No
- Evidence: Argument: `_send_email` computes recipients (139-145), and at 147-150 debug-logs and returns False when empty before constructing `EmailMessage`. Passing test `test_send_email_no_recipients_returns_false`.

### INV-3
- Invariant: Per-process job status tracking is reset before the next process
- Location: `pipen_email.py:48-52, 309-323`
- Status: **argued-only**
- Optimization relevance: No
- Evidence: Argument: `_clear_for_next_process` clears every bucket and resets `tick` (48-52) and is called from `on_proc_shutdown` (309-323). If a process has no shutdown hook (abnormal exits), stale statuses could carry; argued-only.

### INV-4
- Invariant: Plugin priority 0 places email after core (-1000) and before most other plugins
- Location: `pipen_email.py:33`
- Status: **argued-only**
- Optimization relevance: No
- Evidence: Argument: `priority = 0` (33); simplug sorts ascending by priority (simplug/__init__.py:948-956). Depends on other plugins' priorities (argued-only cross-repo).
