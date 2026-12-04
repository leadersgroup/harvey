"""Companies held for an unknown country get their location from their own
site, and businesses that sell to the ICP (agencies, recruiters, directories)
are not treated as part of it."""
from types import SimpleNamespace

import pytest

from sellbird.agents.scout import Scout
from sellbird.collectors.fit import industry_fit

ICP = ["Estate Planning Law Firms", "Financial Advisory & Wealth Management Firms"]
FIRM_HOME = ("<html><body><h1>Example Law Group</h1><p>Practice areas: wills, trusts, probate. "
             "Our attorneys. Free consultation.</p></body></html>")
CONTACT = ("<html><body><p>Visit us: 100 Main Street, Suite 200, Springfield, IL 62701</p>"
           "</body></html>")


class FakeState:
    def __init__(self, companies, prospects=None):
        self.companies = companies
        self.prospects = prospects or {}
        self.settings = {}

    async def get_company(self, cid):
        c = self.companies.get(cid)
        return SimpleNamespace(**c) if c else None

    async def set_company_location(self, cid, loc):
        if self.companies[cid]["location"]:
            return False
        self.companies[cid]["location"] = loc
        return True

    async def companies_missing_location(self, limit=5):
        return [{"id": k, **v} for k, v in self.companies.items() if not v["location"]][:limit]

    async def drop_new_prospects(self, cid):
        n = self.prospects.get(cid, 0)
        self.prospects[cid] = 0
        return n

    async def get_setting(self, key):
        return self.settings.get(key)

    async def set_setting(self, key, value):
        self.settings[key] = value


class FakeBrain:
    def __init__(self, verdicts):
        self.verdicts, self.calls = verdicts, 0

    async def think_json(self, prompt, **kw):
        self.calls += 1
        for domain, verdict in self.verdicts.items():
            if domain in prompt:
                return {"is_the_business": verdict, "kind": "test"}
        return None


def _scout(state, brain, sites):
    s = Scout.__new__(Scout)
    s.state, s.brain = state, brain
    s.config = SimpleNamespace(icp=SimpleNamespace(industries=ICP),
                               compliance=SimpleNamespace(allowed_countries=["US"]))
    s._site_reads, s._challenged = {}, set()

    async def read_site(domain):
        pages = sites[domain]["pages"]
        return {"base": f"https://{domain}", "pages": list(pages), "tried": set(),
                "challenged": False, "fetches": 1}

    async def site_fetch(site, url):
        path = url.split(site["base"], 1)[-1]
        html = sites[site["base"].split("//")[1]].get("extra", {}).get(path)
        return SimpleNamespace(url=url, text=html) if html else None

    s._read_site, s._site_fetch = read_site, site_fetch
    return s


@pytest.mark.asyncio
async def test_location_comes_from_the_contact_page():
    state = FakeState({"c1": {"domain": "example-law.com", "name": "Example", "location": ""}})
    sites = {"example-law.com": {"pages": [("https://example-law.com/", FIRM_HOME)],
                                 "extra": {"/contact": CONTACT}}}
    s = _scout(state, FakeBrain({}), sites)
    assert await s._fill_location("c1", "example-law.com") == "Springfield, IL"
    assert state.companies["c1"]["location"] == "Springfield, IL"


@pytest.mark.asyncio
async def test_an_existing_location_is_kept():
    state = FakeState({"c1": {"domain": "example-law.com", "name": "Example", "location": "Austin, TX"}})
    s = _scout(state, FakeBrain({}), {"example-law.com": {"pages": [("u", CONTACT)]}})
    assert await s._fill_location("c1", "example-law.com") == "Austin, TX"


@pytest.mark.asyncio
async def test_held_vendor_loses_its_prospects_and_firm_is_located():
    state = FakeState(
        {"v": {"domain": "agency.example", "name": "Agency", "location": ""},
         "f": {"domain": "example-law.com", "name": "Firm", "location": ""}},
        prospects={"v": 2, "f": 1})
    sites = {"agency.example": {"pages": [("https://agency.example/", FIRM_HOME)]},
             "example-law.com": {"pages": [("https://example-law.com/", FIRM_HOME + CONTACT)]}}
    s = _scout(state, FakeBrain({"agency.example": False, "example-law.com": True}), sites)
    await s._locate_held()
    assert state.prospects == {"v": 0, "f": 1}
    assert state.companies["f"]["location"] == "Springfield, IL"
    # Tried this week: a second pass leaves both alone.
    state.companies["f"]["location"] = ""
    await s._locate_held()
    assert state.companies["f"]["location"] == ""


@pytest.mark.asyncio
async def test_claude_unavailable_lets_a_firm_through():
    s = _scout(FakeState({}), FakeBrain({}), {"example-law.com": {"pages": [("u", FIRM_HOME)]}})
    assert await s._fits_icp("example-law.com") is True


@pytest.mark.parametrize("text", [
    "Law firm marketing and SEO for law firms. Our attorneys love us. Get listed today.",
    "Attorney search and legal recruiting for top law firms. Find a lawyer job.",
    "Top-rated lawyers directory. Claim your profile. Find a lawyer near you.",
])
def test_agencies_recruiters_and_directories_do_not_fit(text):
    assert industry_fit(text, ICP)[0] is False
