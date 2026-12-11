"""Version checks: one number in data/app.json, matched by the built pages and the feedback link.

Reads the committed files, so run `python3 src/build.py` before the tests after changing the version.
Needs no fixtures from conftest.py.
"""
import html
import json
import pathlib
import re
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parent.parent
VERSION = json.loads((ROOT / "src" / "data" / "app.json").read_text(encoding="utf-8"))["meta"]["version"]


def test_version_is_major_minor_patch():
    assert re.fullmatch(r"v\d+\.\d+\.\d+", VERSION), VERSION


def test_built_pages_show_version():
    for name in ("index.html", "about.html"):
        page = (ROOT / name).read_text(encoding="utf-8")
        assert "__VERSION__" not in page, f"{name}: placeholder not filled"
        assert f"{VERSION}" in page, f"{name}: version not shown; rebuild?"


def test_feedback_links_carry_version():
    for name in ("index.html", "about.html"):
        page = (ROOT / name).read_text(encoding="utf-8")
        links = re.findall(r'href="(mailto:[^"]+)"', page)
        assert links, f"{name}: no feedback link"
        for link in links:
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(html.unescape(link)).query)
            assert VERSION in query["subject"][0], f"{name}: subject lacks version"
            assert VERSION in query["body"][0], f"{name}: body lacks version"
