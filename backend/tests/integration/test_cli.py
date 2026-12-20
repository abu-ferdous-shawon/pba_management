"""Operational CLI: first-owner bootstrap is safe to run on every deploy."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from sqlalchemy import text

from app import cli
from app.core.config import get_settings
from tests.conftest import PASSWORD, Infra

pytestmark = pytest.mark.integration


async def test_bootstrap_creates_owner_once_and_is_then_a_no_op(
    app: FastAPI, infra: Infra, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PBA_DATABASE_URL", infra.database_url)
    monkeypatch.setenv("PBA_ARGON2_MEMORY_KIB", "8192")
    monkeypatch.setenv("PBA_ARGON2_TIME_COST", "1")
    get_settings.cache_clear()
    try:
        assert await cli.bootstrap_owner("firstowner", PASSWORD) is True
        assert await cli.bootstrap_owner("someoneelse", PASSWORD) is False
    finally:
        get_settings.cache_clear()
    async with app.state.engine.connect() as conn:
        rows = (await conn.execute(text("SELECT username, role FROM users"))).all()
    assert [(r.username, r.role) for r in rows] == [("firstowner", "owner")]


def test_bootstrap_command_skips_when_env_is_missing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("PBA_BOOTSTRAP_OWNER_USERNAME", raising=False)
    monkeypatch.delenv("PBA_BOOTSTRAP_OWNER_PASSWORD", raising=False)
    assert cli.main(["bootstrap-owner"]) == 0
    assert "skipped" in capsys.readouterr().out
