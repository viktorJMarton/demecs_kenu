# Calendar incident: 2026-11-29

## Finding

The old calendar integration works with Cally 0.9.2 and fails with Cally 0.10.0 and 0.10.1. This was reproduced in Chrome with the same captured production HTML, the same original `calendar-modal.js`, the same tour data, and a fixed browser date of 2026-11-29. Only the Cally distribution changed between runs.

| Cally | After navigating November -> December | December tours | Return to November |
| --- | --- | --- | --- |
| 0.9.2 | Application state becomes `2026-12` | December 5 and 6 appear | Works |
| 0.10.0 | Calendar shows December, application state stays `2026-11` | Missing | Blocked |
| 0.10.1 | Calendar shows December, application state stays `2026-11` | Missing | Blocked |

The original base template loaded `https://unpkg.com/cally` without a version. The npm registry records these publication times (UTC):

- 0.9.2: 2026-02-05 23:22:24
- 0.10.0: 2026-11-26 13:17:16
- 0.10.1: 2026-11-28 15:51:53

Primary metadata: <https://registry.npmjs.org/cally>. Compared packages: <https://registry.npmjs.org/cally/-/cally-0.9.2.tgz>, <https://registry.npmjs.org/cally/-/cally-0.10.0.tgz>, <https://registry.npmjs.org/cally/-/cally-0.10.1.tgz>.

## Mechanism

The old integration parsed Hungarian month names and the year from calendar DOM text. Starting with 0.10.0, Cally renders its heading using a nested `calendar-heading` custom element. The old traversal does not read that element's shadow root. It therefore falls back to `calendar.value`, which represents the selected date and stays in November when the visitor navigates to December.

The application keeps filtering November tours. Its previous-month guard also believes it is already at the earliest month, so it prevents going back even while December is visible.

This is a reproducible dependency compatibility break. A source deployment is not necessary to trigger it: a fresh browser/CDN retrieval can receive a newer library at the same unversioned URL. Historical browser cache contents and the exact moment a particular visitor first received the new version are not available.

## Migration comparison

The three calendar files are identical between `migration-safe-2026-11-14` (8bad1e1) and the pre-fix Contabo branch `hotfix/contabo-inactive-tours` (0de3838):

- `flaskr/templates/base.html`
- `flaskr/templates/partials/calendar_modal.html`
- `flaskr/static/calendar-modal.js`

The calendar partial has Git blob ID `3de0a5af8583a452fcd25807b9af2c74b88e3ba2` in both snapshots. The November 21 Safari change to that partial removed a body-scroll assignment; it did not change month detection. These facts do not support a migration edit to the month-detection code as the trigger. They do support the reported earlier successful navigation tests: the same integration works with the previous library version.

## Prevention

- Commit 76341ba replaced DOM-text inference with Cally's public `focusedDate`, `pagechange` and `focusday` interfaces.
- The tested Cally 0.10.1 distribution is now served from `flaskr/static/vendor/cally-0.10.1.js`, with its MIT license. A future external release cannot change the production calendar automatically.
- `playwright/test_calendar_navigation.py` renders the real production partial and loads the real production calendar scripts with fixed tours, without a database or external network requests. It checks both navigation directions, the year boundary, empty months, day filtering, and remaining-seat text.
- `.github/workflows/calendar-regression.yml` runs these tests on pushes and pull requests affecting the calendar. The test rejects unexpected external requests, including reintroduction of an external calendar script.
- Deliberate library updates must change the versioned file and base-template reference together and pass this regression suite before deployment.

All three local Chrome tests passed, and production navigation and date selection also passed after deployment. The first GitHub Actions attempt did not start a runner: GitHub reported an account billing lock. See [run 46300047011](https://github.com/viktorJMarton/demecs_kenu/actions/runs/46300047011). The workflow is configured, but automatic GitHub execution requires resolving that account restriction; until then, run the local command below before calendar deployments.

Run locally:

```sh
python -m pip install -r playwright/requirements.txt
python -m playwright install chromium
python playwright/test_calendar_navigation.py
```

On a machine with Chrome already installed, set `PLAYWRIGHT_CHANNEL=chrome` instead of installing Playwright's Chromium.

## Separate image issue

The image failure had a different cause: `admin_content.py` saved original JPEG uploads, while the public template requested `_thumb.webp` derivatives. The card/highlight upload route did not generate those derivatives. The two missing thumbnails were generated on production, and commit 76341ba routes subsequent uploads through the existing image-processing helper. No original photos were lost.

## Deployment cache

The home page uses a filesystem cache with a 300-second lifetime. Restarting Gunicorn alone does not invalidate already rendered HTML. A deployment changing the base template must invalidate the cached home-page entry, then verify the HTML and browser behavior after restart. Otherwise a post-deployment check can temporarily see the previous template.
