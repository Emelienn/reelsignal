"""Observational segmentation and fixed-cohort checkpoint histories.

No interpolation, matching across platforms, or causal modeling. This module
reuses the same per-snapshot metric definitions as the main report.
"""
from __future__ import annotations

import math
from collections import defaultdict

from .data import Snapshot, DIMENSIONS, COUNTS
from .analysis import derived, stat, choose, LABELS

SEGMENT_METRICS = ("views", "reach", "follows", "follows_per_1k_reach",
                   "follows_per_1k_views", "shares_per_1k_views", "saves_per_1k_views",
                   "mean_watch_percent", "skip_percent", "completion_percent")
TIMELINE_METRICS = ("views", "reach", "follows", "follows_per_1k_reach",
                    "follows_per_1k_views", "shares_per_1k_views",
                    "mean_watch_percent", "skip_percent", "completion_percent")


def parse_checkpoints(text: str | None) -> tuple[float, ...]:
    """Accept 2–16 increasing nonnegative ages separated by commas."""
    if text is None or not text.strip():
        return ()
    try:
        values = tuple(float(part.strip()) for part in text.split(","))
    except ValueError as exc:
        raise ValueError("timeline ages must be comma-separated numbers") from exc
    if not 2 <= len(values) <= 16 or not all(math.isfinite(x) and 0 <= x <= 100_000 for x in values):
        raise ValueError("timeline needs 2–16 finite ages between 0 and 100000 hours")
    if any(b <= a for a, b in zip(values, values[1:])):
        raise ValueError("timeline ages must be unique and strictly increasing")
    return values


def segment_rows(posts: list[dict], dimensions: tuple[str, ...]) -> list[dict]:
    if len(set(dimensions)) != len(dimensions) or any(d not in DIMENSIONS for d in dimensions):
        raise ValueError("segment dimensions must be distinct known labels")
    out = []
    for platform in sorted(set(r["platform"] for r in posts)):
        cohort = [r for r in posts if r["platform"] == platform]
        for dimension in dimensions:
            # Empty labels are not interpreted as actual values. Preserve
            # unlabeled counts explicitly only when a label exists in this cohort.
            if not any(r.get(dimension) for r in cohort):
                continue
            grouped = defaultdict(list)
            for r in cohort:
                grouped[r.get(dimension, "")].append(r)
            labels = []
            for label, rows in sorted(grouped.items()):
                labels.append({
                    "label": label,
                    "posts": len(rows),
                    "age_min": min(r["age_hours"] for r in rows),
                    "age_max": max(r["age_hours"] for r in rows),
                    "metrics": {m: stat([r[m] for r in rows if r.get(m) is not None]) for m in SEGMENT_METRICS},
                })
            out.append({"platform": platform, "dimension": dimension,
                        "total_posts": len(cohort), "labeled_posts": sum(bool(r.get(dimension)) for r in cohort),
                        "labels": labels,
                        "note": "Descriptive by stable manual label; no causal attribution. Unlabeled posts remain visible."})
    return out


def passes_floor(s: Snapshot, min_reach: int, min_views: int) -> bool:
    for key, floor in (("reach", min_reach), ("views", min_views)):
        value = s.metrics[key]
        if floor and (value is None or value < floor):
            return False
    return True


def timeline(groups: dict, checkpoints: tuple[float, ...], tolerance: float,
             min_reach: int, min_views: int) -> dict:
    if not checkpoints:
        return {"checkpoints_hours": [], "groups": [], "note": "Checkpoint trajectory not requested."}
    # Validate direct library calls too.
    checkpoints = parse_checkpoints(",".join(str(x) for x in checkpoints))
    tracks = {}
    observed = {}
    membership = defaultdict(list)
    for key, history in groups.items():
        first = history[0]
        membership[(first.platform, "", "")].append(key)
        if first.experiment:
            membership[(first.platform, first.experiment, first.variant)].append(key)
        snaps = [choose(history, target, tolerance) for target in checkpoints]
        # Floors apply independently at each checkpoint, including the earliest.
        snaps = [s if s is not None and passes_floor(s, min_reach, min_views) else None for s in snaps]
        observed[key] = snaps
        # A single observation cannot be reused as two elapsed checkpoints.
        if all(s is not None for s in snaps) and len({s.captured_at for s in snaps}) == len(checkpoints):
            tracks[key] = snaps

    result = []
    for (platform, experiment, variant), keys in sorted(membership.items()):
        complete = [k for k in keys if k in tracks]
        checkpoint_rows = [{"target_hours": hour,
                            "observed_posts": sum(observed[k][index] is not None for k in keys),
                            "complete_posts": len(complete),
                            "actual_age_min": min((tracks[k][index].age for k in complete), default=None),
                            "actual_age_max": max((tracks[k][index].age for k in complete), default=None),
                            "metrics": {}} for index, hour in enumerate(checkpoints)]
        track_metrics = {key: [derived(s) for s in tracks[key]] for key in complete}
        # Metric-specific fixed cohort: a post must have this metric at
        # EVERY checkpoint; otherwise do not silently change the denominator.
        for metric in TIMELINE_METRICS:
            metric_keys = [k for k in complete if all(m.get(metric) is not None for m in track_metrics[k])]
            for index in range(len(checkpoints)):
                values = [track_metrics[key][index][metric] for key in metric_keys]
                checkpoint_rows[index]["metrics"][metric] = stat(values)
        reused = sum(all(s is not None for s in observed[k]) and k not in tracks for k in keys)
        result.append({"platform": platform, "experiment": experiment, "variant": variant,
                       "posts_total": len(keys), "complete_posts": len(complete),
                       "reused_snapshot_posts": reused,
                       "checkpoint_rows": checkpoint_rows})
    return {"checkpoints_hours": list(checkpoints), "tolerance_hours": tolerance,
            "groups": result,
            "note": "Each trajectory uses the same posts at every checkpoint, distinct actual observations only, no interpolation. Each metric further requires known values at all checkpoints. Coverage can therefore differ by metric. Independent of the single-age report selection; sample floors apply at every checkpoint.",
            "scope_note": "Platform rows include all posts; experiment/variant rows are subsets, not independent samples or additive totals."}


def snapshot_history(groups: dict, selected_posts: list[dict]) -> list[dict]:
    selected = {(r["platform"], r["post_id"], r["captured_at"]) for r in selected_posts}
    rows = []
    for key, history in sorted(groups.items()):
        for index, snap in enumerate(history):
            row = snap.as_dict()
            row.update(derived(snap), age_hours=snap.age,
                       selected_for_post=(*key, row["captured_at"]) in selected,
                       interval_hours=None, interval_from=None, correction_metrics="")
            previous = history[index-1] if index else None
            if previous:
                row["interval_hours"] = (snap.captured_at - previous.captured_at).total_seconds() / 3600
                row["interval_from"] = previous.as_dict()["captured_at"]
            corrected = []
            for field in COUNTS:
                value = snap.metrics[field]
                old = previous.metrics[field] if previous else None
                change = value-old if value is not None and old is not None and row["interval_hours"] else None
                row[field+"_delta"] = change
                if change is not None and change < 0:
                    corrected.append(field)
            for field in ("views", "follows"):
                delta = row[field+"_delta"]
                row[field+"_interval_rate"] = delta / row["interval_hours"] if delta is not None else None
            row["correction_metrics"] = ", ".join(corrected)
            rows.append(row)
    return rows
