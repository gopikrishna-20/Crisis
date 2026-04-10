from __future__ import annotations

from datetime import datetime, timedelta


def clustered_fire_reports() -> list[dict]:
    base = datetime(2026, 4, 8, 10, 0, 0)
    return [
        {
            "report_text": "Fire in market, 2 injured near central road.",
            "lat": 12.97160,
            "lon": 77.59460,
            "timestamp": base.isoformat(),
        },
        {
            "report_text": "Blaze in the same market, several people affected.",
            "lat": 12.97190,
            "lon": 77.59480,
            "timestamp": (base + timedelta(minutes=6)).isoformat(),
        },
    ]


def non_matching_fire_report() -> dict:
    base = datetime(2026, 4, 8, 10, 0, 0)
    return {
        "report_text": "Fire reported in distant warehouse, 1 injured.",
        "lat": 12.98090,
        "lon": 77.60390,
        "timestamp": (base + timedelta(minutes=2)).isoformat(),
    }
