"""A paid pull that stops part-way picks up where it left off.

Rerunning skips listings searches already paid for in the last 30 days, and a
run cut off by a restart continues on its own when the dashboard starts.
"""

import json
import os
import tempfile

import pytest
import pytest_asyncio

from sellbird.collectors import discover as D
from sellbird.config import EnvConfig, load_config
from sellbird.signals import SIGNAL_CATALOG, seed_signal_catalog
from sellbird.state import StateManager


@pytest_asyncio.fixture
async def state():
    with tempfile.TemporaryDirectory() as tmp:
        sm = StateManager(os.path.join(tmp, "test.db"))
        await sm.init_db()
        await seed_signal_catalog(sm)
        for sig in SIGNAL_CATALOG:
            await sm.set_signal_status(sig["code"], "confirmed")
        yield sm


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    async def no_geocode(state, city, radius_km=40, client=None):
        return ""
    monkeypatch.setattr(D, "geocode_city", no_geocode)


class PaidListings(D.DiscoveryProvider):
    key = "paid_listings"
    label = "Paid listings"
    kind = "listings"

    def __init__(self, cost=0.5, fail_on=None):
        self.cost, self.fail_on, self.seen = cost, fail_on, []

    def configured(self, env):
        return True

    def estimate(self, queries):
        return self.cost * len(queries)

    async def fetch(self, client, env, query):
        self.last_cost = self.cost
        if self.fail_on and query.location == self.fail_on:
            raise D.ProviderExhausted("stopped for the test")
        self.seen.append(query.location)
        slug = query.location.lower().replace(" ", "").replace(",", "")
        return [D.Business(name=f"Firm {slug}", domain=f"firm-{slug}.example",
                           provider=self.key)]


@pytest.fixture
def provider(monkeypatch):
    p = PaidListings()
    monkeypatch.setitem(D.PROVIDERS, p.key, p)
    monkeypatch.setattr("sellbird.config.load_env", lambda: EnvConfig())
    return p


def _queries(*places):
    return [D.DiscoveryQuery(term="estate planning attorney", location=p) for p in places]


@pytest.mark.asyncio
async def test_rerun_skips_searches_already_paid_for(state, provider):
    config = load_config()
    await D.run_discovery(state, config, provider.key, _queries("Aville, GA"), max_spend=5)
    report = await D.run_discovery(state, config, provider.key,
                                   _queries("Aville, GA", "Btown, TX"), max_spend=5)
    assert provider.seen == ["Aville, GA", "Btown, TX"]
    assert report.skipped_recent == 1 and report.queries == 1
    assert report.actual_cost == pytest.approx(0.5)


@pytest.mark.asyncio
async def test_estimate_counts_only_what_is_left(state, provider):
    config = load_config()
    await D.run_discovery(state, config, provider.key, _queries("Aville, GA"), max_spend=5)
    report = await D.run_discovery(state, config, provider.key,
                                   _queries("Aville, GA", "Btown, TX"), dry_run=True)
    assert report.estimated_cost == pytest.approx(0.5)


@pytest.mark.asyncio
async def test_all_done_means_nothing_runs(state, provider):
    config = load_config()
    await D.run_discovery(state, config, provider.key, _queries("Aville, GA"), max_spend=5)
    report = await D.run_discovery(state, config, provider.key, _queries("Aville, GA"),
                                   max_spend=5)
    assert report.run_id == "" and "nothing left" in report.stopped
    assert provider.seen == ["Aville, GA"]


@pytest.mark.asyncio
async def test_search_providers_still_rerun_for_rank_tracking(state, monkeypatch):
    p = PaidListings()
    p.key, p.kind = "paid_serp", "serp"
    monkeypatch.setitem(D.PROVIDERS, p.key, p)
    monkeypatch.setattr("sellbird.config.load_env", lambda: EnvConfig())
    config = load_config()
    await D.run_discovery(state, config, p.key, _queries("Aville, GA"), max_spend=5)
    await D.run_discovery(state, config, p.key, _queries("Aville, GA"), max_spend=5)
    assert p.seen == ["Aville, GA", "Aville, GA"]


@pytest.mark.asyncio
async def test_run_records_spend_and_query_list_as_it_goes(state, provider):
    provider.fail_on = "Btown, TX"
    config = load_config()
    report = await D.run_discovery(state, config, provider.key,
                                   _queries("Aville, GA", "Btown, TX", "Cburg, OH"),
                                   max_spend=5)
    run = await state.get_run(report.run_id)
    params = json.loads(run["params_json"])
    assert [q["location"] for q in params["spec"]] == ["Aville, GA", "Btown, TX", "Cburg, OH"]
    assert params["max_spend"] == 5
    assert run["cost_usd"] == pytest.approx(1.0)


def test_category_queries_one_per_place():
    config = load_config()
    qs = D.category_queries(config, ["estate_planning_attorney", "elder_law_attorney"],
                            cities=["Aville, GA", "Btown, TX"])
    assert [q.location for q in qs] == ["Aville, GA", "Btown, TX"]
    assert qs[0].category == "estate_planning_attorney,elder_law_attorney"
    assert qs[0].limit == 1000


def test_listing_categories_from_env(monkeypatch):
    config = load_config()
    config.icp.listing_categories = []
    monkeypatch.setenv("DISCOVER_LISTING_CATEGORIES", "Estate planning attorney; elder_law_attorney")
    assert D.listing_categories(config) == ["estate_planning_attorney", "elder_law_attorney"]


@pytest.mark.asyncio
async def test_listings_sends_every_category():
    import httpx
    sent = []

    def handler(request):
        sent.append(json.loads(request.content)[0])
        return httpx.Response(200, json={"cost": 0.02, "tasks": [{"result": [{"items": []}]}]})

    q = D.DiscoveryQuery(term="x", location="Aville, GA", coordinate="1,2,40",
                         category="estate_planning_attorney,elder_law_attorney", limit=1000)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await D.DataForSEOListings().fetch(
            client, {"dataforseo_login": "u", "dataforseo_password": "p"}, q)
    assert sent[0]["categories"] == ["estate_planning_attorney", "elder_law_attorney"]
    assert "title" not in sent[0]


@pytest.mark.asyncio
async def test_restart_resumes_the_interrupted_run(state, provider, monkeypatch):
    from sellbird import dashboard

    config = load_config()
    # A run that finished one search, then died with the old process.
    qs = _queries("Aville, GA", "Btown, TX")
    run_id = await state.start_run("discover", provider=provider.key, params={
        "queries": 2, "max_spend": 5.0, "spec": [D.query_spec(q) for q in qs]})
    await state.mark_discovery_done(provider.key, D.query_key(qs[0]), run_id, 1)
    await state.update_run_progress(run_id, 1, 0.5)

    calls = {}

    async def fake_prospecting(st, cfg, prov, queries, max_spend=1.0, **kw):
        calls.update(provider=prov, max_spend=max_spend, **kw)
        report = await D.run_discovery(st, cfg, prov, queries, max_spend=max_spend,
                                       resumed_from=kw.get("resumed_from", ""),
                                       skip_run_ids=kw.get("skip_run_ids"),
                                       skip_recent_days=0)
        from sellbird.pipeline import PipelineReport
        out = PipelineReport()
        out.discover = report.as_dict()
        return out

    monkeypatch.setattr(dashboard, "_state", lambda: state)
    monkeypatch.setattr("sellbird.pipeline.run_prospecting", fake_prospecting)
    monkeypatch.setattr("sellbird.config.load_config", lambda: config)

    assert await dashboard._resume_interrupted_discovery() == "resumed"
    await dashboard._discovery_task
    assert provider.seen == ["Btown, TX"]           # only what was left
    assert calls["max_spend"] == pytest.approx(4.5)  # the cap minus what it spent
    old = await state.get_run(run_id)
    assert old["status"] == "interrupted"
    # Nothing is left running, so a second start does nothing.
    assert await dashboard._resume_interrupted_discovery() == ""


@pytest.mark.asyncio
async def test_no_resume_when_paused(state, provider, monkeypatch):
    from sellbird import dashboard

    await state.start_run("discover", provider=provider.key, params={
        "max_spend": 5.0, "spec": [D.query_spec(q) for q in _queries("Aville, GA")]})
    await state.set_setting("discovery_paused", "1")
    monkeypatch.setattr(dashboard, "_state", lambda: state)
    assert await dashboard._resume_interrupted_discovery() == "paused"
