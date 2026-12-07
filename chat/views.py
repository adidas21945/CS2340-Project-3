"""Stories #2-#4: ask in plain language, get a grounded answer with its sources.
Story #10: time adn log every question, and the staff only /monitor/ page."""
import logging
import time

from django import forms
from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import render
from django.utils import timezone

from ingestion.models import IngestionRun

from .answer import ERROR, Answer, answer_question
from .models import QueryLog
from .monitoring import WINDOWS, get_stats, log_query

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
    })
