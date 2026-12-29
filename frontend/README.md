# Website
**<https://ltbaguette.github.io/Genshin-Simulator/>**

Shows the simulator's results: teams, weapons, artifact sets and builds, with filters and comparisons.

Open `index.html` in a browser to see the results. The "Your artifacts" tab runs the simulator, which browsers don't
allow in a page opened as a file. To use it, run `python frontend/build.py --serve` and open the address it shows.
There is nothing to install.

| File | What it is |
|---|---|
| `index.html` | the page and the About text |
| `style.css` | the looks, with light and dark colors |
| `app.js` | tabs, filters, charts and tables |
| `results.js` | every result, build and rotation. The top of the file explains the fields |
| `worker.js` | runs the simulator in the background for "Your artifacts" |
| `custom.py` | builds the team for "Your artifacts" from `results.js` and `teams/`, and refuses impossible stats |
| `build.py` | packs `gsim/`, `teams/` and `custom.py` into `simulator.zip`, or serves the website on your computer |
| `tests/` | opens the page in a browser and checks every control |

## Your artifacts
Visitors can fill in their own artifacts for Hu Tao. The simulator then runs in their browser with
[Pyodide](https://pyodide.org), so there is no server and their numbers never leave their computer. Pyodide is only
downloaded when someone presses Simulate. Its version and hashes are at the top of `worker.js`.

The page compares with the numbers in `results.js`, so those must match the current simulator. After changing `gsim/`
or `teams/`, run `python frontend/tests/results.py`. It simulates one result of every setup again and lists the ones
that changed. `--all` checks every result.

The slider fills in the substats for a number of useful rolls. It scales the CRIT Rate, CRIT DMG, HP% and EM rolls of
the KQMS build (28 of its 40), and the other substats share what is left. The simulation only gets the totals, the
same as when they are typed.

## Requests, visits and publishing

"What's new" is a list in `index.html`, right above the request box. Add an entry there for everything visitors will
notice: under its date with the newest date first, and move older dates into "Earlier".

The request box opens a GitHub issue with the message filled in, because the website has no server to store it.
Each request gets the `request` label.

Visits are counted with [GoatCounter](https://www.goatcounter.com), without cookies. Opening the page from your own computer isn't counted.

Every change to `main` is published to GitHub Pages once the checks pass (`.github/workflows/website.yml`).
Publishing packs the simulator first. `simulator.zip` is never committed, so it can't get old.
Run the checks with `python frontend/tests/test.py`. They need Chrome, Chromium or Firefox. Without internet they skip
the simulation in the browser.
