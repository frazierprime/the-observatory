"""Build Mast Year's page and calendar feed from the files in `src/data/`.

Usage (from anywhere):  python3 src/build.py
Reads:
  data/app.json              values shared by every state, and the list of live states
  data/<state>.json          data for a given state (state data is only built if that state is listed in `data/app.json`)
Writes, one folder up from this script:
  index.html                 the page
  about.html                 "How this works" and the sources list
  <slug>-frederick.ics       the region calendar feed

Needs only the Python standard library.
"""
import datetime as dt
import html
import json
import pathlib
import urllib.parse

SRC = pathlib.Path(__file__).resolve().parent
OUT = SRC.parent
DATA_DIR = SRC / "data"
def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_state(app, state):
    """data/<state>.json, with its file name as its "id".

    A value may live in only one of app.json and the state's file, so a key in both stops the build.
    """
    st = read_json(DATA_DIR / f"{state}.json")
    shared = {k: v for k, v in app.items() if k != "states"}
    repeats = sorted(set(shared) & set(st) - {"meta"}) + \
        sorted(set(shared.get("meta", {})) & set(st.get("meta", {})))
    if repeats:
        raise SystemExit(f"data/{state}.json repeats values from data/app.json: {', '.join(repeats)}. "
                         "Keep each value in one file.")
    if "id" in st:
        raise SystemExit(f'data/{state}.json has an "id" key, but a state\'s id is its file name. Remove it.')
    return {"id": state, **st}


APP = read_json(DATA_DIR / "app.json")
# The page gets app.json's shared values plus every live state, in app.json's order.
page_data = {**{k: v for k, v in APP.items() if k != "states"},
             "states": [load_state(APP, state) for state in APP["states"]]}
meta = APP["meta"]
# The first live state (Maryland) feeds the Frederick .ics, the About page's sources and the verified date.
data = page_data["states"][0]
NAME, SLUG, VERSION = meta["name"], meta["slug"], meta["version"]

TAG = {2: "CAUTION", 3: "HIGH", 4: "AVOID"}
WHY = {
    2: "Bowhunters or turkey hunters may be out. Hunted public land is open to hikers: wear blaze orange and stay on trails.",
    3: "Muzzleloader deer season. Expect gunshots. Consider no-hunting parks (Catoctin Mountain Park, Gambrill SP, C&O Canal) Mon-Sat.",
    4: "Firearms deer season, the riskiest days to hike. Avoid hunted public land Mon-Sat; use no-hunting parks, or hike on Sunday away from the Washington County WMAs that allow Sunday hunting.",
}


def esc(s):
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line):
    """Fold iCalendar lines at 75 octets without splitting UTF-8 characters."""
    out, b = [], line.encode("utf-8")
    while len(b) > 75:
        cut = 75
        while (b[cut] & 0xC0) == 0x80:
            cut -= 1
        out.append(b[:cut].decode("utf-8"))
        b = b" " + b[cut:]
    out.append(b.decode("utf-8"))
    return "\r\n".join(out)


def day(s):
    return dt.date.fromisoformat(s)


def build_ics():
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:-//{NAME}//Frederick MD//EN",
        "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        "X-WR-CALNAME:" + esc(f"{NAME} - Frederick hunting seasons"),
        "X-WR-CALDESC:" + esc("Unofficial hiker calendar of Maryland hunting seasons for Frederick & Washington Counties (Region B). Confirm with Maryland DNR."),
        "REFRESH-INTERVAL;VALUE=DURATION:P1D", "X-PUBLISHED-TTL:P1D",
    ]
    for i, (start, end, lvl, label, proj, region, _deer) in enumerate(data["seasons"]):
        if lvl < 2 or region == "A":
            continue
        title = f"[{TAG[lvl]}] {label}" + (" (proposed)" if proj else "")
        desc = WHY[lvl] + " Sundays: no hunting on state park or Frederick County public land; Indian Springs, Prather's Neck and Sideling Hill WMAs are the exceptions."
        if proj:
            desc += " Dates are DNR proposals; confirm before relying on them."
        lines += [
            "BEGIN:VEVENT", f"UID:{SLUG}-season-{i}-{start}@{SLUG}", f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{day(start):%Y%m%d}", f"DTEND;VALUE=DATE:{day(end) + dt.timedelta(days=1):%Y%m%d}",
            "SUMMARY:" + esc(title), "DESCRIPTION:" + esc(desc), "TRANSP:TRANSPARENT", "END:VEVENT",
        ]
    fred = data["sundayRules"]["counties"]["Frederick"]["deer"]["B"]
    for d in sorted({**fred["dates"], **fred.get("estimated", {})}):
        desc = "Frederick County allows Sunday deer hunting on private land only, on DNR's listed Sundays. Wear orange where trails border private land."
        if d >= data["sundayRules"]["nextSeason"]:
            desc += " Estimated: DNR hasn't published 2027-28 Sunday dates."
        lines += [
            "BEGIN:VEVENT", f"UID:{SLUG}-sunday-{d}@{SLUG}", f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{day(d):%Y%m%d}", f"DTEND;VALUE=DATE:{day(d) + dt.timedelta(days=1):%Y%m%d}",
            "SUMMARY:" + esc("Sunday: Frederick public land closed; private-land deer hunting allowed"),
            "DESCRIPTION:" + esc(desc), "TRANSP:TRANSPARENT", "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(l) for l in lines) + "\r\n"


def fill(page):
    """Replace the placeholders shared by index.html and about-template.html."""
    mailto = (f"mailto:{meta.get('feedbackEmail', '')}"
              f"?subject={urllib.parse.quote(f'{NAME} feedback ({VERSION})')}"
              f"&body={urllib.parse.quote(f'{NAME} version: {VERSION}' + chr(10) + chr(10))}")
    verified = day(data["meta"]["verified"])
    for key, val in {
        "__NAME__": html.escape(NAME),
        "__SLUG__": SLUG,
        "__VERSION__": html.escape(VERSION),
        "__HOME_URL__": html.escape(meta.get("homeUrl", "../")),
        "__HOME_LABEL__": html.escape(meta.get("homeLabel", "Home")),
        "__MAILTO__": html.escape(mailto),
        "__VERIFIED__": f"{verified:%b} {verified.day}, {verified.year}",
    }.items():
        page = page.replace(key, val)
    return page


def main():
    ics = build_ics()
    ics_name = f"{SLUG}-frederick.ics"
    (OUT / ics_name).write_text(ics, encoding="utf-8", newline="")
    page = fill((SRC / "template.html").read_text(encoding="utf-8"))
    # Data last, so values inside the data are never treated as placeholders.
    page = page.replace("__ICS__", json.dumps(ics)).replace("__DATA__", json.dumps(page_data, ensure_ascii=False))
    (OUT / "index.html").write_text(page, encoding="utf-8")
    # About page: "How this works" and the sources list from the state's data.
    sources = "\n".join(
        f'      <li><a href="{html.escape(url)}" target="_blank" rel="noopener noreferrer">{html.escape(title)}'
        f'<span style="position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)"> (opens in a new tab)</span></a></li>'
        for title, url in data["sources"])
    about = fill((SRC / "about-template.html").read_text(encoding="utf-8")).replace("__SOURCES__", sources)
    (OUT / "about.html").write_text(about, encoding="utf-8")
    print(f"Built {OUT / 'index.html'}, {OUT / 'about.html'} and {OUT / ics_name} ({ics.count('BEGIN:VEVENT')} events)")


if __name__ == "__main__":
    main()
