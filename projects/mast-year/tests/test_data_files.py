"""Tests for how build.py combines data/app.json with the state files. Fixtures are in conftest.py."""
import pytest


# --- combining app.json and a state file (sample project) --------------------

def test_page_data_has_shared_values_at_the_top_and_each_state_under_states(build):
    assert build.page_data["meta"]["version"] == "v0.1.0"                            # app.json
    assert build.page_data["levels"] == [{"name": "Clear", "verdict": "No hunting"}]  # app.json
    [state] = build.page_data["states"]
    assert state["id"] == "testland"                                                 # its file name
    assert state["meta"] == {"region": "Test region", "verified": "2026-03-07"}      # testland.json
    assert state["places"][0]["id"] == "pn"


def test_a_state_file_with_its_own_id_stops_the_build(make_build, sample_data, split):
    _, state = split(sample_data)
    state["id"] = "elsewhere"
    with pytest.raises(SystemExit, match="file name"):
        make_build(sample_data, files={"testland.json": state})


def test_a_meta_value_in_both_files_stops_the_build(make_build, sample_data, split):
    _, state = split(sample_data)
    state["meta"]["version"] = "v9.9.9"
    with pytest.raises(SystemExit, match="version"):
        make_build(sample_data, files={"testland.json": state})


def test_a_top_level_key_in_both_files_stops_the_build(make_build, sample_data, split):
    _, state = split(sample_data)
    state["levels"] = []
    with pytest.raises(SystemExit, match="levels"):
        make_build(sample_data, files={"testland.json": state})


def test_only_the_state_listed_in_app_json_is_built(make_build, sample_data, split):
    _, other = split(sample_data)
    other["places"] = [{"id": "elsewhere", "name": "Not live yet"}]
    module, project = make_build(sample_data, files={"otherland.json": other})
    module.main()
    page = (project / "index.html").read_text(encoding="utf-8")
    assert "Prather’s Neck WMA" in page
    assert "Not live yet" not in page


def test_every_live_state_is_embedded_in_app_json_order(make_build, sample_data, split):
    app, state = split(sample_data)
    app["states"] = ["otherland", "testland"]
    other = {**state, "places": [{"id": "elsewhere", "name": "Second state"}]}
    module, _ = make_build(sample_data, files={"app.json": app, "otherland.json": other})
    assert [s["id"] for s in module.page_data["states"]] == ["otherland", "testland"]
    assert module.page_data["states"][0]["places"][0]["id"] == "elsewhere"


def test_the_first_live_state_feeds_the_verified_date_and_the_sources(make_build, sample_data, split):
    app, state = split(sample_data)
    app["states"] = ["otherland", "testland"]
    other = {**state, "meta": {"verified": "2026-01-02"}, "sources": [["Other source", "https://other.example/"]]}
    module, project = make_build(sample_data, files={"app.json": app, "otherland.json": other})
    module.main()
    about = (project / "about.html").read_text(encoding="utf-8")
    assert "VERIFIED=Jan 2, 2026" in about
    assert "Other source" in about and "Second source" not in about


# --- the real data files -----------------------------------------------------

def test_real_app_json_lists_live_states_that_have_files(real_app, real_states):
    assert real_app["states"], "data/app.json lists no live states"
    for state in real_app["states"]:
        assert state in real_states, f"data/app.json lists {state}, but data/{state}.json is missing"


def test_real_place_ids_are_unique_across_states(real_states):
    seen = {}
    for state, d in real_states.items():
        for p in d["places"]:
            assert p["id"] not in seen, f"{p['id']} is in both {seen.get(p['id'])} and {state}"
            seen[p["id"]] = state


def test_real_page_data_has_the_shared_and_state_values(real_build):
    module, _ = real_build
    for key in ("name", "slug", "version"):
        assert module.page_data["meta"].get(key), key
    assert len(module.page_data["levels"]) == 5
    for state in module.page_data["states"]:
        assert state["meta"].get("verified"), state["id"]


def test_real_template_reads_state_data_through_the_states_list(real_template):
    # State data is under DATA.states, so DATA.places (and the like) would be undefined on the page.
    for key in ("places", "trails", "seasons", "sundayRules", "areas", "sources"):
        assert f"DATA.{key}" not in real_template, f"template.html reads DATA.{key}"
