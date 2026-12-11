"""Explicit denominators and minimum-sample guards for simulated batch monitoring."""
from typing import Any


def summarize(records: list[dict[str, Any]]) -> dict[str, Any]:
    accepted = sum(row.get("human_decision") == "accept" for row in records)
    rejected = sum(row.get("human_decision") == "reject" for row in records)
    further = sum(row.get("human_decision") == "needs_review" for row in records)
    scored = [row for row in records if row.get("anomaly_detected") is not None]
    flagged = sum(bool(row["anomaly_detected"]) for row in scored)
    return {"total": len(records), "accepted": accepted, "rejected": rejected,
            "needs_review": further, "pending": len(records) - accepted - rejected - further,
            "final_decisions": accepted + rejected, "scored": len(scored), "model_alerts": flagged,
            "rejection_rate": rejected / (accepted + rejected) if accepted + rejected else None,
            "model_alert_rate": flagged / len(scored) if scored else None}


def assess_batch(records: list[dict[str, Any]], previous: list[dict[str, Any]],
                 minimum: int, limit: float, increase: float) -> list[dict[str, Any]]:
    alerts = []
    for category in ("pcb1", "pcb2", "pcb3", "pcb4"):
        current = [row for row in records if row["category"] == category]
        earlier = [row for row in previous if row["category"] == category]
        now, before = summarize(current), summarize(earlier)
        for metric, denominator in (("rejection_rate", "final_decisions"), ("model_alert_rate", "scored")):
            if now[denominator] < minimum:
                continue
            if now[metric] is not None and now[metric] > limit:
                alerts.append({"category": category, "metric": metric, "kind": "above_limit",
                               "current_rate": now[metric], "reference_rate": limit,
                               "sample_size": now[denominator]})
            same_model = ({r.get("model_version") for r in current if r.get("anomaly_detected") is not None}
                          == {r.get("model_version") for r in earlier if r.get("anomaly_detected") is not None})
            if (before[denominator] >= minimum and (metric == "rejection_rate" or same_model)
                    and now[metric] is not None and before[metric] is not None
                    and now[metric] - before[metric] >= increase):
                alerts.append({"category": category, "metric": metric, "kind": "increase",
                               "current_rate": now[metric], "reference_rate": before[metric],
                               "sample_size": now[denominator]})
    return alerts
