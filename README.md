# ReelSignal
**Measure short-form content with comparable snapshots, not vanity metrics.**

ReelSignal is a local, dependency-free Python toolkit for creators who collect Reels, Shorts or other short-video metrics over time. Give it your CSV/JSON snapshots; it creates an interactive, single-file HTML dashboard, spreadsheet-ready CSV and structured JSON. No account login, cloud processing, telemetry, browser extension or paid API.

**Status:** v0.1.0, early release. The included demo is entirely fictional. Platform exports vary, so normalize your exports manually or map headers. This project is not affiliated with any platform.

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

Mapping applies across the supplied files; normalize different export formats separately before combining. Unknown columns are ignored, never guessed. Missing required headers and ambiguous aliases are errors. If rows are malformed, validation fails by default; `--skip-invalid` explicitly allows malformed rows to be omitted and listed in notices. Conflicting duplicate snapshots and changes to publication time/assignment are rejected (or later rows skipped when specifically requested). Exact duplicate snapshots are ignored, not summed.

### Capture and experiment workflow

1. Decide the question and one main metric before collecting data, e.g. *does a clear cliffhanger increase follows / 1,000 reached at 24h?*
2. Assign each comparable new clip to `experiment=cliffhanger-v1`, `variant=control` or `variant=cliffhanger`.
3. Capture cumulative observations at fixed ages, e.g. 8/16/24/36/48h, and preserve the time of each observation.
4. Run an age-matched report, and inspect valid n, IQR and age overlap before comparing variant medians. Compare multiple posts, not just one hit.
5. Predeclare sample floor, e.g. `--min-reach 500` for a follow-conversion analysis. Keep the same filters for both variants.

ReelSignal does not perform randomization, viewer-level matching or causal attribution. Differences across posts are observational and may reflect timing, audience composition, duration, subject, recommendation changes or other factors. Variant groups with fewer than three posts carry a pilot-only warning. With exactly two variants, the one named control is chosen as baseline (otherwise lexical first). No significance test or invented success score.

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
- `report.json`: canonical machine-readable report with per-post selected and latest timestamps, complete metrics, exclusions and assumptions.
- `posts.csv`: one row per selected post, derived metrics, latest pace and scenario fields. Formula-like text in CSV is prefixed with an apostrophe to reduce spreadsheet injection risk; JSON preserves identifiers.

Outputs are not uploaded or transmitted. Input content, timestamps, labels and stats remain in generated reports; do not share live reports containing sensitive information without redaction. HTML escapes user data and includes a restrictive content security policy, static inline JavaScript hash and no external network assets. The CLI refuses existing output targets unless `--force`; symbolic links and input-file overwrite are rejected. Each output file writes via a temporary sibling and replace.

### Limitations

This is a local analysis tool, not an automatic scraper, social platform dashboard replacement, virality predictor or viewer-level experimentation service. It cannot reconstruct missing counters, determine audience overlap, derive account-wide follower changes, know if the platform attributes subscriptions accurately, or detect exact future search/recommendation waves. Use actual cumulative observations, verify platform metric definitions and review source data when something changes unexpectedly.

Tested on Python 3.12/Linux; intended Python 3.10+ and Windows/macOS, with CI configuration provided. See [VALIDATION.md](VALIDATION.md).

## Development

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

[Russian quick start](README.ru.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE).
