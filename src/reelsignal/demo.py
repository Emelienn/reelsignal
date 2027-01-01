"""Deterministic, explicitly fictional demo rows."""
from datetime import datetime, timedelta, timezone

def demo_rows() -> list[dict]:
    rows = []
    start = datetime(2026, 8, 1, 12, tzinfo=timezone.utc)
    for i in range(8):
        platform = "instagram" if i < 6 else "youtube"
        variant = "control" if i % 2 == 0 else "new-hook"
        published = start + timedelta(days=i)
        volume = [1800, 2400, 3600, 5200, 1400, 8500, 3100, 4700][i]
        for j, age in enumerate([8, 16, 24, 32, 40, 48]):
            views = int(volume * [.45,.78,1,1.12,1.21,1.28][j])
            reach = int(views * .76) if platform == "instagram" else None
            rows.append({
                "platform": platform, "post_id": f"fiction-{i+1:02d}", "title": f"Fictional clip {i+1}",
                "published_at": published.isoformat(), "captured_at": (published+timedelta(hours=age)).isoformat(),
                "experiment": "hook-pilot" if i < 6 else "", "variant": variant if i < 6 else "",
                "series": "fiction-series-A" if i < 4 else "fiction-series-B",
                "format": "dialogue" if i < 4 else "tutorial",
                "hook": "question" if i % 2 == 0 else "cold open",
                "cta": "follow reminder" if i % 3 == 0 else ("none" if i % 3 == 1 else ""),
                "views": views, "reach": reach, "follows": int(views*(.002 if i%2==0 else .004)),
                "likes": int(views*(.04+i*.002)), "comments": max(0, views//220), "shares": views//(60+i*7),
                "saves": views//80, "duration_seconds": 18+i*2, "avg_watch_seconds": 11.5+i*1.1,
                "skip_percent": None if platform == "youtube" else 32-i*2.7,
                "engaged_views": int(.67*views) if platform=="youtube" else None,
                "completion_percent": 42+i*3 if platform=="instagram" else None,
                "profile_visits": views//30 if platform=="instagram" else None,
            })
    return rows
