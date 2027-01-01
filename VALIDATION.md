# Validation for v0.1.0

Tested locally with Python 3.12.16 on Linux and Node's dependency-free test runner.

- 35 Python tests: parsing and validation, explicit zero vs missing, strict timezone handling, Russian CSV/decimal comma, custom aliases, exact/conflicting snapshots, age tie/exclusion, denominator safety, loop ratio, weighted pace, insufficient intervals, corrections, separate platforms, experiments, HTML escaping, CSV formula mitigation, output protection, and CLI demo/normalize/report.
- 3 Node tests: CSP hash, numeric sorting with unknowns last, platform/search filtering. These use a small test DOM harness, not a browser.
- Installed a built wheel into an isolated no-pip virtual Python environment using only the local wheel and no index/no dependencies; CLI demo passed.
- A deterministic fixture with 8 fictional clips, 48 observations and 2 platform cohorts produces a 24h matched report. Its recent latest observations include three intervals for the pace scenarios.

The HTML/CSS and client-side logic were checked structurally and with tests. Visual rendering on mobile/desktop browsers was not verified in this environment (Chromium runtime executable unavailable). No real user analytics, private exports, media or credentials are included.

CI configuration covers Python 3.10/3.12 on Linux/macOS/Windows with the JS harness. CI has not yet run remotely, and those other OS versions were not tested locally. No external API tests are required: the project never connects to one.
