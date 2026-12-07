"""Story #10: one row per question asked so admins cna see how fast we are adn how often we fail."""
from django.db import models


class QueryLog(models.Model):
    # ok = LLM answered or correctly said it couldnt find it
    # fallback = LLM failed or cited nothing so we showed passages instead
    # error = something crashed, user got the "something went wrong" message
    OK, FALLBACK, ERROR = "ok", "fallback", "error"
    STATUS_CHOICES = [(s, s) for s in (OK, FALLBACK, ERROR)]

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    question = models.CharField(max_length=200, help_text="first 200 chars only, people paste personal stuff")
    intent = models.CharField(max_length=20, blank=True)
    mode = models.CharField(max_length=20, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=OK, db_index=True)
    latency_ms = models.PositiveIntegerField(default=0, help_text="total time for the whole answer")
    retrieval_ms = models.PositiveIntegerField(default=0)
    llm_ms = models.PositiveIntegerField(default=0)
    hits = models.PositiveSmallIntegerField(default=0)
    sources = models.PositiveSmallIntegerField(default=0)
    error = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.status} {self.latency_ms} ms"
