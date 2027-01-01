# Validation for v0.2.0

Tested locally with Python 3.12.16 on Linux and Node's dependency-free test
runner. All 71 automated tests passed (62 Python + 9 JavaScript).

- Existing 35 v0.1 regression tests, including strict parsing, timestamp
  matching, denominator safety, duplicate detection, growth corrections,
  experiment medians, CLI and output protection.
- Added 17 longitudinal/parser tests: stable label enrichment and conflicts,
  explicit CTA none vs unlabeled, fixed post/metric cohorts, repeated
  observation exclusion, sample floors, experiment subsets, complete history
  and corrections, UTF-8/JSON numeric handling, escaped labels.
- Added 10 actual loopback HTTP tests: loads Studio/static assets/template,
  runs a fictional report and real fixture uploads, custom mapping and locale,
  security Host/Origin/token/preflight guards, request limit, invalid options
  and paths, visible parse errors.
- Existing report JS harness checks CSP hash, sorting, filtering.
- Added 6 Studio JS harness tests: file input, request serialization,
  result/download/clear, demo isolation, UTF-8 rejection and invalid controls.
  These test client logic with a fake DOM and fetch; **not visual browser tests**.

## End-to-end checks

- CLI `demo`: 8 fictional clips, 48 observations, 2 platform cohorts,
  8 selected post rows and 48 history rows, complete measured trajectories
  at 8/16/24/32/40/48 hours.
- CLI `template` and `report` with explicit hook/CTA segments and checkpoint
  ages 8/24/48. Synthetic Instagram A/B has three complete posts in each
  variant; YouTube is a separate two-post cohort.
- Built and installed the local wheel using no package index/no runtime
  dependencies into an isolated no-pip Python environment. Ran CLI demo,
  then an actual HTTP round trip against Studio from installed code,
  validating packaged JS/CSS and four successful exports.
- Synthetic scale check: 200 posts, 1,000 observations, 200 age-matched
  selections, generated a ~3.08 MB serialized Studio response within the
  configured 32 MiB limit. One local run; not a performance guarantee or a
  claim about external data.

The development environment has no usable Chromium runtime; full browser
rendering, iframe preview behavior across browsers and download dialogs have
not been visually verified. The standalone report HTML is structurally tested,
and the actual backend and client logic are tested separately.

Python 3.10/3.12 and Linux/macOS/Windows CI are configured including the
Node harness; v0.2.0 remote CI has not yet run. The change starts from the
reviewed UTF-8-patched v0.1.0 source. No real user analytics, private media,
account names, credentials or external service calls are included.
