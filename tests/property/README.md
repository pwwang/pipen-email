# Property tests — pipen-email

Purpose: encode general contract properties of the `pipen_email` plugin
(recipient flattening/order, idempotent and override-preserving config
defaults, email header/prefix/timeout construction, no-recipient no-op,
job-hook accumulation and per-process reset, pipeline body formatting).

The input `fixes.json` lists zero historical fix commits, so these tests are
supplementary and are not mapped to any fix commit. They are offline and
deterministic (SMTP is mocked; no sleeps, no network, no temp files).

Run from the worktree root:

    /home/pwwang/github/pipen-email/.venv/bin/python -m pytest tests/property -p no:cacheprovider -o addopts="" -q

Hypothesis settings: `max_examples=50`, `deadline=None`, `database=None` on
every `@given` test. Finite input classes are expressed with strategies /
`sampled_from` rather than parametrization.
