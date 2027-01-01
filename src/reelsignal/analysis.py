"""Age-matched, platform-stratified analytics and transparent descriptive scenarios."""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from statistics import median
from typing import Any

from .data import Snapshot, COUNTS, DIMENSIONS

LABELS = {
    "views": "Views", "reach": "Reach (per post)",
    "follows": "Follows attributed to post",
    "follows_per_1k_reach": "Follows / 1k reached",
    "follows_per_1k_views": "Follows / 1k views",
    "shares_per_1k_views": "Shares / 1k views",
    "saves_per_1k_views": "Saves / 1k views",
    "likes_per_1k_views": "Likes / 1k views",
    "comments_per_1k_views": "Comments / 1k views",
    "profile_visits_per_1k_reach": "Profile visits / 1k reached",
    "follows_per_100_profile_visits": "Follows / 100 profile visits (ratio, not a funnel)",
    "interactions_per_1k_views": "Four interactions / 1k views",
    "mean_watch_percent": "Mean watch / duration (%)",
    "avg_watch_seconds": "Mean watch time (s)",
    "skip_percent": "Skip rate (%)",
    "completion_percent": "Reported completion (%)",
    "views_per_hour": "Recent views / hour",
}
KEY_METRICS = ("views", "reach", "follows", "follows_per_1k_reach",
               "follows_per_1k_views", "shares_per_1k_views", "saves_per_1k_views",
               "mean_watch_percent", "skip_percent", "completion_percent")
EXPERIMENT_METRICS = ("views", "follows_per_1k_reach", "follows_per_1k_views", "shares_per_1k_views",
                      "mean_watch_percent", "skip_percent", "completion_percent")
METRICS = tuple(LABELS)


def ratio(num: int | float | None, den: int | float | None, factor: float) -> float | None:
    if num is None or den is None or den <= 0:
        return None
    value = num / den * factor
    return value if math.isfinite(value) else None


def derived(s: Snapshot) -> dict[str, float | int | None]:
    m = s.metrics
    result: dict[str, float | int | None] = dict(m)
    for count in ("follows", "shares", "saves", "likes", "comments"):
        result[count + "_per_1k_views"] = ratio(m[count], m["views"], 1000)
    result["follows_per_1k_reach"] = ratio(m["follows"], m["reach"], 1000)
    result["profile_visits_per_1k_reach"] = ratio(m["profile_visits"], m["reach"], 1000)
    result["follows_per_100_profile_visits"] = ratio(m["follows"], m["profile_visits"], 100)
    interaction_counts = [m[f] for f in ("likes", "comments", "shares", "saves")]
    result["interactions_per_1k_views"] = ratio(sum(interaction_counts) if all(x is not None for x in interaction_counts) else None,
                                                m["views"], 1000)
    result["mean_watch_percent"] = ratio(m["avg_watch_seconds"], m["duration_seconds"], 100)
    return result


def percentile(values: list[float], p: float) -> float:
    v = sorted(values)
    i = (len(v) - 1) * p
    low, high = math.floor(i), math.ceil(i)
    return v[low] + (v[high] - v[low]) * (i-low)


def stat(values: list[float]) -> dict[str, float | int | None]:
    if not values:
        return {"n": 0, "median": None, "p25": None, "p75": None}
    return {"n": len(values), "median": median(values), "p25": percentile(values, .25),
            "p75": percentile(values, .75)}


def growth(history: list[Snapshot], field: str, window_hours: float, forecast_hours: float) -> dict[str, Any]:
    """Only direct cumulative deltas where snapshots exist; no negative correction projections."""
    current = history[-1]
    result: dict[str, Any] = {"rate": None, "interval_count": 0, "observed_hours": None,
                              "forecast_hours": forecast_hours, "current": current.metrics[field],
                              "low": None, "base": None, "high": None, "note": ""}
    if current.metrics[field] is None:
        result["note"] = "Latest snapshot lacks this metric."
        return result
    readings = [s for s in history if s.metrics[field] is not None and
                (current.captured_at - s.captured_at).total_seconds() / 3600 <= window_hours]
    intervals = []
    for a, b in zip(readings, readings[1:]):
        dt = (b.captured_at-a.captured_at).total_seconds() / 3600
        if dt > 0:
            intervals.append((dt, b.metrics[field] - a.metrics[field]))
    if not intervals:
        result["note"] = "Need at least two measured snapshots in the recent window."
        return result
    elapsed = sum(x[0] for x in intervals)
    result["interval_count"] = len(intervals)
    result["observed_hours"] = elapsed
    result["rate"] = sum(x[1] for x in intervals) / elapsed
    if any(change < 0 for _, change in intervals):
        result["note"] = "Counter decreased; possibly a platform correction or noncumulative data. No projection."
        return result
    if forecast_hours <= 0:
        result["note"] = "Projection disabled."
        return result
    rates = [change / dt for dt, change in intervals]
    # Range of observed interval rates, not a confidence interval. If only one
    # interval, do not infer a range; platform distribution can plateau regardless.
    if len(rates) < 2:
        result["note"] = "One observed interval: rate displayed, uncertainty cannot be estimated. No projection."
        return result
    result.update(low=current.metrics[field] + min(rates) * forecast_hours,
                  base=current.metrics[field] + result["rate"] * forecast_hours,
                  high=current.metrics[field] + max(rates) * forecast_hours,
                  note="Linear pace scenarios using slowest, weighted average and fastest observed interval rates. Not confidence bounds or predictions.")
    return result


def choose(history: list[Snapshot], age_hours: float | None, tolerance_hours: float) -> Snapshot | None:
    if age_hours is None:
        return history[-1]
    potential = [s for s in history if abs(s.age-age_hours) <= tolerance_hours]
    if not potential:
        return None
    # Nearest by absolute age gap; earlier wins ties. No interpolation.
    return min(potential, key=lambda s: (abs(s.age-age_hours), s.captured_at))


def row_data(snap: Snapshot, history: list[Snapshot], window_hours: float, forecast_hours: float) -> dict[str, Any]:
    latest = history[-1]
    # Growth is always reported from the latest observed snapshot, not an age-matched point.
    growth_views = growth(history, "views", window_hours, forecast_hours)
    growth_follows = growth(history, "follows", window_hours, forecast_hours)
    out = snap.as_dict()
    out.update(derived(snap), age_hours=snap.age, snapshots=len(history),
               latest_captured_at=latest.as_dict()["captured_at"], latest_age_hours=latest.age,
               views_per_hour=growth_views["rate"], growth_views=growth_views, growth_follows=growth_follows)
    return out


def metric_stats(rows: list[dict], key: str) -> dict:
    return stat([r[key] for r in rows if r.get(key) is not None])


def cohort_for(rows: list[dict]) -> dict:
    return {k: metric_stats(rows, k) for k in METRICS}


def experiment_results(rows: list[dict], age_hours: float | None) -> list[dict]:
    groups: dict[tuple[str, str], dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        if row["experiment"]:
            groups[(row["platform"], row["experiment"])][row["variant"]].append(row)
    result = []
    for (platform, eid), variants in sorted(groups.items()):
        g = {"platform": platform, "experiment": eid, "groups": {}, "differences": [],
             "note": "Descriptive (not randomized, causal, or a significance test)."}
        if age_hours is None:
            g["note"] += " Latest snapshots may differ in age; run --age-hours for matched comparisons."
        for variant, group in sorted(variants.items()):
            g["groups"][variant] = {"posts": len(group), "metrics": {m: metric_stats(group, m) for m in EXPERIMENT_METRICS},
                                    "age_min": min(r["age_hours"] for r in group),
                                    "age_max": max(r["age_hours"] for r in group)}
        if len(variants) == 2:
            sorted_names = sorted(variants)
            control = next((name for name in sorted_names if name.casefold() == "control"), sorted_names[0])
            treatment = next(name for name in sorted_names if name != control)
            for m in EXPERIMENT_METRICS:
                a = g["groups"][control]["metrics"][m]
                b = g["groups"][treatment]["metrics"][m]
                if a["median"] is not None and b["median"] is not None:
                    g["differences"].append({"metric": m, "baseline": control, "comparison": treatment,
                                              "difference": b["median"]-a["median"],
                                              "relative_percent": ratio(b["median"]-a["median"], a["median"], 100),
                                              "n_baseline": a["n"], "n_comparison": b["n"]})
        if any(len(group) < 3 for group in variants.values()):
            g["note"] += " At least one variant has fewer than three posts; use as a pilot signal only."
        result.append(g)
    return result


def analyze(snapshots: list[Snapshot], age_hours: float | None = None,
            tolerance_hours: float = 2, window_hours: float = 24,
            forecast_hours: float = 24, min_reach: int = 0, min_views: int = 0,
            segment_by: tuple[str, ...] = DIMENSIONS, timeline_hours: tuple[float, ...] = ()) -> dict:
    from .longitudinal import segment_rows, timeline, snapshot_history
    for name, value in (("age_hours", age_hours), ("tolerance_hours", tolerance_hours),
                        ("window_hours", window_hours), ("forecast_hours", forecast_hours)):
        if value is not None and (isinstance(value, bool) or not math.isfinite(value) or not 0 <= value <= 100_000):
            raise ValueError(f"{name} must be finite between 0 and 100000 hours")
    if window_hours <= 0:
        raise ValueError("window_hours must be positive")
    if min_reach < 0 or min_views < 0:
        raise ValueError("sample floors must be nonnegative")
    groups: dict[tuple[str, str], list[Snapshot]] = defaultdict(list)
    for snap in sorted(snapshots, key=lambda s: (*s.key, s.captured_at)):
        groups[snap.key].append(snap)
    posts = []
    excluded = []
    quality = []
    for key, history in sorted(groups.items()):
        selected = choose(history, age_hours, tolerance_hours)
        if selected is None:
            excluded.append({"platform": key[0], "post_id": key[1],
                             "ages": [s.age for s in history], "reason": "No observation near target age"})
            continue
        row = row_data(selected, history, window_hours, forecast_hours)
        if row["reach"] is None and min_reach:
            excluded.append({"platform": key[0], "post_id": key[1], "reason": "Missing reach for --min-reach"})
            continue
        if row["views"] is None and min_views:
            excluded.append({"platform": key[0], "post_id": key[1], "reason": "Missing views for --min-views"})
            continue
        if (row["reach"] is not None and row["reach"]<min_reach) or (row["views"] is not None and row["views"]<min_views):
            excluded.append({"platform": key[0], "post_id": key[1], "reason": "Below requested sample floor"})
            continue
        # Diagnostic only: a decrease can be a genuine platform measurement adjustment.
        for a,b in zip(history, history[1:]):
            for field in ("views", "follows", "reach"):
                if a.metrics[field] is not None and b.metrics[field] is not None and b.metrics[field] < a.metrics[field]:
                    quality.append(f"{key[0]} / {key[1]}: {field} decreased between {a.as_dict()['captured_at']} and {b.as_dict()['captured_at']}.")
        if row["mean_watch_percent"] is not None and row["mean_watch_percent"] > 100:
            quality.append(f"{key[0]} / {key[1]}: mean watch/duration exceeds 100%; repeats may explain it. Not completion rate.")
        posts.append(row)
    cohorts = {}
    for platform in sorted(set(r["platform"] for r in posts)):
        sample = [r for r in posts if r["platform"] == platform]
        stats = cohort_for(sample)
        # Heuristic tags compare only observed cohort medians, with known coverage.
        for row in sample:
            tags = []
            for name in ("follows_per_1k_reach", "shares_per_1k_views", "mean_watch_percent"):
                m = stats[name]["median"]
                if stats[name]["n"] >= 3 and row[name] is not None and m is not None:
                    if row[name] > m:
                        tags.append("Above cohort median: " + LABELS[name])
                    elif row[name] < m:
                        tags.append("Below cohort median: " + LABELS[name])
            row["signals"] = tags
        cohorts[platform] = {
            "posts": len(sample), "age_min": min(r["age_hours"] for r in sample), "age_max": max(r["age_hours"] for r in sample),
            "metric_stats": stats,
        }
    notes = ["One observation per post is selected. Snapshots are never summed.",
             "Stratified by platform. Metric definitions and attribution windows can still change.",
             "Reach per post is not unique channel reach; summing reach double-counts people.",
             "Missing values remain unknown; zero is distinct from missing.",
             "Mean watch/duration is not completion probability and may exceed 100% due to loops.",
             "Rates per 1,000 are descriptive ratios, not unique-person conversion probabilities.",
             "Growth scenarios use the latest observed history, even in an age-matched comparison. They are pacing sensitivity, not growth predictions.",
             "Experiments are descriptive by variant; recommendation tags compare only the supplied cohort medians. No external benchmarks."]
    if age_hours is None:
        notes.append("Latest-snapshot mode: unequal post ages can distort rankings. Use age matching for comparisons.")
    if not posts:
        notes.append("No posts satisfy the selected age or sample filters.")
    return dict(schema_version=1, algorithm_version="0.2.0", settings=dict(age_hours=age_hours, tolerance_hours=tolerance_hours,
                window_hours=window_hours, forecast_hours=forecast_hours, min_reach=min_reach, min_views=min_views,
                segment_by=list(segment_by), timeline_hours=list(timeline_hours)),
                counts=dict(snapshots=len(snapshots), posts_total=len(groups), selected=len(posts), excluded=len(excluded)),
                posts=posts, excluded=excluded, cohorts=cohorts, experiments=experiment_results(posts, age_hours),
                segments=segment_rows(posts, segment_by), timeline=timeline(groups, timeline_hours, tolerance_hours, min_reach, min_views),
                history=snapshot_history(groups, posts), quality=quality, notes=notes + ["Snapshot history includes every valid observation, including posts outside the main sample; adjacent cumulative-counter deltas are not new independent observations."])
