"""Company discovery searches rotate, so the same searches don't return the same known firms every cycle."""
from types import SimpleNamespace

from sellbird.agents.scout import MAX_QUERIES_PER_CYCLE, US_STATE_NAMES, Scout


def _scout(industries, geography, size=""):
    s = Scout.__new__(Scout)
    s.config = SimpleNamespace(icp=SimpleNamespace(industries=industries, geography=geography, company_size=size))
    return s


def test_country_wide_geography_expands_to_states_and_rotates():
    s = _scout(["Estate Planning Law Firms", "Wealth Management Firms"], ["United States"])
    pool = s._company_query_pool()
    assert len(pool) == 3 * len(US_STATE_NAMES) * 2
    assert not any("United States" in q for q in pool)
    seen = set()
    cycles = len(pool) // MAX_QUERIES_PER_CYCLE
    for c in range(cycles):
        qs = s._build_company_search_queries(cycle=c)
        assert len(qs) == MAX_QUERIES_PER_CYCLE
        seen.update(qs)
    assert seen == set(pool), "every search is used before any repeats"
    assert s._build_company_search_queries(cycle=cycles) == s._build_company_search_queries(cycle=0)


def test_consecutive_cycles_differ_and_cover_places_first():
    s = _scout(["Trust Law Firms"], ["USA"])
    a, b = s._build_company_search_queries(cycle=0), s._build_company_search_queries(cycle=1)
    assert set(a).isdisjoint(b)
    assert a == ['"Trust Law Firms" Alabama', '"Trust Law Firms" Alaska', '"Trust Law Firms" Arizona']


def test_specific_places_are_kept_and_empty_icp_is_safe():
    s = _scout(["Probate Attorneys"], ["Denver, CO", "Austin, TX"])
    pool = s._company_query_pool()
    assert '"Probate Attorneys" Denver, CO' in pool and "top Probate Attorneys in Austin, TX" in pool
    assert len(pool) == 6
    assert _scout([], [])._build_company_search_queries(cycle=5) == []
    only_industry = _scout(["Tax Law Firms"], [], size="1-10")
    assert only_industry._build_company_search_queries(cycle=0) == ['"Tax Law Firms" company "1-10"']
