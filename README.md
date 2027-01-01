# ReelSignal
**Measure short-form content with comparable snapshots, not vanity metrics.**

ReelSignal is a local, dependency-free Python toolkit with a browser Studio for creators who collect Reels, Shorts or other short-video metrics over time. Give it your CSV/JSON snapshots; it creates an interactive, single-file HTML dashboard, selected-post CSV, complete observation history CSV and structured JSON. No account login, cloud processing, telemetry, browser extension or paid API.

**Status:** v0.2.0, early release. The included demo is entirely fictional. Platform exports vary, so normalize your exports manually or map headers. This project is not affiliated with any platform.

## Why this exists

A two-day-old clip and a two-hour-old clip are not apples-to-apples. ReelSignal can compare each post at a fixed age (for example 24 ± 2 hours), preserve unknown metrics, keep repeat snapshots separate, split metrics by platform, and make the distinction between *measured pace* and *conditional scenario* visible. A popular video is not necessarily good at converting reach into attributed follows.

| Use case | ReelSignal |
|---|---|
| Which post converts viewers into followers? | Follows per 1,000 reached **and** per 1,000 views, separately |
| Which hook keeps people? | Reported skip/completion; average watch/duration ratio, explicitly not completion |
| Is the next episode getting traction? | Rate from actual cumulative counter changes and elapsed hours |
| Will the rate persist? | Slow/base/fast **descriptive** scenarios from observed recent intervals, no promise |
| Did the new structure outperform the old one? | Platform-stratified variant medians, coverage, age window and relative/absolute deltas |
| Is the data trustworthy? | Strict input checks, visible exclusions, missing values kept unknown, dedup and correction warnings |
| Which content format or hook worked best in my sample? | Stable creator labels, same-platform segmented medians and valid-post counts |
| How did a fixed cohort evolve over time? | Measured checkpoint trajectories with identical posts and known metric values at every listed age |
| Where did a counter change? | Complete chronological observation history with adjacent increments and correction flags |
| Can I open reports on another computer? | Standalone HTML with no external assets, searchable/filterable/sortable charts and tables |

## Quick start

Python 3.10+; no runtime dependencies. Clone/download the source, then:

```bash
python -m pip install .
reelsignal doctor
reelsignal demo --out demo-output
```

Open `demo-output/report.html` in your browser. The demo has 8 fictional posts and 48 snapshots across two platforms. No live stats are queried.

You can also run without installation:

```bash
# POSIX / macOS
PYTHONPATH=src python -m reelsignal demo --out demo-output

# Windows PowerShell
$env:PYTHONPATH = "src"
python -m reelsignal demo --out demo-output
```

## Browser Studio (new in 0.2)

```bash
reelsignal studio
# Or print the local URL and open it manually:
reelsignal studio --port 0 --no-open
```

Open the exact address printed by the command (normally `http://127.0.0.1:8765/`).
You can select or drop CSV/JSON files, configure age matching, sample floors and
checkpoint ages, test the synthetic demo, preview the report and download all
four output files. No API credentials, package installs or cloud account are
required at runtime. Start directly from a source download with
`start-studio.sh` (Linux/macOS) or `start-studio.bat` (Windows) if Python 3.10+
is already installed.

Studio binds **only** to IPv4 loopback; there is no remote bind option.
The local HTTP endpoint accepts only the exact Host, same-origin POSTs and a
per-process token. It processes files in memory, does not upload to external
services, and does not keep application-level file or report history. Use the
session Clear button, close the browser tab and stop Studio with Ctrl+C when
finished. The preview is sandboxed; if a browser restricts the preview,
download and open the standalone HTML. This is a local single-user tool, not a
public server or remotely authenticated service. See [SECURITY.md](SECURITY.md).

Studio limits are 16 files, 4 MiB total UTF-8 input, 5,000 input rows, 1,000
distinct posts and up to 32 MiB JSON response; CLI supports larger files. The
local app does not open arbitrary file paths on the server. A blank canonical
CSV template is available in Studio or via:

```bash
reelsignal template --out observations.csv
```

### Compare posts at the same age

```bash
reelsignal validate examples/snapshots.csv
reelsignal report examples/snapshots.csv --out my-report --age-hours 24 --tolerance-hours 2 --window-hours 30 --forecast-hours 12
```

Input multiple files to combine observations:

```bash
reelsignal report week1.csv week2.csv --out week-report --age-hours 24 --min-reach 500
```

ReelSignal chooses one actual snapshot per `(platform, post_id)`. Nearest observation to target age within tolerance wins; earlier wins ties. No extrapolation or interpolation to the target age. Missing eligible observations are listed in exclusions. Omitting `--age-hours` uses each post's latest snapshot and displays a comparability warning.

### Data format

Minimum required columns: `platform,post_id,published_at,captured_at` and at least one metric. All timestamps include UTC offsets, e.g. `2026-08-02T15:00:00+03:00` or `2026-08-02T12:00:00Z`. Every row describes one cumulative observation of the same post since publication. **Do not import daily increments or rolling-window totals as cumulative snapshots.** Post IDs are scoped to platform; when importing multiple channels with potentially colliding IDs, namespace IDs manually (e.g. `channel-A:42`).

| Column | Meaning |
|---|---|
| `platform` | Stable platform label, e.g. instagram or youtube |
| `post_id` | Stable post identifier (string recommended) |
| `published_at` / `captured_at` | Publication and actual observation date/time |
| `title` | Optional label (can be blank) |
| `views` | Platform's cumulative view count |
| `reach` | Per-post cumulative reached accounts/viewers, only if semantically appropriate |
| `follows` | Cumulative follows/subscribers *attributed to this post* (not account-wide count) |
| `likes,comments,shares,saves` | Individual observed cumulative counters |
| `profile_visits` | Visits attributed to the post if supplied |
| `engaged_views` | Platform-reported engaged views, if available |
| `duration_seconds` | Video duration (seconds, >0) |
| `avg_watch_seconds` | Platform-reported mean watch time in seconds |
| `skip_percent,completion_percent` | Platform-reported values on a 0–100 scale |
| `experiment,variant` | Optional stable manual assignment, both populated or both blank |
| `series,format,hook,cta` | Optional creator metadata labels (not inferred from content) |

Blank cells, `null`, `N/A`, `—` represent unknown. A reported `0` is real zero. Percent fields accept `16.4%` or `16.4`, not fractions. Grouped digits with whitespace are supported (`1 234`, `1 234`). Mixed or ambiguous punctuation is rejected rather than guessed. Use `--decimal-comma` for explicitly comma-decimal inputs, and `--delimiter semicolon` for semicolon-separated exports. CSV UTF-8/BOM, semicolon, tab and comma are supported.

JSON accepts an array or a versioned object:

```json
{
  "schema_version": 1,
  "snapshots": [
    {
      "platform": "instagram",
      "post_id": "fiction-A",
      "published_at": "2026-08-01T10:00:00Z",
      "captured_at": "2026-08-02T10:00:00Z",
      "views": 4000,
      "reach": 3000,
      "follows": 12,
      "duration_seconds": 30,
      "avg_watch_seconds": 18
    }
  ]
}
```

A canonical schema is in [schema.json](schema.json). Export headers are not standardized; a conservative set of English and Russian aliases is supported. For vendor labels, pass a mapping document with canonical fields as keys and exact source header names as values:

```json
{
  "platform": "Network",
  "post_id": "Clip ID",
  "published_at": "Published",
  "captured_at": "Read at",
  "views": "Cumulative play count",
  "follows": "Subscribers attributed to clip"
}
```

```bash
reelsignal normalize vendor.csv --mapping my-mapping.json --out canonical.json
reelsignal report canonical.json --out my-report --age-hours 24
```

Mapping applies across the supplied files; normalize different export formats separately before combining. Unknown columns are ignored, never guessed. Missing required headers and ambiguous aliases are errors. If rows are malformed, validation fails by default; `--skip-invalid` explicitly allows malformed rows to be omitted and listed in notices. Conflicting duplicate snapshots and changes to publication time/assignment are rejected (or later rows skipped when specifically requested). Exact duplicate metrics are ignored, not summed. Stable creator metadata can be
enriched later: if one snapshot has a nonblank `hook`, its other blank
snapshots inherit that label. Creator dimension labels are literal text: blank/null means unlabeled, while e.g. `cta=none` is a real label. Conflicting nonblank labels are rejected;
experiment assignments still must match across snapshots. Text identifiers
and labels are limited to 128 characters (platform), 256 (post ID and labels),
or 4,000 (title), with valid UTF-8 required.

### Capture and experiment workflow

1. Decide the question and one main metric before collecting data, e.g. *does a clear cliffhanger increase follows / 1,000 reached at 24h?*
2. Assign each comparable new clip to `experiment=cliffhanger-v1`, `variant=control` or `variant=cliffhanger`.
3. Capture cumulative observations at fixed ages, e.g. 8/16/24/36/48h, and preserve the time of each observation.
4. Run an age-matched report, and inspect valid n, IQR and age overlap before comparing variant medians. Compare multiple posts, not just one hit.
5. Predeclare sample floor, e.g. `--min-reach 500` for a follow-conversion analysis. Keep the same filters for both variants.

ReelSignal does not perform randomization, viewer-level matching or causal attribution. Differences across posts are observational and may reflect timing, audience composition, duration, subject, recommendation changes or other factors. Variant groups with fewer than three posts carry a pilot-only warning. With exactly two variants, the one named control is chosen as baseline (otherwise lexical first). No significance test or invented success score.

### Segment your actual content choices

Set optional `series`, `format`, `hook`, and `cta` labels on each post:
for example, series=fiction-series-A, format=dialogue, hook=question,
cta=follow-reminder. These are your manual categories, not predictions.

```bash
reelsignal report observations.csv --out hook-report --age-hours 24 --segment-by hook --segment-by cta
```

The report groups only within a platform and chosen age sample. It shows
median, interquartile range and valid n for each label, keeps unlabeled posts
visible, and never compares unrelated networks. All populated dimensions are
reported by default; `--no-segments` disables the tables. Treat differences as
hypotheses for new content, not guaranteed improvements.

### Track the same cohort over time

```bash
reelsignal report observations.csv --out longitudinal --age-hours 24 --tolerance-hours 1 --timeline-hours 8,16,24,48
```

Each checkpoint is an actual nearest observation within tolerance. The
trajectory is a **complete-case** comparison: posts must have distinct
observations at every checkpoint, and a particular metric must be known at
every checkpoint to contribute to that metric's medians. A single observed
snapshot cannot be counted at two checkpoint ages; such ambiguous tracks are
excluded from the complete cohort and flagged. The checkpoint coverage table
shows how many posts had eligible observations before enforcing the complete
cohort, and the actual observed age range of complete posts.

The timeline is independent of the single-age selection, with any requested
sample floors applied at every checkpoint. It reports per-platform
trajectories and experiment/variant subsets. Subset counts are not additive or
independent from all-platform posts. Fixed cohorts limit composition changes
but may select less representative posts with complete records. No
interpolation, causal inference or extrapolation to unobserved ages.

### Calculations

* **Follows per 1,000 reach** = follows ÷ reach × 1,000; **follows per 1,000 views** has a separate denominator. Both are ratios, not unique-person conversion probabilities. Viral loops may change the denominator.
* **Shares/saves/etc. per 1,000 views** = count ÷ views × 1,000. Four interactions means likes + comments + shares + saves and is unknown if any of the four counts is missing.
* **Mean watch %** = average watch seconds ÷ video duration × 100. This can exceed 100% due to repeats and is **not** a completion rate. Completion and skip only come from observed inputs.
* **Cohorts** are platform-stratified. Medians and interpolated quartiles include only posts with a known metric. They are descriptive summaries, not weighted rates. Counts and reach are never summed across snapshots; distinct people's channel-wide reach cannot be derived by summing post reach.
* **Recent pace** uses actual elapsed time between the first and last measured observations within the requested latest window. It computes a time-weighted average of interval rates. Missing recent measurement → unavailable.
* **Pace scenarios** = latest cumulative observed counter + recent rate × forecast horizon. Slow/base/fast use slowest observed, time-weighted average and fastest observed interval rates. Two or more nonnegative intervals are required; a counter decrease or one interval results in no projection. These are sensitivity scenarios, not confidence bounds, probabilities or predictions. A future plateau can occur even if all measured rates were positive.
* **Experiment** deltas are comparison median minus baseline median; percentage is unknown with zero baseline. Cohort signal tags compare three selected measures to the same-platform observed median (at least three valid posts); not an external benchmark or platform algorithm claim.

For cross-platform interpretation, consult the platform's definitions. For example, [YouTube's official Shorts metrics guide](https://support.google.com/youtube/answer/12220281) distinguishes views, engaged views and average view duration. Do not equate fields if their underlying attribution window/denominator differs.

### Outputs

- `report.html`: standalone responsive dashboard, top-five bars, searchable/sortable post comparison, growth scenarios, experiments, data notes.
- `report.json`: machine-readable report with per-post selected and latest timestamps, segments, fixed-cohort checkpoint medians, all valid observations, exclusions and assumptions.
- `posts.csv`: one row per selected post, derived metrics, latest pace and scenario fields.
- `history.csv`: every valid cumulative snapshot, including excluded posts, with elapsed hours since preceding observation, raw adjacent counter deltas, per-hour view/follow deltas, correction flags and selected marker. Missing adjacent counters leave deltas blank. These are not new independent observations.

Formula-like text in CSV is prefixed with an apostrophe to reduce spreadsheet injection risk; JSON preserves identifiers.

Outputs are not uploaded or transmitted. Input content, timestamps, labels and stats remain in generated reports; do not share live reports containing sensitive information without redaction. HTML escapes user data and includes a restrictive content security policy, static inline JavaScript hash and no external network assets. CLI ages and projection horizons are bounded to 100,000 hours. The CLI refuses existing output targets unless `--force`; symbolic links and input-file overwrite are rejected. Each output file writes via a temporary sibling and replace.

### Limitations

This is a local analysis tool, not an automatic scraper, social platform dashboard replacement, virality predictor or viewer-level experimentation service. It cannot reconstruct missing counters, determine audience overlap, derive account-wide follower changes, know if the platform attributes subscriptions accurately, or detect exact future search/recommendation waves. Use actual cumulative observations, verify platform metric definitions and review source data when something changes unexpectedly.

Tested on Python 3.12/Linux, actual local HTTP integration, JavaScript logic harness and offline wheel install; intended Python 3.10+ and Windows/macOS, with CI configuration provided. Studio browser rendering was not verified in the development environment. See [VALIDATION.md](VALIDATION.md).

## Development

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python -m reelsignal demo --out demo-output
node --test tests/dashboard.test.cjs tests/studio.test.cjs
```

[Russian quick start](README.ru.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE).
