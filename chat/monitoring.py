"""Story #10: keep track of how fast the chatbot answers adn how often it fails.
Story #12: basic usage logs (how many questions, when, and how long they took).

Every question from the ask page gets a QueryLog row (views.py calls log_query). get_stats()
turns those rows into teh numbers on /monitor/: avg, p50, p95, max, failure rate etc.
get_usage() builds the usage section of /monitor/: questions per day, by question type, and
the most recent questions. views.export_queries downloads the same rows as a CSV.
"""
import logging
import math
from datetime import timedelta

from django.conf import settings
from django.db.models import Avg, Count
from django.db.models.functions import TruncDate
from django.utils import timezone

from .answer import ERROR, EXTRACTIVE, Answer
from .models import QueryLog

logger = logging.getLogger(__name__)

WINDOWS = [
    ("Last hour", timedelta(hours=1)),
    ("Last 24 hours", timedelta(days=1)),
    ("Last 7 days", timedelta(days=7)),
]


# no_match isnt a failure, saying "couldnt find this" for an off topic question is correct
def status_for(answer: Answer) -> str:
    if answer.mode == ERROR:
        return QueryLog.ERROR
    if answer.mode == EXTRACTIVE:
        return QueryLog.FALLBACK
    return QueryLog.OK


# save one row for this question. never let logging break the page, jsut log that it failed
def log_query(question: str, answer: Answer, latency_ms: float) -> None:
    try:
        QueryLog.objects.create(
            question=question[:200],
            intent=answer.intent.value,
            mode=answer.mode,
            status=status_for(answer),
            latency_ms=round(latency_ms),
            retrieval_ms=round(answer.retrieval_ms),
            llm_ms=round(answer.llm_ms),
            hits=len(answer.hits),
            sources=len(answer.sources),
            error=answer.error,
        )
    except Exception:
        logger.exception("Couldnt save the query log")


# nearest rank percentile, values have to already be sorted
def percentile(sorted_values: list[int], pct: float) -> int:
    if not sorted_values:
        return 0
    rank = max(1, math.ceil(pct / 100 * len(sorted_values)))
    return sorted_values[rank - 1]


def _pct(part: int, whole: int) -> float:
    return round(100 * part / whole, 1) if whole else 0.0


# all the numbers for one time window. we sort latencies in python bc its a small app
# and sqlite doesnt have a percentile function
def get_stats(since) -> dict:
    logs = QueryLog.objects.filter(created_at__gte=since)
    latencies = sorted(logs.values_list("latency_ms", flat=True))
    total = len(latencies)
    by_status = dict(logs.order_by().values_list("status").annotate(n=Count("id")))
    averages = logs.aggregate(retrieval=Avg("retrieval_ms"), llm=Avg("llm_ms"))
    errors = by_status.get(QueryLog.ERROR, 0)
    fallbacks = by_status.get(QueryLog.FALLBACK, 0)
    target = settings.RESPONSE_TIME_TARGET_MS
    p95 = percentile(latencies, 95)
    return {
        "total": total,
        "avg_ms": round(sum(latencies) / total) if total else 0,
        "p50_ms": percentile(latencies, 50),
        "p95_ms": p95,
        "max_ms": latencies[-1] if total else 0,
        "under_target_pct": _pct(sum(1 for ms in latencies if ms <= target), total),
        "errors": errors,
        "fallbacks": fallbacks,
        "failure_rate": _pct(errors + fallbacks, total),
        "avg_retrieval_ms": round(averages["retrieval"] or 0),
        "avg_llm_ms": round(averages["llm"] or 0),
        "meets_target": total > 0 and p95 <= target,
    }


# ---- Story #12: usage logs ----

USAGE_DAYS = 14  # days shown in "questions per day"
RECENT_QUESTIONS = 50  # rows in the "most recent questions" table


# questions per day for the last `days` days, oldest first. days with no questions show 0
# pct is the bar width on the page (busiest day = 100)
def daily_usage(now=None, days: int = USAGE_DAYS) -> list[dict]:
    now = now or timezone.now()
    first = timezone.localdate(now) - timedelta(days=days - 1)
    rows = list(
        QueryLog.objects.filter(created_at__date__gte=first)
        .annotate(day=TruncDate("created_at"))
        .order_by()
        .values("day")
        .annotate(n=Count("id"), avg_ms=Avg("latency_ms"))
    )
    by_day = {r["day"]: r for r in rows}
    peak = max((r["n"] for r in rows), default=0)
    out = []
    for i in range(days):
        day = first + timedelta(days=i)
        row = by_day.get(day, {"n": 0, "avg_ms": None})
        out.append({
            "day": day,
            "count": row["n"],
            "avg_ms": round(row["avg_ms"]) if row["avg_ms"] is not None else None,
            "pct": round(100 * row["n"] / peak) if peak else 0,
        })
    return out


# everything in the usage section of /monitor/
def get_usage(now=None) -> dict:
    now = now or timezone.now()
    week = QueryLog.objects.filter(created_at__gte=now - timedelta(days=7))
    first = QueryLog.objects.order_by("created_at").values_list("created_at", flat=True).first()
    return {
        "total_all_time": QueryLog.objects.count(),
        "first_logged": first,
        "daily": daily_usage(now),
        "by_intent": list(
            week.order_by().values("intent").annotate(n=Count("id"), avg_ms=Avg("latency_ms")).order_by("-n", "intent")
        ),
        "recent": list(QueryLog.objects.all()[:RECENT_QUESTIONS]),
    }
