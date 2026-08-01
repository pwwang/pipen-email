"""Shared test fixtures for pipen-email"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest


@pytest.fixture
def mock_pipen():
    """Create a mock Pipen instance with config"""
    pipen = MagicMock()
    pipen.name = "TestPipeline"
    pipen.profile = "default"
    pipen.workdir = "/tmp/test-pipeline"
    pipen.outdir = "/tmp/test-pipeline/output"
    pipen.procs = []
    pipen.config = MagicMock()
    pipen.config.plugin_opts = {}
    return pipen


@pytest.fixture
def mock_proc():
    """Create a mock Proc instance"""
    proc = MagicMock()
    proc.name = "TestProc"
    proc.size = 4
    proc.workdir = "/tmp/test-proc"
    proc.plugin_opts = {}
    proc.pipeline = MagicMock()
    proc.pipeline.name = "TestPipeline"
    proc.pipeline.config = MagicMock()
    proc.pipeline.config.plugin_opts = {}
    return proc


@pytest.fixture
def mock_job(mock_proc):
    """Create a mock Job instance"""
    job = MagicMock()
    job.index = 0
    job.proc = mock_proc
    return job


@pytest.fixture
def plugin():
    """Create a fresh PipenEmailPlugin instance"""
    from pipen_email import PipenEmailPlugin

    return PipenEmailPlugin()


@pytest.fixture
def plugin_with_defaults(plugin, mock_pipen):
    """Plugin with on_init defaults set"""
    import asyncio

    async def _init():
        await plugin.on_init(mock_pipen)

    asyncio.run(_init())
    return plugin, mock_pipen
