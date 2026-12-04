"""pipen-email plugin: Email notifications for pipeline status changes"""
# pyright: reportArgumentType=false
# pyright: reportOptionalMemberAccess=false
from __future__ import annotations

import smtplib
import time
from email.message import EmailMessage
from typing import TYPE_CHECKING, Callable

from pipen import plugin
from pipen.utils import brief_list, get_logger
from xqute.defaults import JobStatus

if TYPE_CHECKING:
    from pipen import Pipen, Proc
    from pipen.job import Job

__version__ = "0.0.3"

logger = get_logger("email")


class EmailSendError(Exception):
    """Raised when email sending fails"""


class PipenEmailPlugin:
    """Send email notifications on pipeline/process/job status changes"""

    name = "email"
    version = __version__
    priority = 0  # after core (-1000), before most other plugins

    def __init__(self) -> None:
        self.tick = time.monotonic()
        self._job_statuses: dict[str, list[int]] = {
            "INIT": [],
            "SUBMITTED": [],
            "QUEUED": [],
            "RUNNING": [],
            "KILLED": [],
            "SUCCEEDED": [],
            "FAILED": [],
            "CACHED": [],
        }

    def _clear_for_next_process(self) -> None:
        """Reset job status tracking for the next process"""
        for key in self._job_statuses:
            self._job_statuses[key].clear()
        self.tick = time.monotonic()

    # ---------------------------------------------------------------
    # Configuration
    # ---------------------------------------------------------------

    @plugin.impl
    async def on_init(self, pipen: Pipen) -> None:
        """Set default plugin options for email notifications"""
        opts = pipen.config.plugin_opts

        # --- SMTP connection ---
        opts.setdefault("email_host", None)
        opts.setdefault("email_port", 25)
        opts.setdefault("email_use_tls", False)
        opts.setdefault("email_use_ssl", False)
        opts.setdefault("email_username", None)
        opts.setdefault("email_password", None)
        opts.setdefault("email_timeout", 30)

        # --- Email envelope ---
        opts.setdefault("email_from", "pipen@localhost")
        opts.setdefault("email_to", None)
        opts.setdefault("email_cc", None)
        opts.setdefault("email_bcc", None)
        opts.setdefault("email_subject_prefix", "[pipen]")

        # --- Pipeline lifecycle ---
        opts.setdefault("email_on_start", True)
        opts.setdefault("email_on_complete", True)

        # --- Process lifecycle ---
        opts.setdefault("email_on_proc_start", True)
        opts.setdefault("email_on_proc_done", True)
        opts.setdefault("email_on_proc_shutdown", True)

        # --- Job lifecycle ---
        opts.setdefault("email_on_job", False)
        opts.setdefault("email_batch_interval", 60)

        # log level
        opts.setdefault("email_loglevel", "info")

    # ---------------------------------------------------------------
    # Email sending core
    # ---------------------------------------------------------------

    def _get_recipients(self, plugin_opts: dict | None = None) -> list[str]:
        """Resolve TO/CC/BCC into a flat list of recipient addresses"""
        opts = plugin_opts or {}
        recipients: list[str] = []
        for key in ("email_to", "email_cc", "email_bcc"):
            val = opts.get(key)
            if not val:
                continue
            if isinstance(val, str):
                recipients.extend(addr.strip() for addr in val.split(","))
            elif isinstance(val, (list, tuple)):
                recipients.extend(val)
        return recipients

    def _send_email(
        self,
        subject: str,
        body: str,
        plugin_opts: dict | None = None,
        *,
        to_override: str | list[str] | None = None,
        log_fn: Callable | None = None,
    ) -> bool:
        """Send a single email.

        Args:
            subject: Email subject line (prefix is prepended)
            body: Plain text body
            to_override: Override the configured TO address
        Returns:
            True if sent successfully, False otherwise
        """
        opts = plugin_opts or {}
        if log_fn:  # pragma: no cover
            log_fun = lambda level, msg, *args, **kwargs: log_fn(
                level, msg, *args, **kwargs, logger=logger
            )
        else:
            log_fun = logger.log

        if to_override:
            if isinstance(to_override, str):
                recipients = [addr.strip() for addr in to_override.split(",")]
            else:
                recipients = list(to_override)
        else:
            recipients = self._get_recipients(plugin_opts=plugin_opts)

        if not recipients:
            # debug
            log_fun(10, "No recipients configured; skipping email: %s", subject)
            return False

        prefix = opts.get("email_subject_prefix", "[pipen]")
        full_subject = f"{prefix} {subject}"

        msg = EmailMessage()
        msg.set_content(body, subtype="plain", charset="utf-8")
        msg["Subject"] = full_subject
        msg["From"] = opts["email_from"]
        msg["To"] = ", ".join(recipients)
        if opts.get("email_cc"):
            msg["Cc"] = str(opts["email_cc"])

        host = opts["email_host"]
        port = opts["email_port"]
        timeout = opts.get("email_timeout", 30)

        try:
            if opts.get("email_use_ssl"):
                with smtplib.SMTP_SSL(host, port, timeout=timeout) as smtp:
                    if opts.get("email_username"):
                        smtp.login(opts["email_username"], opts["email_password"])
                    smtp.send_message(msg)
            else:
                with smtplib.SMTP(host, port, timeout=timeout) as smtp:
                    if opts.get("email_use_tls"):
                        smtp.starttls()
                    if opts.get("email_username"):
                        smtp.login(opts["email_username"], opts["email_password"])
                    smtp.send_message(msg)

            log_fun(
                10, "Email sent: %r to %d recipient(s)", full_subject, len(recipients)
            )
            return True

        except Exception as exc:
            log_fun(40, "Failed to send email %r: %s", subject, exc)
            return False

    @staticmethod
    def _should_send(pipen: Pipen, key: str) -> bool:
        """Check if a specific email notification is enabled"""
        return pipen.config.plugin_opts.get(
            "email_host", None
        ) and pipen.config.plugin_opts.get(key, False)

    # ---------------------------------------------------------------
    # Pipeline-level hooks
    # ---------------------------------------------------------------

    @plugin.impl
    async def on_start(self, pipen: Pipen) -> None:
        """Send pipeline started email"""
        loglevel = pipen.config.plugin_opts.get("email_loglevel", "info")
        logger.setLevel(loglevel if isinstance(loglevel, int) else loglevel.upper())

        if not PipenEmailPlugin._should_send(pipen, "email_on_start"):
            return

        self._send_email(
            subject="Pipeline STARTED",
            body=self._pipeline_body(pipen, "STARTED"),
            plugin_opts=pipen.config.plugin_opts,
        )

    @plugin.impl
    async def on_complete(self, pipen: Pipen, succeeded: bool) -> None:
        """Send pipeline completed/failed email"""
        if not PipenEmailPlugin._should_send(pipen, "email_on_complete"):
            return

        status = "COMPLETED" if succeeded else "FAILED"
        self._send_email(
            subject=f"Pipeline {status}",
            body=self._pipeline_body(pipen, status),
            plugin_opts=pipen.config.plugin_opts,
        )

    def _pipeline_body(self, pipen: Pipen, status: str) -> str:
        """Build a standard pipeline status email body"""
        lines = [
            f"Pipeline: {pipen.name}",
            f"Status: {status}",
            f"Workdir: {pipen.workdir}",
            f"Outdir: {pipen.outdir}",
        ]
        if pipen.procs:
            lines.append(f"Processes: {len(pipen.procs)}")
            proc_names = ", ".join(p.name for p in pipen.procs)  # type: ignore
            lines.append(f"Process names: {proc_names}")
        return "\n".join(lines) + "\n"

    # ---------------------------------------------------------------
    # Process-level hooks
    # ---------------------------------------------------------------

    @plugin.impl
    async def on_proc_start(self, proc: Proc) -> None:
        """Send process started email (opt-in)"""
        if not PipenEmailPlugin._should_send(proc.pipeline, "email_on_proc_start"):
            return

        self._send_email(
            subject=f"Process STARTED: {proc.name}",
            body=self._proc_body(proc, "STARTED"),
            plugin_opts=proc.pipeline.config.plugin_opts,
            log_fn=proc.log,
        )

    @plugin.impl
    async def on_proc_done(self, proc: Proc, succeeded: bool | str) -> None:
        """Send process done/failed email (opt-in)"""
        if not PipenEmailPlugin._should_send(proc.pipeline, "email_on_proc_done"):
            return

        if succeeded is False:
            status = "FAILED"
        elif succeeded == "cached":
            status = "CACHED"
        else:
            status = "COMPLETED"

        post_lines = [""]
        post_lines.append("Job status summary:")
        for status_key, indices in self._job_statuses.items():
            post_lines.append(f"{status_key}: {brief_list(indices)}")

        failed_jobs = [job for job in proc.jobs if job._status == JobStatus.FAILED]
        if status == "FAILED" and failed_jobs:
            job = failed_jobs[0]
            post_lines.append("")
            post_lines.append(f"Information for job #{job.index}:")
            post_lines.append(f"- script: {job.script_file}")
            post_lines.append(f"- stdout: {job.stdout_file}")
            post_lines.append(f"- stderr: {job.stderr_file}")

            stderr = (
                await job.stderr_file.a_read_text()
                if await job.stderr_file.a_is_file()
                else ""
            )
            if stderr:
                post_lines.append("")
                post_lines.append("Full STDERR:")
                post_lines.append("----------------")
                post_lines.append(stderr)

        self._send_email(
            subject=f"Process {status}: {proc.name}",
            body=self._proc_body(proc, status, post_lines=post_lines),
            plugin_opts=proc.pipeline.config.plugin_opts,
            log_fn=proc.log,
        )

        # clear job statuses and tick for next process
        self._clear_for_next_process()

    @plugin.impl
    def on_proc_shutdown(self, proc: Proc, sig: int) -> None:
        """Send process shutdown email (opt-in)"""

        if (
            not PipenEmailPlugin._should_send(proc.pipeline, "email_on_proc_shutdown")
            or not sig
        ):
            return

        self._send_email(
            subject=(f"Process SHUTDOWN: {proc.name} (signal: {sig})"),
            body=self._proc_body(proc, f"SHUTDOWN (signal {sig})"),
            plugin_opts=proc.pipeline.config.plugin_opts,
            log_fn=proc.log,
        )

    def _proc_body(
        self,
        proc: Proc,
        status: str,
        post_lines: list[str] | None = None,
    ) -> str:
        """Build process status email body"""
        lines = [
            f"Pipeline: {proc.pipeline.name}",
            f"Process: {proc.name}",
            f"Status: {status}",
            f"Jobs: {proc.size}",
        ]

        if proc.workdir:
            lines.append(f"Workdir: {proc.workdir}")

        if post_lines:
            lines.extend(post_lines)
        return "\n".join(lines) + "\n"

    # ---------------------------------------------------------------
    # Job-level hooks
    # ---------------------------------------------------------------

    @plugin.impl
    async def on_job_init(self, job: Job) -> None:
        """Record job init (opt-in, batched)"""
        if not PipenEmailPlugin._should_send(job.proc.pipeline, "email_on_job"):
            return

        self._job_statuses["INIT"].append(job.index)
        self._send_job_statuses(job.proc)

    @plugin.impl
    async def on_job_queued(self, job: Job) -> None:
        """Record job queued (opt-in, batched)"""
        if not PipenEmailPlugin._should_send(job.proc.pipeline, "email_on_job"):
            return

        self._job_statuses["QUEUED"].append(job.index)
        self._send_job_statuses(job.proc)

    @plugin.impl
    async def on_job_submitted(self, job: Job) -> None:
        """Record job submitted (opt-in, batched)"""
        if not PipenEmailPlugin._should_send(job.proc.pipeline, "email_on_job"):
            return

        self._job_statuses["SUBMITTED"].append(job.index)
        self._send_job_statuses(job.proc)

    @plugin.impl
    async def on_job_started(self, job: Job) -> None:
        """Record job started (opt-in, batched)"""
        if not PipenEmailPlugin._should_send(job.proc.pipeline, "email_on_job"):
            return

        self._job_statuses["RUNNING"].append(job.index)
        self._send_job_statuses(job.proc)

    @plugin.impl
    async def on_job_succeeded(self, job: Job) -> None:
        """Record job succeeded (opt-in, batched)"""
        if not PipenEmailPlugin._should_send(job.proc.pipeline, "email_on_job"):
            return

        self._job_statuses["SUCCEEDED"].append(job.index)
        self._send_job_statuses(job.proc)

    @plugin.impl
    async def on_job_failed(self, job: Job) -> None:
        """Record job failed (opt-in, batched)"""
        if not PipenEmailPlugin._should_send(job.proc.pipeline, "email_on_job"):
            return

        self._job_statuses["FAILED"].append(job.index)
        self._send_job_statuses(job.proc)

    @plugin.impl
    async def on_job_killed(self, job: Job) -> None:
        """Record job killed (opt-in, batched)"""
        if not PipenEmailPlugin._should_send(job.proc.pipeline, "email_on_job"):
            return

        self._job_statuses["KILLED"].append(job.index)
        self._send_job_statuses(job.proc)

    @plugin.impl
    async def on_job_cached(self, job: Job) -> None:
        """Record job cached (opt-in, batched)"""
        if not PipenEmailPlugin._should_send(job.proc.pipeline, "email_on_job"):
            return

        self._job_statuses["CACHED"].append(job.index)
        self._send_job_statuses(job.proc)

    def _send_job_statuses(self, proc: Proc) -> None:
        """Send accumulated job statuses as a digest email; then reset"""
        if time.monotonic() - self.tick > proc.pipeline.config.plugin_opts.get(
            "email_batch_interval", 60
        ):
            # Collect non-empty statuses before mutating
            status_lines: list[str] = []
            status_lines.append("Job status digest:")
            status_lines.append("---------------------")
            for status, indices in self._job_statuses.items():
                status_lines.append(f"{status}: {brief_list(indices)}")

            self._send_email(
                subject=f"Job digest: {proc.name}",
                body="\n".join(status_lines),
                plugin_opts=proc.pipeline.config.plugin_opts,
                log_fn=proc.log,
            )
            self.tick = time.monotonic()


email_plugin = PipenEmailPlugin()
