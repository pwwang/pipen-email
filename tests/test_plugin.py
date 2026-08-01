"""Unit tests for pipen-email plugin"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from pipen_email import __version__

# ================================================================
# Task 3: on_init defaults
# ================================================================

class TestOnInitDefaults:
    """Verify all plugin_opts defaults are set by on_init"""

    def test_defaults_set(self, plugin, mock_pipen):
        """All config keys should have defaults after on_init"""
        asyncio.run(plugin.on_init(mock_pipen))
        opts = mock_pipen.config.plugin_opts

        assert opts["email_host"] is None
        assert opts["email_port"] == 25
        assert opts["email_use_tls"] is False
        assert opts["email_use_ssl"] is False
        assert opts["email_username"] is None
        assert opts["email_password"] is None
        assert opts["email_timeout"] == 30

        assert opts["email_from"] == "pipen@localhost"
        assert opts["email_to"] is None
        assert opts["email_cc"] is None
        assert opts["email_bcc"] is None
        assert opts["email_subject_prefix"] == "[pipen]"

        assert opts["email_on_start"] is True
        assert opts["email_on_complete"] is True

        assert opts["email_on_proc_start"] is True
        assert opts["email_on_proc_done"] is True
        assert opts["email_on_proc_shutdown"] is True

        assert opts["email_on_job"] is False
        assert opts["email_batch_interval"] == 60

    def test_preserves_existing_values(self, plugin, mock_pipen):
        """Should not overwrite user-set values"""
        mock_pipen.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_pipen.config.plugin_opts["email_port"] = 587

        asyncio.run(plugin.on_init(mock_pipen))
        opts = mock_pipen.config.plugin_opts

        assert opts["email_host"] == "smtp.example.com"
        assert opts["email_port"] == 587


# ================================================================
# Task 4: Email sending core
# ================================================================

class TestGetRecipients:
    """_get_recipients resolves TO/CC/BCC into a flat list"""

    def test_single_to(self, plugin):
        result = plugin._get_recipients({"email_to": "a@b.com"})
        assert result == ["a@b.com"]

    def test_comma_separated(self, plugin):
        result = plugin._get_recipients(
            {"email_to": "a@b.com, c@d.com  , e@f.com"}
        )
        assert result == ["a@b.com", "c@d.com", "e@f.com"]

    def test_cc_and_bcc(self, plugin):
        result = plugin._get_recipients(
            {"email_to": "a@b.com", "email_cc": "cc@b.com", "email_bcc": "bcc@b.com"}
        )
        assert result == ["a@b.com", "cc@b.com", "bcc@b.com"]

    def test_list_values(self, plugin):
        result = plugin._get_recipients(
            {"email_to": ["a@b.com", "b@c.com"]}
        )
        assert result == ["a@b.com", "b@c.com"]

    def test_empty_to_returns_empty(self, plugin):
        result = plugin._get_recipients({})
        assert result == []

    def test_none_to_returns_empty(self, plugin):
        result = plugin._get_recipients({"email_to": None})
        assert result == []


class TestSendEmail:
    """_send_email constructs and sends via smtplib"""

    @pytest.fixture
    def opts(self):
        return {
            "email_host": "localhost",
            "email_port": 25,
            "email_from": "from@test.com",
            "email_to": "to@test.com",
            "email_subject_prefix": "[test]",
        }

    def test_no_recipients_skips(self, plugin):
        result = plugin._send_email("test", "body", {})
        assert result is False

    def test_sends_plain_smtp(self, plugin, opts):
        with patch("pipen_email.smtplib.SMTP") as mock_smtp_class:
            mock_smtp = MagicMock()
            mock_smtp_class.return_value.__enter__.return_value = mock_smtp

            result = plugin._send_email("hello", "world", opts)

            assert result is True
            mock_smtp_class.assert_called_once_with("localhost", 25, timeout=30)
            mock_smtp.send_message.assert_called_once()

            msg = mock_smtp.send_message.call_args[0][0]
            assert msg["Subject"] == "[test] hello"
            assert msg["From"] == "from@test.com"
            assert msg["To"] == "to@test.com"

    def test_sends_starttls(self, plugin, opts):
        opts["email_use_tls"] = True
        with patch("pipen_email.smtplib.SMTP") as mock_smtp_class:
            mock_smtp = MagicMock()
            mock_smtp_class.return_value.__enter__.return_value = mock_smtp

            plugin._send_email("test", "body", opts)
            mock_smtp.starttls.assert_called_once()

    def test_sends_ssl(self, plugin, opts):
        opts["email_use_ssl"] = True
        with patch("pipen_email.smtplib.SMTP_SSL") as mock_smtp_class:
            mock_smtp = MagicMock()
            mock_smtp_class.return_value.__enter__.return_value = mock_smtp

            plugin._send_email("test", "body", opts)
            mock_smtp_class.assert_called_once_with("localhost", 25, timeout=30)

    def test_auth(self, plugin, opts):
        opts["email_username"] = "user"
        opts["email_password"] = "pass"
        with patch("pipen_email.smtplib.SMTP") as mock_smtp_class:
            mock_smtp = MagicMock()
            mock_smtp_class.return_value.__enter__.return_value = mock_smtp

            plugin._send_email("test", "body", opts)
            mock_smtp.login.assert_called_once_with("user", "pass")

    def test_auth_ssl(self, plugin, opts):
        """Auth also works over SMTP_SSL"""
        opts["email_username"] = "user"
        opts["email_password"] = "pass"
        opts["email_use_ssl"] = True
        with patch("pipen_email.smtplib.SMTP_SSL") as mock_smtp_class:
            mock_smtp = MagicMock()
            mock_smtp_class.return_value.__enter__.return_value = mock_smtp

            plugin._send_email("test", "body", opts)
            mock_smtp.login.assert_called_once_with("user", "pass")

    def test_smtp_error_is_caught(self, plugin, opts):
        with patch("pipen_email.smtplib.SMTP") as mock_smtp_class:
            mock_smtp_class.side_effect = ConnectionRefusedError("no")

            result = plugin._send_email("test", "body", opts)
            assert result is False

    def test_to_override(self, plugin, opts):
        with patch("pipen_email.smtplib.SMTP") as mock_smtp_class:
            mock_smtp = MagicMock()
            mock_smtp_class.return_value.__enter__.return_value = mock_smtp

            plugin._send_email("test", "body", opts, to_override="o@x.com")
            msg = mock_smtp.send_message.call_args[0][0]
            assert msg["To"] == "o@x.com"

    def test_to_override_list(self, plugin, opts):
        """to_override accepts a list of addresses"""
        with patch("pipen_email.smtplib.SMTP") as mock_smtp_class:
            mock_smtp = MagicMock()
            mock_smtp_class.return_value.__enter__.return_value = mock_smtp

            plugin._send_email("test", "body", opts, to_override=["a@x.com", "b@x.com"])
            msg = mock_smtp.send_message.call_args[0][0]
            assert msg["To"] == "a@x.com, b@x.com"

    def test_cc_header(self, plugin, opts):
        opts["email_cc"] = "cc@test.com"
        with patch("pipen_email.smtplib.SMTP") as mock_smtp_class:
            mock_smtp = MagicMock()
            mock_smtp_class.return_value.__enter__.return_value = mock_smtp

            plugin._send_email("test", "body", opts)
            msg = mock_smtp.send_message.call_args[0][0]
            assert msg["Cc"] == "cc@test.com"


# ================================================================
# Task 5: Pipeline hooks
# ================================================================

class TestPipelineBody:
    """_pipeline_body builds pipeline status email body"""

    def test_body_format(self, plugin, mock_pipen):
        body = plugin._pipeline_body(mock_pipen, "STARTED")
        assert "Pipeline: TestPipeline" in body
        assert "Status: STARTED" in body
        assert "Workdir: /tmp/test-pipeline" in body

    def test_body_with_procs(self, plugin, mock_pipen):
        p1 = MagicMock(name="ProcA")
        p1.name = "ProcA"
        p2 = MagicMock(name="ProcB")
        p2.name = "ProcB"
        mock_pipen.procs = [p1, p2]

        body = plugin._pipeline_body(mock_pipen, "COMPLETED")
        assert "Processes: 2" in body
        assert "Process names: ProcA, ProcB" in body


class TestOnStart:
    def test_sends_email_when_enabled(self, plugin, mock_pipen):
        asyncio.run(plugin.on_init(mock_pipen))
        mock_pipen.config.plugin_opts["email_host"] = "smtp.example.com"
        with patch.object(plugin, "_send_email") as mock_send:
            asyncio.run(plugin.on_start(mock_pipen))
            mock_send.assert_called_once()
            assert "STARTED" in mock_send.call_args[1]["subject"]

    def test_skips_when_disabled(self, plugin, mock_pipen):
        asyncio.run(plugin.on_init(mock_pipen))
        mock_pipen.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_pipen.config.plugin_opts["email_on_start"] = False
        with patch.object(plugin, "_send_email") as mock_send:
            asyncio.run(plugin.on_start(mock_pipen))
            mock_send.assert_not_called()

    def test_skips_when_no_host(self, plugin, mock_pipen):
        """When email_host is not set, skip sending even if key is True"""
        asyncio.run(plugin.on_init(mock_pipen))
        with patch.object(plugin, "_send_email") as mock_send:
            asyncio.run(plugin.on_start(mock_pipen))
            mock_send.assert_not_called()


class TestOnComplete:
    def test_sends_completed(self, plugin, mock_pipen):
        asyncio.run(plugin.on_init(mock_pipen))
        mock_pipen.config.plugin_opts["email_host"] = "smtp.example.com"
        with patch.object(plugin, "_send_email") as mock_send:
            asyncio.run(plugin.on_complete(mock_pipen, True))
            mock_send.assert_called_once()
            assert "COMPLETED" in mock_send.call_args[1]["subject"]

    def test_sends_failed(self, plugin, mock_pipen):
        asyncio.run(plugin.on_init(mock_pipen))
        mock_pipen.config.plugin_opts["email_host"] = "smtp.example.com"
        with patch.object(plugin, "_send_email") as mock_send:
            asyncio.run(plugin.on_complete(mock_pipen, False))
            mock_send.assert_called_once()
            assert "FAILED" in mock_send.call_args[1]["subject"]

    def test_skips_when_disabled(self, plugin, mock_pipen):
        asyncio.run(plugin.on_init(mock_pipen))
        mock_pipen.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_pipen.config.plugin_opts["email_on_complete"] = False
        with patch.object(plugin, "_send_email") as mock_send:
            asyncio.run(plugin.on_complete(mock_pipen, True))
            mock_send.assert_not_called()


# ================================================================
# Task 6: Process hooks
# ================================================================

class TestProcBody:
    """_proc_body builds process status email body"""

    def test_body_format(self, plugin, mock_proc):
        body = plugin._proc_body(mock_proc, "STARTED")
        assert "Pipeline: TestPipeline" in body
        assert "Process: TestProc" in body
        assert "Status: STARTED" in body
        assert "Jobs: 4" in body
        assert "Workdir: /tmp/test-proc" in body

    def test_body_with_post_lines(self, plugin, mock_proc):
        body = plugin._proc_body(mock_proc, "FAILED", post_lines=["", "Extra info"])
        assert "Extra info" in body


class TestOnProcStart:
    def test_sends_when_enabled(self, plugin, mock_proc):
        mock_proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_proc.pipeline.config.plugin_opts["email_on_proc_start"] = True
        with patch.object(plugin, "_send_email") as mock_send:
            asyncio.run(plugin.on_proc_start(mock_proc))
            mock_send.assert_called_once()

    def test_skips_when_disabled(self, plugin, mock_proc):
        mock_proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_proc.pipeline.config.plugin_opts["email_on_proc_start"] = False
        with patch.object(plugin, "_send_email") as mock_send:
            asyncio.run(plugin.on_proc_start(mock_proc))
            mock_send.assert_not_called()


class TestOnProcDone:
    def test_sends_completed(self, plugin, mock_proc):
        mock_proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_proc.pipeline.config.plugin_opts["email_on_proc_done"] = True
        mock_proc.jobs = []
        with patch.object(plugin, "_send_email") as mock_send:
            asyncio.run(plugin.on_proc_done(mock_proc, True))
            assert "COMPLETED" in mock_send.call_args[1]["subject"]

    def test_sends_failed(self, plugin, mock_proc):
        mock_proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_proc.pipeline.config.plugin_opts["email_on_proc_done"] = True
        mock_proc.jobs = []
        with patch.object(plugin, "_send_email") as mock_send:
            asyncio.run(plugin.on_proc_done(mock_proc, False))
            assert "FAILED" in mock_send.call_args[1]["subject"]

    def test_sends_cached(self, plugin, mock_proc):
        mock_proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_proc.pipeline.config.plugin_opts["email_on_proc_done"] = True
        mock_proc.jobs = []
        with patch.object(plugin, "_send_email") as mock_send:
            asyncio.run(plugin.on_proc_done(mock_proc, "cached"))
            assert "CACHED" in mock_send.call_args[1]["subject"]

    def test_skips_when_disabled(self, plugin, mock_proc):
        mock_proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_proc.pipeline.config.plugin_opts["email_on_proc_done"] = False
        with patch.object(plugin, "_send_email") as mock_send:
            asyncio.run(plugin.on_proc_done(mock_proc, True))
            mock_send.assert_not_called()

    def test_clears_job_statuses_after_send(self, plugin, mock_proc):
        """on_proc_done should clear job statuses after sending"""
        mock_proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_proc.pipeline.config.plugin_opts["email_on_proc_done"] = True
        mock_proc.jobs = []
        plugin._job_statuses["SUCCEEDED"] = [0, 1]
        plugin._job_statuses["FAILED"] = [2]

        with patch.object(plugin, "_send_email"):
            asyncio.run(plugin.on_proc_done(mock_proc, True))

        assert plugin._job_statuses["SUCCEEDED"] == []
        assert plugin._job_statuses["FAILED"] == []

    def test_failed_job_includes_stderr(self, plugin, mock_proc):
        """When a job has failed, include its stderr in the email body"""
        from xqute.defaults import JobStatus

        mock_proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_proc.pipeline.config.plugin_opts["email_on_proc_done"] = True

        # Build a mock failed job
        failed_job = MagicMock()
        failed_job._status = JobStatus.FAILED
        failed_job.index = 3
        failed_job.script_file = "/path/to/script"
        failed_job.stdout_file = "/path/to/stdout"
        failed_job.stderr_file = MagicMock()
        failed_job.stderr_file.a_is_file = AsyncMock(return_value=True)
        failed_job.stderr_file.a_read_text = AsyncMock(return_value="Traceback: error on line 42")
        mock_proc.jobs = [failed_job]

        with patch.object(plugin, "_send_email") as mock_send:
            asyncio.run(plugin.on_proc_done(mock_proc, False))

            body = mock_send.call_args[1]["body"]
            assert "FAILED" in mock_send.call_args[1]["subject"]
            assert "Information for job #3" in body
            assert "- script: /path/to/script" in body
            assert "- stdout: /path/to/stdout" in body
            assert "- stderr:" in body
            assert "Full STDERR" in body
            assert "Traceback: error on line 42" in body


class TestOnProcShutdown:
    def test_sends_when_enabled(self, plugin, mock_proc):
        mock_proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_proc.pipeline.config.plugin_opts["email_on_proc_shutdown"] = True
        with patch.object(plugin, "_send_email") as mock_send:
            plugin.on_proc_shutdown(mock_proc, 15)  # SIGTERM = 15
            mock_send.assert_called_once()
            assert "SHUTDOWN" in mock_send.call_args[1]["subject"]
            assert "15" in mock_send.call_args[1]["subject"]

    def test_skips_when_disabled(self, plugin, mock_proc):
        mock_proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_proc.pipeline.config.plugin_opts["email_on_proc_shutdown"] = False
        with patch.object(plugin, "_send_email") as mock_send:
            plugin.on_proc_shutdown(mock_proc, 9)  # SIGKILL = 9
            mock_send.assert_not_called()

    def test_skips_when_sig_is_falsy(self, plugin, mock_proc):
        """When sig is None/0 (process ended normally), skip shutdown email"""
        mock_proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_proc.pipeline.config.plugin_opts["email_on_proc_shutdown"] = True
        with patch.object(plugin, "_send_email") as mock_send:
            plugin.on_proc_shutdown(mock_proc, 0)
            mock_send.assert_not_called()


# ================================================================
# Task 7: Job hooks
# ================================================================

class TestJobHooks:
    """Job hooks accumulate job.index into _job_statuses (uppercase keys)"""

    def test_job_init(self, plugin, mock_job):
        mock_job.proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_job.proc.pipeline.config.plugin_opts["email_on_job"] = True
        asyncio.run(plugin.on_job_init(mock_job))
        assert plugin._job_statuses["INIT"] == [0]

    def test_job_queued(self, plugin, mock_job):
        mock_job.proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_job.proc.pipeline.config.plugin_opts["email_on_job"] = True
        asyncio.run(plugin.on_job_queued(mock_job))
        assert plugin._job_statuses["QUEUED"] == [0]

    def test_job_submitted(self, plugin, mock_job):
        mock_job.proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_job.proc.pipeline.config.plugin_opts["email_on_job"] = True
        asyncio.run(plugin.on_job_submitted(mock_job))
        assert plugin._job_statuses["SUBMITTED"] == [0]

    def test_job_started(self, plugin, mock_job):
        mock_job.proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_job.proc.pipeline.config.plugin_opts["email_on_job"] = True
        asyncio.run(plugin.on_job_started(mock_job))
        assert plugin._job_statuses["RUNNING"] == [0]

    def test_job_succeeded(self, plugin, mock_job):
        mock_job.proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_job.proc.pipeline.config.plugin_opts["email_on_job"] = True
        asyncio.run(plugin.on_job_succeeded(mock_job))
        assert plugin._job_statuses["SUCCEEDED"] == [0]

    def test_job_failed(self, plugin, mock_job):
        mock_job.proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_job.proc.pipeline.config.plugin_opts["email_on_job"] = True
        asyncio.run(plugin.on_job_failed(mock_job))
        assert plugin._job_statuses["FAILED"] == [0]

    def test_job_killed(self, plugin, mock_job):
        mock_job.proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_job.proc.pipeline.config.plugin_opts["email_on_job"] = True
        asyncio.run(plugin.on_job_killed(mock_job))
        assert plugin._job_statuses["KILLED"] == [0]

    def test_job_cached(self, plugin, mock_job):
        mock_job.proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_job.proc.pipeline.config.plugin_opts["email_on_job"] = True
        asyncio.run(plugin.on_job_cached(mock_job))
        assert plugin._job_statuses["CACHED"] == [0]

    def test_skips_when_disabled(self, plugin, mock_job):
        mock_job.proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_job.proc.pipeline.config.plugin_opts["email_on_job"] = False
        asyncio.run(plugin.on_job_init(mock_job))
        assert plugin._job_statuses["INIT"] == []

    def test_multiple_jobs_accumulate(self, plugin, mock_job):
        mock_job.proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_job.proc.pipeline.config.plugin_opts["email_on_job"] = True
        asyncio.run(plugin.on_job_init(mock_job))
        mock_job.index = 1
        asyncio.run(plugin.on_job_succeeded(mock_job))
        mock_job.index = 2
        asyncio.run(plugin.on_job_failed(mock_job))

        assert plugin._job_statuses["INIT"] == [0]
        assert plugin._job_statuses["SUCCEEDED"] == [1]
        assert plugin._job_statuses["FAILED"] == [2]


    @pytest.mark.parametrize(
        "hook_name",
        [
            "on_job_init",
            "on_job_queued",
            "on_job_submitted",
            "on_job_started",
            "on_job_succeeded",
            "on_job_failed",
            "on_job_killed",
            "on_job_cached",
        ],
    )
    def test_all_hooks_skip_when_disabled(self, plugin, mock_job, hook_name):
        """Every job hook should skip when email_on_job is disabled"""
        mock_job.proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_job.proc.pipeline.config.plugin_opts["email_on_job"] = False
        hook = getattr(plugin, hook_name)
        asyncio.run(hook(mock_job))
        # All status lists should still be empty
        for key in plugin._job_statuses:
            assert plugin._job_statuses[key] == []


class TestSendJobStatuses:
    """_send_job_statuses sends digest when batch interval has elapsed"""

    def test_sends_digest(self, plugin, mock_proc):
        mock_proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        # batch_interval=0 so the gate always passes
        mock_proc.pipeline.config.plugin_opts["email_batch_interval"] = 0
        plugin._job_statuses["SUCCEEDED"] = [0, 1]
        plugin._job_statuses["FAILED"] = [2]

        with patch.object(plugin, "_send_email") as mock_send:
            plugin._send_job_statuses(mock_proc)
            mock_send.assert_called_once()

            subject = mock_send.call_args[1]["subject"]
            body = mock_send.call_args[1]["body"]

            assert "Job digest" in subject
            assert "Job status digest" in body
            assert "SUCCEEDED" in body
            assert "FAILED" in body

    def test_does_not_reset(self, plugin, mock_proc):
        """_send_job_statuses no longer resets; clearing is done by caller"""
        mock_proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_proc.pipeline.config.plugin_opts["email_batch_interval"] = 0
        plugin._job_statuses["SUCCEEDED"] = [0, 1]

        with patch.object(plugin, "_send_email"):
            plugin._send_job_statuses(mock_proc)

        # Statuses are NOT cleared by _send_job_statuses itself
        assert plugin._job_statuses["SUCCEEDED"] == [0, 1]

    def test_skips_when_batch_interval_not_elapsed(self, plugin, mock_proc):
        """No send when batch_interval has not elapsed"""
        mock_proc.pipeline.config.plugin_opts["email_host"] = "smtp.example.com"
        mock_proc.pipeline.config.plugin_opts["email_batch_interval"] = 99999
        plugin._job_statuses["SUCCEEDED"] = [0, 1]

        with patch.object(plugin, "_send_email") as mock_send:
            plugin._send_job_statuses(mock_proc)
            mock_send.assert_not_called()


# ================================================================
# Module-level
# ================================================================

class TestModule:
    """Module-level attributes"""

    def test_version(self):
        assert isinstance(__version__, str)

    def test_plugin_instance(self):
        from pipen_email import email_plugin
        assert email_plugin.name == "email"
        assert email_plugin.version == __version__
        assert email_plugin.priority == 0
