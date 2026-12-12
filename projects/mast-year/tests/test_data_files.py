"""Tests for how build.py combines data/app.json with the state files. Fixtures are in conftest.py."""
import json

import pytest


# --- combining app.json and a state file (sample project) --------------------

def test_page_data_takes_shared_values_from_app_json_and_the_rest_from_the_state(build):
    assert build.data["meta"]["version"] == "v0.1.0"      # app.json
    assert build.data["meta"]["verified"] == "2026-03-07"  # testland.json
    assert build.data["levels"] == [{"name": "Clear", "verdict": "No hunting"}]  # app.json
    assert build.data["places"][0]["id"] == "pn"           # testland.json


def test_the_live_states_list_stays_out_of_the_page(page_fields):
    assert "states" not in json.loads(page_fields["DATA"])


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


def test_more_than_one_live_state_stops_the_build(make_build, sample_data, split):
    app, state = split(sample_data)
    app["states"] = ["testland", "otherland"]
    with pytest.raises(SystemExit, match="2 live states"):
        make_build(sample_data, files={"app.json": app, "otherland.json": state})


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
    for key in ("name", "slug", "version", "verified"):
        assert module.data["meta"].get(key), key
    assert len(module.data["levels"]) == 5
