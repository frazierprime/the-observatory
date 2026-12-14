"""Tests for src/build.py. Fixtures are in conftest.py.

Run from the mast-year folder:  python3 -m pytest
"""
import datetime as dt
import json
import re

import pytest

PLACEHOLDERS = ("__NAME__", "__SLUG__", "__HOME_URL__", "__HOME_LABEL__",
                "__MAILTO__", "__VERIFIED__", "__ICS__", "__DATA__", "__SOURCES__")


# --- esc: iCalendar TEXT escaping -------------------------------------------

def test_esc_escapes_commas_semicolons_and_newlines(build):
    assert build.esc("a,b;c\nd") == "a\\,b\\;c\\nd"


def test_esc_escapes_backslash_before_adding_its_own(build):
    # A backslash in the input is doubled once; the "\;" that esc adds is not doubled again.
    assert build.esc("\\;") == "\\\\\\;"


def test_esc_leaves_plain_text_alone(build):
    assert build.esc("Deer archery (proposed) - Region B") == "Deer archery (proposed) - Region B"


# --- fold: 75-octet line folding ---------------------------------------------

def test_fold_leaves_a_75_octet_line_alone(build):
    assert build.fold("A" * 75) == "A" * 75


def test_fold_splits_a_76_octet_line_with_a_space_continuation(build):
    assert build.fold("A" * 76) == "A" * 75 + "\r\n A"


def test_fold_keeps_every_physical_line_within_75_octets_and_round_trips(build, unfold):
    line = "SUMMARY:" + "x" * 300
    folded = build.fold(line)
    parts = folded.split("\r\n")
    assert len(parts) > 3
    assert all(len(p.encode("utf-8")) <= 75 for p in parts)
    assert all(p.startswith(" ") for p in parts[1:])
    assert unfold(folded) == line


def test_fold_does_not_split_a_two_byte_character(build):
    # "é" sits on octets 75-76, so the cut moves back to before it.
    assert build.fold("A" * 74 + "é" + "B") == "A" * 74 + "\r\n éB"


def test_fold_does_not_split_a_four_byte_character(build):
    assert build.fold("A" * 73 + "\U0001F332" + "B") == "A" * 73 + "\r\n \U0001F332B"


def test_fold_handles_long_all_multibyte_text(build, unfold):
    line = "é" * 120  # 240 octets
    folded = build.fold(line)
    parts = folded.split("\r\n")
    assert all(len(p.encode("utf-8")) <= 75 for p in parts)
    assert unfold(folded) == line


# --- day ---------------------------------------------------------------------

def test_day_parses_iso_dates(build):
    assert build.day("2026-12-08") == dt.date(2026, 12, 8)


def test_day_rejects_an_impossible_date(build):
    with pytest.raises(ValueError):
        build.day("2026-02-30")


# --- build_ics: calendar shape -----------------------------------------------

def test_ics_is_a_crlf_calendar(build):
    ics = build.build_ics()
    assert ics.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n")
    assert ics.endswith("\r\nEND:VCALENDAR\r\n")
    assert re.search(r"(?<!\r)\n", ics) is None  # no bare LF anywhere


def test_ics_header_names_the_app(build, unfold):
    lines = unfold(build.build_ics()).split("\r\n")
    assert "PRODID:-//Mast & Year//Frederick MD//EN" in lines
    assert "X-WR-CALNAME:Mast & Year - Frederick hunting seasons" in lines


def test_ics_physical_lines_are_at_most_75_octets(build):
    assert all(len(l.encode("utf-8")) <= 75 for l in build.build_ics().split("\r\n"))


def test_ics_event_count_is_kept_seasons_plus_unique_sundays(events):
    # Seasons 1, 3, 4 are kept; Sundays 2026-10-04, 2026-11-15 (listed twice), 2027-10-03.
    assert len(events) == 6


def test_every_event_has_a_unique_uid(events):
    uids = [e["UID"] for e in events]
    assert len(uids) == len(set(uids))


def test_every_event_is_transparent(events):
    assert all(e["TRANSP"] == "TRANSPARENT" for e in events)


def test_dtstamp_is_the_current_utc_time(build, parse_events):
    before = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    evs = parse_events(build.build_ics())
    after = dt.datetime.now(dt.timezone.utc)
    stamps = {e["DTSTAMP"] for e in evs}
    assert len(stamps) == 1  # one stamp for the whole build
    stamp = stamps.pop()
    assert re.fullmatch(r"\d{8}T\d{6}Z", stamp)
    parsed = dt.datetime.strptime(stamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc)
    assert before <= parsed <= after


# --- build_ics: season events ------------------------------------------------

def test_only_level_2_plus_seasons_outside_region_a_become_events(events):
    season_uids = sorted(e["UID"] for e in events if "-season-" in e["UID"])
    assert season_uids == [
        "mast-year-season-1-2026-09-11@mast-year",
        "mast-year-season-3-2026-11-28@mast-year",
        "mast-year-season-4-2027-12-31@mast-year",
    ]


def test_season_uid_uses_the_original_row_index(make_build, sample_data, parse_events):
    # Removing a skipped row before a kept one shifts its index, so its UID changes.
    # (Documents that UIDs depend on row order in data/*.json.)
    del sample_data["seasons"][0]
    module, _ = make_build(sample_data)
    uids = {e["UID"] for e in parse_events(module.build_ics())}
    assert "mast-year-season-0-2026-09-11@mast-year" in uids
    assert "mast-year-season-1-2026-09-11@mast-year" not in uids


def test_season_titles_carry_the_level_tag_and_escaped_label(events_by_summary):
    assert set(s for s in events_by_summary if not s.startswith("Sunday")) == {
        "[CAUTION] Deer\\, archery",
        "[AVOID] Deer firearms",
        "[HIGH] Muzzleloader (proposed)",
    }


def test_season_dtend_is_the_day_after_the_last_day(events_by_summary):
    archery = events_by_summary["[CAUTION] Deer\\, archery"]
    assert archery["DTSTART;VALUE=DATE"] == "20260911"
    assert archery["DTEND;VALUE=DATE"] == "20270201"  # Jan 31 + 1, across a month and year
    firearms = events_by_summary["[AVOID] Deer firearms"]
    assert (firearms["DTSTART;VALUE=DATE"], firearms["DTEND;VALUE=DATE"]) == ("20261128", "20261213")


def test_one_day_season_ending_dec_31_rolls_into_the_next_year(events_by_summary):
    muzz = events_by_summary["[HIGH] Muzzleloader (proposed)"]
    assert (muzz["DTSTART;VALUE=DATE"], muzz["DTEND;VALUE=DATE"]) == ("20271231", "20280101")


def test_season_description_matches_its_level(events_by_summary):
    assert events_by_summary["[CAUTION] Deer\\, archery"]["DESCRIPTION"].startswith("Bowhunters or turkey hunters")
    assert events_by_summary["[HIGH] Muzzleloader (proposed)"]["DESCRIPTION"].startswith("Muzzleloader deer season.")
    assert events_by_summary["[AVOID] Deer firearms"]["DESCRIPTION"].startswith("Firearms deer season\\, the riskiest")


def test_every_season_description_names_the_sunday_wma_exceptions(events):
    for e in events:
        if "-season-" in e["UID"]:
            assert "Indian Springs\\, Prather's Neck and Sideling Hill WMAs" in e["DESCRIPTION"]


def test_only_proposed_seasons_get_the_proposal_warning(events_by_summary):
    warning = "Dates are DNR proposals\\; confirm before relying on them."
    assert events_by_summary["[HIGH] Muzzleloader (proposed)"]["DESCRIPTION"].endswith(warning)
    assert warning not in events_by_summary["[CAUTION] Deer\\, archery"]["DESCRIPTION"]
    assert warning not in events_by_summary["[AVOID] Deer firearms"]["DESCRIPTION"]


# --- build_ics: Frederick Sunday events --------------------------------------

def test_sundays_merge_listed_and_estimated_dates_sorted_without_duplicates(sunday_events):
    assert [e["DTSTART;VALUE=DATE"] for e in sunday_events] == ["20261004", "20261115", "20271003"]
    assert [e["UID"] for e in sunday_events] == [
        "mast-year-sunday-2026-10-04@mast-year",
        "mast-year-sunday-2026-11-15@mast-year",
        "mast-year-sunday-2027-10-03@mast-year",
    ]


def test_sunday_events_last_one_day(sunday_events):
    for e in sunday_events:
        start = dt.datetime.strptime(e["DTSTART;VALUE=DATE"], "%Y%m%d").date()
        end = dt.datetime.strptime(e["DTEND;VALUE=DATE"], "%Y%m%d").date()
        assert end - start == dt.timedelta(days=1)


def test_sunday_summary_is_escaped(sunday_events):
    assert all(e["SUMMARY"] == "Sunday: Frederick public land closed\\; private-land deer hunting allowed"
               for e in sunday_events)


def test_only_sundays_on_or_after_next_season_are_marked_estimated(make_build, sample_data, parse_events):
    sample_data["sundayRules"]["counties"]["Frederick"]["deer"]["B"]["dates"]["2027-08-01"] = "full"
    module, _ = make_build(sample_data)
    notes = {e["DTSTART;VALUE=DATE"]: "Estimated:" in e["DESCRIPTION"]
             for e in parse_events(module.build_ics()) if "-sunday-" in e["UID"]}
    assert notes == {"20261004": False, "20261115": False, "20270801": True, "20271003": True}


def test_estimated_dates_are_optional(make_build, sample_data, parse_events):
    del sample_data["sundayRules"]["counties"]["Frederick"]["deer"]["B"]["estimated"]
    module, _ = make_build(sample_data)
    sundays = [e for e in parse_events(module.build_ics()) if "-sunday-" in e["UID"]]
    assert [e["DTSTART;VALUE=DATE"] for e in sundays] == ["20261004", "20261115"]


# --- fill: shared placeholders -----------------------------------------------

def test_fill_html_escapes_name_and_home_link(build):
    page = build.fill("__NAME__|__SLUG__|__HOME_URL__|__HOME_LABEL__")
    assert page == "Mast &amp; Year|mast-year|https://example.org/?a=1&amp;b=2|&lt;Home&gt;"


def test_fill_builds_a_mailto_with_a_url_encoded_subject(build):
    assert build.fill("__MAILTO__") == "mailto:me@example.org?subject=Mast%20%26%20Year%20feedback%20%28v0.1.0%29&amp;body=Mast%20%26%20Year%20version%3A%20v0.1.0%0A%0A"


@pytest.mark.parametrize("iso, shown", [("2026-03-07", "Mar 7, 2026"), ("2026-12-25", "Dec 25, 2026")])
def test_fill_formats_the_verified_date_without_a_leading_zero(make_build, sample_data, iso, shown):
    sample_data["meta"]["verified"] = iso
    module, _ = make_build(sample_data)
    assert module.fill("__VERIFIED__") == shown


def test_fill_replaces_every_occurrence(build):
    assert build.fill("__SLUG__ and __SLUG__") == "mast-year and mast-year"


def test_fill_leaves_page_specific_placeholders_for_main(build):
    assert build.fill("__ICS__ __DATA__ __SOURCES__") == "__ICS__ __DATA__ __SOURCES__"


def test_fill_defaults_when_optional_meta_is_missing(make_build, sample_data):
    for key in ("homeUrl", "homeLabel", "feedbackEmail"):
        del sample_data["meta"][key]
    module, _ = make_build(sample_data)
    assert module.fill("__HOME_URL__|__HOME_LABEL__|__MAILTO__") == \
        "../|Home|mailto:?subject=Mast%20%26%20Year%20feedback%20%28v0.1.0%29&amp;body=Mast%20%26%20Year%20version%3A%20v0.1.0%0A%0A"


# --- main: index.html --------------------------------------------------------

def test_main_writes_outputs_one_folder_above_src(built):
    for name in ("index.html", "about.html", "mast-year-frederick.ics"):
        assert (built / name).is_file()
        assert not (built / "src" / name).exists()


def test_index_gets_the_shared_placeholders(page_fields):
    assert page_fields["NAME"] == "Mast &amp; Year"
    assert page_fields["SLUG"] == "mast-year"
    assert page_fields["HOME_URL"] == "https://example.org/?a=1&amp;b=2"
    assert page_fields["HOME_LABEL"] == "&lt;Home&gt;"
    assert page_fields["MAILTO"] == "mailto:me@example.org?subject=Mast%20%26%20Year%20feedback%20%28v0.1.0%29&amp;body=Mast%20%26%20Year%20version%3A%20v0.1.0%0A%0A"
    assert page_fields["VERIFIED"] == "Mar 7, 2026"


def test_index_embeds_the_data_as_json(page_fields, sample_data, split):
    # app.json's shared values at the top, and each live state's file under "states" with its id.
    app, state = split(sample_data)
    expected = {**{k: v for k, v in app.items() if k != "states"}, "states": [{"id": "testland", **state}]}
    assert json.loads(page_fields["DATA"]) == expected


def test_placeholders_inside_the_data_are_not_replaced(page_fields):
    notes = json.loads(page_fields["DATA"])["states"][0]["places"][0]["notes"]
    assert notes == "Keep __NAME__ and __SLUG__ literal"


def test_index_keeps_non_ascii_data_as_utf8(built):
    text = (built / "index.html").read_text(encoding="utf-8")
    assert "Prather’s Neck WMA" in text
    assert "\\u2019" not in text


def test_index_embeds_the_same_ics_that_was_written_to_disk(built, page_fields):
    on_disk = (built / "mast-year-frederick.ics").read_bytes().decode("utf-8")
    assert json.loads(page_fields["ICS"]) == on_disk


# --- main: .ics file ---------------------------------------------------------

def test_ics_file_keeps_crlf_line_endings(built):
    raw = (built / "mast-year-frederick.ics").read_bytes()
    assert b"\r\r\n" not in raw
    assert re.search(rb"(?<!\r)\n", raw) is None
    assert raw.endswith(b"END:VCALENDAR\r\n")


def test_ics_file_name_follows_the_slug(make_build, sample_data):
    sample_data["meta"]["slug"] = "acorn"
    module, project = make_build(sample_data)
    module.main()
    assert (project / "acorn-frederick.ics").is_file()
    assert not (project / "mast-year-frederick.ics").exists()


def test_main_reports_the_event_count(build, capsys):
    build.main()
    assert "(6 events)" in capsys.readouterr().out


# --- main: about.html --------------------------------------------------------

def test_about_lists_sources_in_order_with_escaped_titles_and_urls(built):
    about = (built / "about.html").read_text(encoding="utf-8")
    links = re.findall(r'<li><a href="([^"]*)"[^>]*>([^<]*)<span', about)
    assert links == [
        ("https://dnr.example/cal.pdf?a=1&amp;b=2", "DNR calendar &lt;PDF&gt;"),
        ("https://two.example/", "Second source"),
    ]


def test_about_source_links_open_safely_in_a_new_tab(built):
    about = (built / "about.html").read_text(encoding="utf-8")
    items = re.findall(r"<li>.*?</li>", about)
    assert len(items) == 2
    for item in items:
        assert 'target="_blank"' in item
        assert 'rel="noopener noreferrer"' in item
        assert "(opens in a new tab)" in item


def test_about_gets_the_shared_placeholders(built):
    about = (built / "about.html").read_text(encoding="utf-8")
    assert "NAME=Mast &amp; Year\n" in about
    assert "MAILTO=mailto:me@example.org?subject=Mast%20%26%20Year%20feedback%20%28v0.1.0%29&amp;body=Mast%20%26%20Year%20version%3A%20v0.1.0%0A%0A\n" in about
    assert "VERIFIED=Mar 7, 2026\n" in about
    assert not any(p in about for p in PLACEHOLDERS)


def test_about_is_built_from_about_template_not_an_old_about_html(make_build, sample_data):
    module, project = make_build(sample_data)
    (project / "src" / "about.html").write_text("STALE COPY", encoding="utf-8")
    module.main()
    assert "STALE COPY" not in (project / "about.html").read_text(encoding="utf-8")


def test_main_does_not_modify_the_source_files(make_build, sample_data):
    module, project = make_build(sample_data)
    src = project / "src"
    before = {p: p.read_bytes() for p in src.rglob("*") if p.is_file()}
    module.main()
    after = {p: p.read_bytes() for p in src.rglob("*") if p.is_file()}
    assert after == before


# --- test real data/<state>.json and templates ----------------------------------------

def test_real_seasons_are_well_formed(real_build):
    module, _ = real_build
    for start, end, level, label, proposed, scope, category in module.data["seasons"]:
        assert module.day(start) <= module.day(end), label
        assert level in (0, 1, 2, 3, 4), label
        assert scope in ("A", "B", "AB"), label
        assert isinstance(proposed, bool), label
        assert category in ("deer", "turkey", "small", "none"), label


def test_real_sunday_dates_are_sundays_in_every_county(real_data):
    for county, c in real_data["sundayRules"]["counties"].items():
        for region, g in c["deer"].items():
            for d in {**g["dates"], **g.get("estimated", {})}:
                assert dt.date.fromisoformat(d).weekday() == 6, f"{county} {region} {d}"


def test_real_listed_sundays_come_before_estimated_ones(real_data):
    nxt = real_data["sundayRules"]["nextSeason"]
    for county, c in real_data["sundayRules"]["counties"].items():
        for region, g in c["deer"].items():
            assert all(d < nxt for d in g["dates"]), f"{county} {region}"
            assert all(d >= nxt for d in g.get("estimated", {})), f"{county} {region}"


def test_real_sunday_rules_cover_every_county(real_data, jurisdictions):
    assert set(real_data["sundayRules"]["counties"]) == jurisdictions


def test_real_sunday_hour_codes_are_ones_the_page_can_show(sunday_hour_codes, template_table):
    # "full" needs no wording; every other code needs an entry in the county strip's HOURS_TEXT table,
    # or the page would drop the hours. (Place statuses turn "pub*" codes into these via landHours.)
    known = template_table("HOURS_TEXT")
    for where, code in sunday_hour_codes:
        assert code == "full" or code in known, f"{where}: {code}"


def test_real_sunday_lands_are_ones_the_page_can_show(real_data, template_table):
    known = template_table("LANDS")
    for county, c in real_data["sundayRules"]["counties"].items():
        lands = [g["lands"] for g in c["deer"].values()] + [c[k] for k in ("turkey", "small") if c[k]]
        for value in lands:
            assert value in known, f"{county}: {value}"


def test_real_places_use_known_counties_and_regions(real_data, jurisdictions):
    for p in real_data["places"]:
        counties = p["county"].split("/")
        assert set(counties) <= jurisdictions, p["id"]
        assert p["region"] in ("A", "B"), p["id"]
        if p["region"] == "A":  # Deer Region A is only in Garrett, Allegany and western Washington
            assert set(counties) & {"Garrett", "Allegany", "Washington"}, p["id"]


def test_real_places_have_the_fields_the_page_reads(real_data, real_template):
    ids = [p["id"] for p in real_data["places"]]
    assert len(ids) == len(set(ids))
    for p in real_data["places"]:
        for key in ("id", "name", "manager", "county", "region", "kind", "summary"):
            assert isinstance(p.get(key), str) and p[key], f"{p['id']}: {key}"
        assert isinstance(p["notes"], list) and isinstance(p["aliases"], list), p["id"]
        assert all(len(l) == 2 and l[1].startswith("https://") for l in p["links"]), p["id"]
        assert p["kind"] in ("hunted", "none", "unknown"), p["id"]
        if p["kind"] == "hunted":
            assert p.get("sunday") in ("closed", "designated"), p["id"]
        if p.get("weapons") is not None:
            assert f'place.weapons === "{p["weapons"]}"' in real_template, f"{p['id']}: the template doesn't handle weapons {p['weapons']}"


def test_real_unverified_places_are_exactly_the_unknown_ones(real_data):
    for p in real_data["places"]:
        assert (p["kind"] == "unknown") == (p["check"]["status"] == "unverified"), p["id"]


def test_real_sunday_designated_places_are_in_counties_with_designated_land(real_data):
    rules = real_data["sundayRules"]["counties"]
    for p in real_data["places"]:
        if p.get("sunday") != "designated":
            continue
        ok = any(rules[c]["deer"].get(p["region"], {}).get("lands") == "private+designated"
                 or "private+designated" in (rules[c]["turkey"], rules[c]["small"])
                 for c in p["county"].split("/"))
        assert ok, f"{p['id']} is Sunday-designated, but none of {p['county']} opens public land on Sundays"


def test_real_trail_sections_are_places(real_data):
    ids = {p["id"] for p in real_data["places"]}
    for t in real_data["trails"]:
        assert t["sections"] and set(t["sections"]) <= ids, t["id"]


def test_real_build_has_no_frederick_only_wording(real_build):
    module, project = real_build
    module.main()
    for name in ("index.html", "about.html"):
        text = (project / name).read_text(encoding="utf-8")
        assert "Frederick &amp; Washington Counties" not in text, name
        assert "near Frederick" not in text, name


def test_real_sources_are_title_url_pairs(real_build):
    module, _ = real_build
    for title, url in module.data["sources"]:
        assert title.strip(), url
        assert url.startswith("https://"), url


def test_real_ics_is_valid(real_build, parse_events):
    module, _ = real_build
    ics = module.build_ics()
    assert all(len(l.encode("utf-8")) <= 75 for l in ics.split("\r\n"))
    evs = parse_events(ics)
    assert evs
    for e in evs:
        assert e["DTEND;VALUE=DATE"] > e["DTSTART;VALUE=DATE"], e["UID"]
    assert len({e["UID"] for e in evs}) == len(evs)


def test_real_build_leaves_no_placeholders(real_build):
    module, project = real_build
    module.main()
    for name in ("index.html", "about.html"):
        text = (project / name).read_text(encoding="utf-8")
        assert not [p for p in PLACEHOLDERS if p in text], name
