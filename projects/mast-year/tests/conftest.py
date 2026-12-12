"""Fixtures for the build.py tests.

build.py reads src/data/ and sets SRC/OUT when it is imported, so each test
gets its own copy of build.py inside a temporary project folder:

    <tmp>/src/build.py, template.html, about-template.html
    <tmp>/src/data/app.json, <state>.json
    <tmp>/                 <- main() writes index.html, about.html, .ics here

That keeps the tests from ever writing into the real project folder.
"""
import copy
import importlib.util
import itertools
import json
import pathlib
import re
import shutil

import pytest

REAL_SRC = pathlib.Path(__file__).resolve().parent.parent / "src"
REAL_DATA = REAL_SRC / "data"
# Every state file in src/data, live or not, so a state is checked before it goes live.
REAL_STATES = sorted(p.stem for p in REAL_DATA.glob("*.json") if p.stem != "app")
_module_ids = itertools.count()

# The sample project's meta values that belong in app.json; the rest go in the state's file.
SAMPLE_APP_META = ("name", "slug", "version", "homeUrl", "homeLabel", "feedbackEmail")
SAMPLE_STATE = "testland"
SAMPLE_DATA = {
    "meta": {
        # "&" and "<" check HTML escaping and URL encoding.
        "name": "Mast & Year",
        "slug": "mast-year",
        "region": "Test region",
        "verified": "2026-03-07",
        "homeUrl": "https://example.org/?a=1&b=2",
        "homeLabel": "<Home>",
        "feedbackEmail": "me@example.org",
        "version": "v0.1.0",
    },
    "levels": [{"name": "Clear", "verdict": "No hunting"}],
    "seasons": [
        # [start, end, level, label, proposed, scope, sundayCategory]
        ["2026-09-01", "2026-09-30", 1, "Squirrel", False, "AB", "small"],      # 0: level 1, skipped
        ["2026-09-11", "2027-01-31", 2, "Deer, archery", False, "AB", "deer"],  # 1: kept; comma in label
        ["2026-10-01", "2026-10-10", 4, "Deer firearms (A)", False, "A", "deer"],  # 2: Region A only, skipped
        ["2026-11-28", "2026-12-12", 4, "Deer firearms", False, "B", "deer"],   # 3: kept
        ["2027-12-31", "2027-12-31", 3, "Muzzleloader", True, "AB", "deer"],    # 4: kept; proposed; ends on Dec 31
        ["2026-10-17", "2026-10-23", 0, "Nothing", False, "AB", "none"],        # 5: level 0, skipped
    ],
    "sundayRules": {
        "nextSeason": "2027-08-01",
        "counties": {
            "Frederick": {
                "deer": {
                    "B": {
                        "lands": "private",
                        # Out of order on purpose; 2026-11-15 is in both dicts.
                        "dates": {"2026-11-15": "full", "2026-10-04": "full"},
                        "estimated": {"2027-10-03": "full", "2026-11-15": "full"},
                    }
                }
            }
        },
    },
    "places": [
        # Non-ASCII text, and a value that looks like a placeholder.
        {"id": "pn", "name": "Prather’s Neck WMA", "notes": "Keep __NAME__ and __SLUG__ literal"},
    ],
    "sources": [
        ["DNR calendar <PDF>", "https://dnr.example/cal.pdf?a=1&b=2"],
        ["Second source", "https://two.example/"],
    ],
}

# One placeholder per line, so the tests can pull each value back out.
SAMPLE_TEMPLATE = (
    "NAME=__NAME__\n"
    "SLUG=__SLUG__\n"
    "HOME_URL=__HOME_URL__\n"
    "HOME_LABEL=__HOME_LABEL__\n"
    "MAILTO=__MAILTO__\n"
    "VERIFIED=__VERIFIED__\n"
    "ICS=__ICS__\n"
    "DATA=__DATA__\n"
)

SAMPLE_ABOUT = (
    "NAME=__NAME__\n"
    "MAILTO=__MAILTO__\n"
    "VERIFIED=__VERIFIED__\n"
    "<ul>\n__SOURCES__\n</ul>\n"
)


def split_sample(data):
    """Split sample page data into (app.json, testland.json), the way the real files are laid out."""
    app = {"meta": {k: v for k, v in data["meta"].items() if k in SAMPLE_APP_META}, "states": [SAMPLE_STATE]}
    if "levels" in data:
        app["levels"] = data["levels"]
    state = {k: v for k, v in data.items() if k != "levels"}
    state["meta"] = {k: v for k, v in data["meta"].items() if k not in SAMPLE_APP_META}
    return app, state


def _load(project):
    """Import project/src/build.py as a fresh module."""
    path = project / "src" / "build.py"
    spec = importlib.util.spec_from_file_location(f"mast_build_{next(_module_ids)}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def sample_data():
    """A fresh copy of SAMPLE_DATA (the page data build.py should produce) that a test can change."""
    return copy.deepcopy(SAMPLE_DATA)


@pytest.fixture
def split():
    """split_sample, for tests that change app.json or the state's file directly."""
    return split_sample


@pytest.fixture
def make_build(tmp_path):
    """Factory: write a project into tmp_path and import its build.py.

    make_build(data, template=..., about=..., files=...) -> (module, project_dir)
    data is split into data/app.json and data/testland.json; files ({name: json}) then adds or
    replaces files in data/.
    """
    def factory(data, template=SAMPLE_TEMPLATE, about=SAMPLE_ABOUT, files=None):
        src = tmp_path / "src"
        (src / "data").mkdir(parents=True, exist_ok=True)
        shutil.copy(REAL_SRC / "build.py", src / "build.py")
        app, state = split_sample(data)
        for name, content in {"app.json": app, f"{SAMPLE_STATE}.json": state, **(files or {})}.items():
            (src / "data" / name).write_text(json.dumps(content, ensure_ascii=False), encoding="utf-8")
        (src / "template.html").write_text(template, encoding="utf-8")
        (src / "about-template.html").write_text(about, encoding="utf-8")
        return _load(tmp_path), tmp_path
    return factory


@pytest.fixture
def build(make_build, sample_data):
    """build.py loaded with SAMPLE_DATA and the sample templates."""
    module, _ = make_build(sample_data)
    return module


@pytest.fixture
def built(make_build, sample_data):
    """Run main() on the sample project; returns the project folder."""
    module, project = make_build(sample_data)
    module.main()
    return project


@pytest.fixture
def page_fields(built):
    """index.html from the sample template, as {placeholder name: value}."""
    text = (built / "index.html").read_text(encoding="utf-8")
    return dict(line.split("=", 1) for line in text.splitlines())


@pytest.fixture
def real_build(tmp_path):
    """build.py loaded with the project's real data/ and templates (copied, not touched)."""
    src = tmp_path / "src"
    src.mkdir()
    for name in ("build.py", "template.html", "about-template.html"):
        shutil.copy(REAL_SRC / name, src / name)
    shutil.copytree(REAL_DATA, src / "data")
    return _load(tmp_path), tmp_path


@pytest.fixture(scope="session")
def real_app():
    """The project's real data/app.json, parsed (read-only)."""
    return json.loads((REAL_DATA / "app.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def real_states():
    """Every real state file, parsed: {state: data}."""
    return {s: json.loads((REAL_DATA / f"{s}.json").read_text(encoding="utf-8")) for s in REAL_STATES}


@pytest.fixture(scope="session", params=REAL_STATES)
def real_data(request, real_states):
    """One real state file, parsed (read-only). Tests that use it run once per state."""
    return real_states[request.param]


@pytest.fixture(scope="session")
def real_template():
    """The project's real template.html, as text: tests use it to check the data only uses codes the page knows."""
    return (REAL_SRC / "template.html").read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def template_table(real_template):
    """The keys of a `const NAME = { ... };` lookup table in the template's script, e.g. HOURS_TEXT or LANDS."""
    def keys(name):
        m = re.search(r"const " + name + r" = \{(.*?)\};", real_template, re.S)
        assert m, f"{name} not found in template.html"
        return set(re.findall(r'"([^"]+)":', m.group(1)))
    return keys


@pytest.fixture(scope="session")
def jurisdictions(real_data):
    """Every county name in the state's area picker (for Maryland, 23 counties and Baltimore City)."""
    return {c for r in real_data["areas"]["regions"] for c in r["counties"]}


@pytest.fixture(scope="session")
def sunday_hour_codes(real_data):
    """Every Sunday hours code used anywhere in sundayRules, with where it came from."""
    out = []
    for county, c in real_data["sundayRules"]["counties"].items():
        for region, g in c["deer"].items():
            for d, h in {**g["dates"], **g.get("estimated", {})}.items():
                out.append((f"{county} deer {region} {d}", h))
        for cat in ("turkey", "small"):
            if f"{cat}Hours" in c:
                out.append((f"{county} {cat}", c[f"{cat}Hours"]))
    return out


@pytest.fixture
def unfold():
    """Undo iCalendar line folding (RFC 5545 3.1)."""
    return lambda text: text.replace("\r\n ", "")


@pytest.fixture
def parse_events(unfold):
    """Parse an .ics string into a list of {property: value} dicts, one per VEVENT.

    Keys keep their parameters, e.g. "DTSTART;VALUE=DATE".
    """
    def parse(ics):
        events, current = [], None
        for line in unfold(ics).split("\r\n"):
            if line == "BEGIN:VEVENT":
                current = {}
            elif line == "END:VEVENT":
                events.append(current)
                current = None
            elif current is not None:
                key, value = line.split(":", 1)
                current[key] = value
        return events
    return parse


@pytest.fixture
def events(build, parse_events):
    """The sample project's VEVENTs."""
    return parse_events(build.build_ics())


@pytest.fixture
def events_by_summary(events):
    return {e["SUMMARY"]: e for e in events}


@pytest.fixture
def sunday_events(events):
    return [e for e in events if e["UID"].startswith("mast-year-sunday-")]
