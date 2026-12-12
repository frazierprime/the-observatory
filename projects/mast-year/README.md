# Mast Year

When is hunting allowed where you hike? (The name: a *mast year* is a fall with a heavy acorn crop. It shapes where deer go, and so where hunters go.) Mast Year gives hunting-season status by day for trails and parks. 
Search a trail or park, and you get its own calendar, or the specific dates you plan to hike.

> **Unofficial.** Statuses describe whether hunting is *permitted* at a place on a date, according to Maryland DNR and National Park Service rules. They don't promise anyone's safety. Always confirm with the official sources listed on the page.

## Folder layout

```
mast-year/
├── index.html                 ← generated page (commit this)
├── reference.html             ← hand-written hunting-rules reference page, linked from index.html (not generated)
├── mast-year-frederick.ics   ← generated region calendar feed (commit this)
├── .gitattributes             ← keeps the .ics file's CRLF line endings intact
├── README.md
├── portfolio-snippet.html     ← optional card for the-observatory's index.html (not loaded by the app)
└── src/
    ├── data/              ← ALL dates, places, trails, aliases and Sunday rules live here
        ├── app.json    ← Common application settings like colors, version, etc.
        └── <name_of_state>.json               ← state-specific json files.
    ├── template.html          ← page markup, styles and logic, with __PLACEHOLDERS__
    └── build.py               ← writes index.html and the .ics file from the two files above
```

## Build

Requires Python 3.13+ and nothing else.

```bash
python3 src/build.py
```

Run it after any edit to `src/data/*.json` or `src/template.html`, then commit `index.html` and the `.ics` file along with your source changes. `index.html` and the `.ics` file are always generated from the same data, so they can't disagree.

## Add it to the-observatory (GitHub Pages)

1. Copy this whole `mast-year/` folder into the repo, for example as `projects/mast-year/`.
2. Optionally paste the card from `portfolio-snippet.html` into the repo's top-level `index.html`.
3. After Pages deploys, the URLs will be:
   - App: `https://frazierprime.github.io/the-observatory/projects/mast-year/`
   - Calendar feed (subscribe in Google, Apple or Outlook): `https://frazierprime.github.io/the-observatory/projects/mast-year/mast-year-frederick.ics`
     (Apple Calendar also accepts `webcal://` in place of `https://`.)
   - Deep links: append `#catoctin-trail`, `#at-maryland`, `#watershed`, `#cunningham`, `#catoctin-np` and so on (any `id` from `data/<state>.json`).

The "← the-observatory" link in the app's header points to `../../`, which is correct for `projects/mast-year/`. If you put the folder somewhere else, change `meta.homeUrl` in `data.json` and rebuild.

## Check it before you commit

Serve the repo locally so the paths behave like GitHub Pages:

```bash
cd the-observatory && python3 -m http.server 8000
# open http://localhost:8000/projects/mast-year/
```

Things worth checking:
- Today's status for the Catoctin Trail matches the DNR calendar. For example, Nov 28–Dec 12, 2026 should be "Avoid" Mon–Sat and "Sunday: closed" on Sundays.
- Search "Annapolis Rock" → South Mountain; "towpath" → C&O Canal; nonsense → the "no match" message.
- Specific dates → "This weekend" shows a table and the best days.
- "Download this calendar (.ics)" saves a file that imports into your calendar app.
- The header link returns to the portfolio home page.

## Maintaining the data (`src/data/`)

The data is split into one shared file and one file per state. A value lives in exactly one of them: if a key appears in both `app.json` and a state file, the build stops and names it.

### `src/data/app.json`: shared by every state

| Key | What it holds |
|---|---|
| `meta` | App name, URL slug, version (`vMAJOR.MINOR.PATCH`, the only place it lives), home link and label, feedback email |
| `levels` | The five status levels, 0 Clear to 4 Avoid, each with a name and a one-line verdict |
| `states` | The live states, by file name (`["maryland"]`). Only these are built; other state files in the folder are still checked by the tests |

### `src/data/<state>.json`: one state (for example `maryland.json`)

| Key | What it holds |
|---|---|
| `meta` | Region name, season label, verification date, map point used for sunrise/sunset |
| `areas` | The area picker's regions, each with its list of counties |
| `seasons` | `[start, end, level, label, proposed, scope, category]`. Level runs 0 (none) to 4 (firearms deer). Scope is the deer region: `"AB"` (both), `"A"` or `"B"`. Category is `deer`, `turkey`, `small` or `none`. **Append new rows only**: calendar event ids use the row number |
| `sundayRules` | Per county: which lands allow Sunday deer hunting, on which dates and hours, by deer region (`dates`, plus `estimated` for next season), and which lands allow Sunday turkey and small game |
| `places` | Each park or area: `id` (unique across all states), name, manager, county, deer region, `kind` (`hunted` / `none` / `unknown`), `sunday` (`closed` / `designated`), optional `weapons` limit (`archery` / `deer` / `waterfowl`), summary, notes, official links, search `aliases`, and `check` (verified or not, what, source, date) |
| `trails` | A route as an ordered list of place `id`s (its `sections`). The trail's daily status is its worst section's |
| `sources` | `[title, url]` pairs listed on the About page |

**Each year:** DNR publishes regulations on a two-year cycle, with dates for the next season usually out by late summer. Replace the season rows, mark confirmed rows `"proposed": false` (the 5th field), update `frederickPrivateSundays` from DNR's Sunday table, bump `meta.verified`, and rebuild.

**To add a trail:** add any missing parks to `places`, then add a `trails` entry listing the place ids it passes through, in order, plus a few search aliases.

**To collect feedback:** set `FEEDBACK_URL` near the top of the `<script>` in `src/template.html` (a Google Form link works well), then rebuild.

## Versions and rollback

The version number is `meta.version` in `src/data/app.json`. 
It shows in the footer of the app and the About page, and in the subject and first line of "Report a problem" emails.

**Releasing a version** (from the-observatory root):

1. Bump `meta.version` in `src/data/app.json`
2. Build the app: `python3 projects/mast-year/src/build.py`
3. Run the tests: `uv run pytest` 
4. Commit on a branch and merge to main. Then tag the merged commit on main:
   ```bash
   git checkout main;git fetch;git pull
   git tag mast-year-vX.Y.Z
   git push origin mast-year-vX.Y.Z
   ```

**Seeing what changed:**

```bash
git tag -l 'mast-year-v*'                                     # all versions
git log --oneline -- projects/mast-year                       # commits touching the app
git log --oneline mast-year-v0.1.0..mast-year-v0.2.0 -- projects/mast-year   # what went in between v0.1.0 and v0.2.0
git diff mast-year-v0.1.0 -- projects/mast-year               # everything since v0.1.0
```

## Known limits

- Frederick County's Sunday dates are inferred from DNR's 2026–27 Sunday table (15 open Sundays = every deer-season Sunday from Oct 4 to Jan 10). 2027–28 Sundays assume the same pattern. A 2026 state law (Ch. 421) lets DNR change Sunday rules by regulation.
- All 2027–28 dates come from DNR's *proposed* schedule and are marked with a dot on the calendar.
- Trails are mapped to whole parks, not GPS routes.
- National Park Service deer-reduction closures are announced separately. The app links each park's alerts page instead of predicting them.
- Sugarloaf Mountain's hunting policy is unverified.

## Sources

Listed on the page itself: the MD DNR 2026–27 hunting calendar, the DNR 2026–2028 regulation proposals, the Sunday deer-hunting table, the Maryland Park Service hunting program, Maryland 2026 Ch. 421 (HB 1063), and DNR's 2026–27 migratory bird seasons.
