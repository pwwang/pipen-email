"""General contract-property tests for the pipen-email plugin.

These tests cover invariants that hold across broad input spaces.  The
repository's ``fixes.json`` lists zero historical fix commits, so this suite
is supplementary and intentionally unmapped from any fix commit.
"""
from __future__ import annotations

import asyncio
import copy
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from hypothesis import given, settings, strategies as st

from pipen_email import PipenEmailPlugin

# Address-like tokens: non-empty, safe header characters, unicode and dashes ok.
_ADDR_CHARS = st.one_of(
    st.characters(whitelist_categories=("L", "N")),
    st.sampled_from("-_.+"),
)
_ADDR = st.text(alphabet=_ADDR_CHARS, min_size=1, max_size=16).filter(
    lambda s: s.strip() == s
)
# Safe single-line text for headers (unicode, dashes, internal spaces).
_SAFE_TEXT_CHARS = st.one_of(
    st.characters(whitelist_categories=("L", "N")),
    st.sampled_from("-_. /"),
)
_SAFE_TEXT = st.text(alphabet=_SAFE_TEXT_CHARS, min_size=1, max_size=32).filter(
    lambda s: s.strip() == s
)

_DEFAULTS = {
    "email_host": None,
    "email_port": 25,
    "email_use_tls": False,
    "email_use_ssl": False,
    "email_username": None,
    "email_password": None,
    "email_timeout": 30,
    "email_from": "pipen@localhost",
    "email_to": None,
    "email_cc": None,
    "email_bcc": None,
    "email_subject_prefix": "[pipen]",
    "email_on_start": True,
    "email_on_complete": True,
    "email_on_proc_start": True,
    "email_on_proc_done": True,
    "email_on_proc_shutdown": True,
    "email_on_job": False,
    "email_batch_interval": 60,
    "email_loglevel": "info",
}


def _list_or_str_value():
    list_val = st.lists(_ADDR, max_size=4)
    tuple_val = st.lists(_ADDR, max_size=4).map(tuple)
    str_val = st.tuples(
        st.text(alphabet=" \t", max_size=2),
        st.lists(_ADDR, max_size=4),
        st.text(alphabet=" \t", max_size=2),
    ).map(
        lambda t: "" if not t[1] else t[0] + " ,  ".join(t[1]) + t[2]
    )
    return st.one_of(st.none(), st.just(""), list_val, tuple_val, str_val)


def _expected_recipients(opts: dict) -> list[str]:
    out: list[str] = []
    for key in ("email_to", "email_cc", "email_bcc"):
        val = opts.get(key)
        if not val:
            continue
        if isinstance(val, str):
            out.extend(addr.strip() for addr in val.split(","))
        elif isinstance(val, (list, tuple)):
            out.extend(val)
    return out


def _make_pipeline(opts: dict | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        name="TestPipeline",
        workdir="/tmp/pipeline",
        outdir="/tmp/pipeline/out",
        procs=[],
        config=SimpleNamespace(plugin_opts={} if opts is None else opts),
    )


@given(
    to=_list_or_str_value(),
    cc=_list_or_str_value(),
    bcc=_list_or_str_value(),
)
@settings(max_examples=50, deadline=None, database=None)
def test_get_recipients_flattens_in_order_without_mutating_config(to, cc, bcc):
    plugin = PipenEmailPlugin()
    opts = {"email_to": to, "email_cc": cc, "email_bcc": bcc}
    before = copy.deepcopy(opts)

    first = plugin._get_recipients(opts)
    removed = plugin._get_recipients({})
    second = plugin._get_recipients(opts)

    assert first == _expected_recipients(opts)
    assert second == first
    assert removed == []
    assert opts == before


@given(
    overrides=st.dictionaries(
        keys=st.one_of(
            st.sampled_from(sorted(_DEFAULTS)),
            st.text(alphabet=_ADDR_CHARS, min_size=1, max_size=10),
        ),
        values=st.one_of(
            st.none(),
            st.booleans(),
            st.integers(),
            st.text(alphabet=_ADDR_CHARS, max_size=10),
            st.lists(st.integers(), max_size=3),
            st.dictionaries(
                st.text(alphabet=_ADDR_CHARS, min_size=1, max_size=5),
                st.integers(),
                max_size=3,
            ),
        ),
        max_size=10,
    )
)
@settings(max_examples=50, deadline=None, database=None)
def test_on_init_is_idempotent_and_preserves_overrides(overrides):
    plugin = PipenEmailPlugin()
    opts = dict(overrides)
    snapshot = copy.deepcopy(opts)
    pipeline = _make_pipeline(opts)

    asyncio.run(plugin.on_init(pipeline))
    after_first = copy.deepcopy(opts)
    asyncio.run(plugin.on_init(pipeline))

    assert opts == after_first
    for key, value in snapshot.items():
        assert key in opts
        assert opts[key] == value
    for key, value in _DEFAULTS.items():
        expected = snapshot[key] if key in snapshot else value
        assert key in opts
        assert opts[key] == expected


@given(
    prefix=_SAFE_TEXT,
    subject=_SAFE_TEXT,
    body=st.text(alphabet=_SAFE_TEXT_CHARS, max_size=120),
    recipients=st.lists(_ADDR, min_size=1, max_size=5),
    timeout=st.integers(min_value=1, max_value=120),
)
@settings(max_examples=50, deadline=None, database=None)
def test_send_email_headers_prefix_and_timeout(
    prefix, subject, body, recipients, timeout
):
    plugin = PipenEmailPlugin()
    opts = {
        "email_host": "smtp.invalid",
        "email_port": 2525,
        "email_from": "sender@example.com",
        "email_to": " , ".join(recipients),
        "email_subject_prefix": prefix,
        "email_timeout": timeout,
    }
    with patch("pipen_email.smtplib.SMTP") as mock_smtp_cls:
        smtp = MagicMock()
        mock_smtp_cls.return_value.__enter__.return_value = smtp

        result = plugin._send_email(subject, body, opts)

        assert result is True
        mock_smtp_cls.assert_called_once_with("smtp.invalid", 2525, timeout=timeout)
        smtp.send_message.assert_called_once()
        msg = smtp.send_message.call_args[0][0]
        assert msg["Subject"] == f"{prefix} {subject}"
        assert msg["From"] == "sender@example.com"
        assert msg["To"] == ", ".join(recipients)


@given(
    host=st.one_of(st.none(), st.just("smtp.invalid")),
    sender=st.one_of(st.none(), st.just("sender@example.com")),
    to=st.one_of(st.none(), st.just(""), st.just([]), st.just(())),
    cc=st.one_of(st.none(), st.just(""), st.just([]), st.just(())),
    bcc=st.one_of(st.none(), st.just(""), st.just([]), st.just(())),
)
@settings(max_examples=50, deadline=None, database=None)
def test_send_email_without_recipients_never_opens_smtp(host, sender, to, cc, bcc):
    plugin = PipenEmailPlugin()
    opts = {
        "email_host": host,
        "email_from": sender,
        "email_to": to,
        "email_cc": cc,
        "email_bcc": bcc,
    }
    with patch("pipen_email.smtplib.SMTP") as mock_smtp_cls, patch(
        "pipen_email.smtplib.SMTP_SSL"
    ) as mock_ssl_cls:
        assert plugin._send_email("s", "b", opts) is False
        mock_smtp_cls.assert_not_called()
        mock_ssl_cls.assert_not_called()


_HOOK_STATUS = [
    ("on_job_init", "INIT"),
    ("on_job_queued", "QUEUED"),
    ("on_job_submitted", "SUBMITTED"),
    ("on_job_started", "RUNNING"),
    ("on_job_succeeded", "SUCCEEDED"),
    ("on_job_failed", "FAILED"),
    ("on_job_killed", "KILLED"),
    ("on_job_cached", "CACHED"),
]


@given(
    events=st.lists(
        st.tuples(
            st.sampled_from([name for name, _ in _HOOK_STATUS]),
            st.integers(min_value=0, max_value=99),
        ),
        max_size=12,
    )
)
@settings(max_examples=50, deadline=None, database=None)
def test_job_hooks_accumulate_order_and_proc_done_clears(events):
    plugin = PipenEmailPlugin()
    opts = {
        "email_host": "smtp.invalid",
        "email_on_job": True,
        "email_on_proc_done": True,
        "email_batch_interval": 10**9,
    }
    pipeline = _make_pipeline(opts)
    proc = SimpleNamespace(
        name="TestProc",
        size=1,
        workdir="/tmp/proc",
        log=MagicMock(),
        pipeline=pipeline,
        jobs=[],
    )
    job = SimpleNamespace(index=0, proc=proc)
    expected = {status: [] for _, status in _HOOK_STATUS}

    with patch.object(plugin, "_send_email") as mock_send:
        for hook_name, index in events:
            job.index = index
            status = dict(_HOOK_STATUS)[hook_name]
            expected[status].append(index)
            asyncio.run(getattr(plugin, hook_name)(job))

        assert plugin._job_statuses == expected
        mock_send.assert_not_called()

        asyncio.run(plugin.on_proc_done(proc, True))
        assert all(bucket == [] for bucket in plugin._job_statuses.values())
        mock_send.assert_called_once()


@given(proc_names=st.lists(_ADDR, max_size=5), status=_SAFE_TEXT)
@settings(max_examples=50, deadline=None, database=None)
def test_pipeline_body_reports_names_in_order(proc_names, status):
    plugin = PipenEmailPlugin()
    procs = [SimpleNamespace(name=name) for name in proc_names]
    pipeline = _make_pipeline()
    pipeline.procs = procs

    body = plugin._pipeline_body(pipeline, status)

    assert body.endswith("\n")
    assert f"Pipeline: {pipeline.name}\n" in body
    assert f"Status: {status}\n" in body
    if proc_names:
        assert f"Processes: {len(proc_names)}\n" in body
        assert f"Process names: {', '.join(proc_names)}\n" in body
    else:
        assert "Processes:" not in body
        assert "Process names:" not in body
