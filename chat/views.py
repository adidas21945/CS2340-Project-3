"""Stories #2-#4: ask in plain language, get a grounded answer with its sources.
Story #10: time adn log every question, and the staff only /monitor/ page.
Story #12: usage section on /monitor/ and a CSV download of the query log."""
import csv
import logging
import time
from datetime import timedelta

from django import forms
from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from ingestion.models import IngestionRun

from .answer import ERROR, Answer, answer_question
from .models import QueryLog
from .monitoring import WINDOWS, get_stats, get_usage, log_query

logger = logging.getLogger(__name__)

MAX_QUESTION_CHARS = 1000
ERROR_TEXT = (
    "Something went wrong on our end. Please try again in a minute. If someone is pressuring "
    "you to pay or share information, stop and talk to someone you trust first."
)


class QuestionForm(forms.Form):
    question = forms.CharField(
        max_length=MAX_QUESTION_CHARS,
        label="Your question",
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "e.g. Someone called saying my grandson is in jail. Is it a scam?"}),
    )

    def clean_question(self):
        q = self.cleaned_data["question"].strip()
        if not q:
            raise forms.ValidationError("Type a question.")
        return q


def ask(request):
    question, answer = "", None
    if request.method == "POST":
        form = QuestionForm(request.POST)
        if form.is_valid():
            question = form.cleaned_data["question"]
            answer = _answer_and_log(question)
    else:
        form = QuestionForm()
    return render(request, "chat/ask.html", {
        "form": form,
        "question": question,
        "answer": answer,
        "hits": answer.hits if answer else None,
    })


# time the whole answer and save it for the monitor page (story #10)
# if anything crashes the user still gets a calm message instead of a 500, and we log it as an error
def _answer_and_log(question: str) -> Answer:
    start = time.perf_counter()
    try:
        answer = answer_question(question)
    except Exception as exc:
        logger.exception("Answering the question crashed")
        answer = Answer(text=ERROR_TEXT, mode=ERROR, error=f"{type(exc).__name__}: {exc}")
    log_query(question, answer, (time.perf_counter() - start) * 1000)
    return answer


# admin page with latency adn failures for the last hour / day / week
@staff_member_required
def monitor(request):
    now = timezone.now()
    windows = [{"label": label, "stats": get_stats(now - span)} for label, span in WINDOWS]
    return render(request, "chat/monitor.html", {
        "windows": windows,
        "day": windows[1]["stats"],
        "target_ms": settings.RESPONSE_TIME_TARGET_MS,
        "failures": QueryLog.objects.exclude(status=QueryLog.OK)[:20],
        "slowest": QueryLog.objects.filter(created_at__gte=now - WINDOWS[1][1]).order_by("-latency_ms")[:10],
        "runs": IngestionRun.objects.all()[:5],
        "usage": get_usage(now),  # story #12
        "export_days": EXPORT_DAYS,
    })


# story #12: download the query log as a CSV. ?days=1, 7 or 30 (default 7)
EXPORT_DAYS = [1, 7, 30]
EXPORT_FIELDS = ["created_at", "status", "intent", "mode", "latency_ms", "retrieval_ms", "llm_ms",
                 "hits", "sources", "error", "question"]


@staff_member_required
def export_queries(request):
    try:
        days = int(request.GET.get("days", 7))
    except ValueError:
        days = 7
    if days not in EXPORT_DAYS:
        days = 7
    since = timezone.now() - timedelta(days=days)
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="scamsense-questions-last-{days}-days.csv"'
    writer = csv.writer(response)
    writer.writerow(EXPORT_FIELDS)
    writer.writerows(QueryLog.objects.filter(created_at__gte=since).values_list(*EXPORT_FIELDS))
    return response


def recovery(request):
    from .recovery import IncidentForm, PaymentForm, build_plan

    incident = IncidentForm(request.POST if request.method == "POST" else None)
    payment = PaymentForm(request.POST if request.method == "POST" else None)
    stage = request.POST.get("stage", "incident") if request.method == "POST" else "incident"
    if stage == "payment" and incident.is_valid():
        return render(request, "chat/recovery.html", {"stage": "payment", "incident": incident, "payment": PaymentForm()})
    if stage == "plan":
        incident_valid = incident.is_valid()
        payment_valid = payment.is_valid()
        if incident_valid and payment_valid:
            return render(request, "chat/recovery.html", {"stage": "plan", "plan": build_plan(incident.cleaned_data, payment.cleaned_data), "incident": incident, "payment": payment, "when_label": dict(payment.fields["when"].choices)[payment.cleaned_data["when"]]})
        if incident_valid:
            return render(request, "chat/recovery.html", {"stage": "payment", "incident": incident, "payment": payment})
    return render(request, "chat/recovery.html", {"stage": "incident", "incident": incident})




def scam_check(request):
    from .scamcheck import ScamCheckForm, check_message

    form = ScamCheckForm(request.POST if request.method == "POST" else None)
    result = None
    if request.method == "POST" and form.is_valid():
        result = check_message(form.cleaned_data["channel"], form.cleaned_data["message"])
    return render(request, "chat/scam_check.html", {"form": form, "result": result})
