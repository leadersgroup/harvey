"""REOON_DAILY_LIMIT caps Reoon checks per UTC day, and persists the count."""
import asyncio

import pytest

from sellbird.integrations import email_finder as ef


class FakeState:
    def __init__(self):
        self.settings = {}

    async def get_setting(self, key, default=""):
        return self.settings.get(key, default)

    async def increment_setting(self, key, by=1):
        value = int(self.settings.get(key, "0")) + by
        self.settings[key] = str(value)
        return value


class FakeResponse:
    status_code = 200
    text = ""

    def json(self):
        return {"status": "safe"}


class FakeClient:
    calls = 0

    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def get(self, *a, **k):
        FakeClient.calls += 1
        return FakeResponse()


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    ef._REOON_USAGE.update(state=None, day="", used=0)
    ef._REOON_EMPTY["empty"] = False
    FakeClient.calls = 0
    monkeypatch.setattr(ef.httpx, "AsyncClient", FakeClient)
    yield
    ef._REOON_USAGE.update(state=None, day="", used=0)


def test_cap_stops_checks(monkeypatch):
    monkeypatch.setenv("REOON_DAILY_LIMIT", "2")
    state = FakeState()

    async def run():
        await ef.bind_reoon_usage(state)
        results = [await ef.verify_reoon(f"p{i}@example.com", "k") for i in range(4)]
        return results

    results = asyncio.run(run())
    assert FakeClient.calls == 2
    assert results[2] is None and results[3] is None
    assert ef.reoon_ran_out()
    assert list(state.settings.values()) == ["2"]


def test_count_survives_restart(monkeypatch):
    monkeypatch.setenv("REOON_DAILY_LIMIT", "3")
    state = FakeState()
    state.settings[ef._reoon_usage_key(ef._reoon_today())] = "3"

    async def run():
        await ef.bind_reoon_usage(state)
        return await ef.verify_reoon("p@example.com", "k")

    assert asyncio.run(run()) is None
    assert FakeClient.calls == 0


def test_no_limit_by_default(monkeypatch):
    monkeypatch.delenv("REOON_DAILY_LIMIT", raising=False)

    async def run():
        for i in range(5):
            await ef.verify_reoon(f"p{i}@example.com", "k")

    asyncio.run(run())
    assert FakeClient.calls == 5
    assert not ef.reoon_ran_out()


def test_paused_message_when_cap_spent(monkeypatch):
    monkeypatch.setenv("REOON_DAILY_LIMIT", "1")
    monkeypatch.delenv("HUNTER_API_KEY", raising=False)

    class Env:
        reoon_api_key = "k"
        zerobounce_api_key = ""

    async def run():
        await ef.verify_reoon("p@example.com", "k")
        return await ef.verification_paused(Env())

    assert "REOON_DAILY_LIMIT=1" in asyncio.run(run())


def test_same_start_and_end_means_no_quiet_hours():
    from types import SimpleNamespace

    from sellbird.config import QuietHoursConfig
    from sellbird.main import in_quiet_hours

    qh = QuietHoursConfig(start="00:00", end="00:00")
    config = SimpleNamespace(usage=SimpleNamespace(quiet_hours=qh))
    assert in_quiet_hours(config) is False
