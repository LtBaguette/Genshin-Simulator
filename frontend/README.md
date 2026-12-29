# Website
Shows the simulator's results: teams, weapons, artifact sets and builds, with filters and comparisons.

Open `index.html` in a browser. There is nothing to install or build, and any static host can serve this folder.

| File | What it is |
|---|---|
| `index.html` | the page and the About text |
| `style.css` | the looks, with light and dark colors |
| `app.js` | tabs, filters, charts and tables |
| `results.js` | every result, build and rotation. The top of the file explains the fields |
| `tests/` | opens the page in a browser and checks every control |

Run the checks with `python frontend/tests/test.py`. They need Chrome, Chromium or Firefox.
