"""Smoke-test example for pipen-email

Shows a two-process pipeline with email notifications enabled.
Email sending fails gracefully when no SMTP server is available.

To test with a real SMTP debug server:
    # Terminal 1 — start debug SMTP server (Python 3.6-3.11):
    python -m smtpd -c DebuggingServer -n localhost:1025
    # Python 3.12+: pip install aiosmtpd && python -m aiosmtpd -n -l localhost:1025

    # Terminal 2 — run the example:
    python example.py
"""

from __future__ import annotations

from pipen import Pipen, Proc


class SayHello(Proc):
    """Trivial process that writes a greeting."""
    input = "name:var"
    output = "outfile:file:greeting.txt"
    script = """
        echo "Hello, {{in.name}}!" > {{out.outfile}}
    """


if __name__ == "__main__":
    pipeline = Pipen(
        name="pipen-email-smoke-test",
        loglevel="debug",
        plugin_opts={
            # --- SMTP ---
            "email_host": "localhost",
            "email_port": 1025,
            # --- Envelope ---
            "email_from": "pipen@example.com",
            "email_to": "dev@example.com",
            "email_subject_prefix": "[pipen-test]",
            # --- Enable all notifications ---
            "email_on_start": True,
            "email_on_complete": True,
            "email_on_proc_start": True,
            "email_on_proc_done": True,
            # --- Job digest (opt-in) ---
            "email_on_job": True,
            "email_batch_interval": 60,
            "email_loglevel": "debug",
        },
    )
    pipeline.set_start(SayHello).set_data(["Alice", "Bob", "Carol"]).run()
