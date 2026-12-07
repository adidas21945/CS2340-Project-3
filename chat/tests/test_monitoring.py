"""Story #12 tests: every question gets logged with its timing, adn /monitor/ shows the numbers."""
from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from chat.llm import LLMError
from chat.models import QueryLog
from chat.monitoring import get_stats, percentile

from .test_views import make_store


class QueryLoggingTests(TestCase):
    def setUp(self):
        for target, kwargs in [("chat.answer.get_store", {"return_value": make_store()}),
                               ("chat.answer.generate", {"side_effect": LLMError("no key")})]:
            p = mock.patch(target, **kwargs)
            p.start()
            self.addCleanup(p.stop)
        self.url = reverse("chat:ask")

    def test_question_is_logged_with_timing(self):
        self.client.post(self.url, {"question": "They want me to pay with a gift card"})
        log = QueryLog.objects.get()
        self.assertEqual(log.status, QueryLog.FALLBACK)  # LLM failed so it showed passages
        self.assertEqual(log.intent, "scam_check")
        self.assertIn("no key", log.error)
        self.assertGreaterEqual(log.latency_ms, log.retrieval_ms)
        self.assertEqual(log.sources, 1)

    # saying "couldnt find this" for off topic stuff is the right answer, not a failure
    def test_no_match_is_not_a_failure(self):
        self.client.post(self.url, {"question": "What is a good banana bread recipe?"})
        log = QueryLog.objects.get()
        self.assertEqual((log.status, log.mode), (QueryLog.OK, "no_match"))

    def test_crash_shows_friendly_message_and_logs_error(self):
        with mock.patch("chat.views.answer_question", side_effect=RuntimeError("chroma blew up")):
            resp = self.client.post(self.url, {"question": "Is this a scam?"})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Something went wrong")
        log = QueryLog.objects.get()
        self.assertEqual(log.status, QueryLog.ERROR)
        self.assertIn("chroma blew up", log.error)

    def test_logging_failure_does_not_break_the_page(self):
        with mock.patch.object(QueryLog.objects, "create", side_effect=Exception("db locked")):
            resp = self.client.post(self.url, {"question": "They want me to pay with a gift card"})
        self.assertContains(resp, "demands payment with a gift card")

    def test_loading_the_page_does_not_log(self):
        self.client.get(self.url)
        self.assertFalse(QueryLog.objects.exists())

    def test_long_question_is_cut_down(self):
        self.client.post(self.url, {"question": "gift card " * 60})
        self.assertEqual(len(QueryLog.objects.get().question), 200)


class StatsTests(TestCase):
    def test_percentile(self):
        values = [100, 200, 300, 400, 500, 600, 700, 800, 900, 1000]
        self.assertEqual(percentile(values, 50), 500)
        self.assertEqual(percentile(values, 95), 1000)
        self.assertEqual(percentile([], 95), 0)

    @override_settings(RESPONSE_TIME_TARGET_MS=1000)
    def test_stats(self):
        for ms, status in [(200, QueryLog.OK), (400, QueryLog.OK), (800, QueryLog.FALLBACK), (3000, QueryLog.ERROR)]:
            QueryLog.objects.create(question="q", latency_ms=ms, status=status)
        s = get_stats(timezone.now() - timedelta(hours=1))
        self.assertEqual(s["total"], 4)
        self.assertEqual(s["avg_ms"], 1100)
        self.assertEqual(s["p95_ms"], 3000)
        self.assertEqual(s["under_target_pct"], 75.0)
        self.assertEqual((s["fallbacks"], s["errors"]), (1, 1))
        self.assertEqual(s["failure_rate"], 50.0)
        self.assertFalse(s["meets_target"])

    def test_old_logs_are_outside_the_window(self):
        log = QueryLog.objects.create(question="q", latency_ms=100)
        QueryLog.objects.filter(pk=log.pk).update(created_at=timezone.now() - timedelta(days=2))
        self.assertEqual(get_stats(timezone.now() - timedelta(hours=1))["total"], 0)

    def test_empty_window(self):
        s = get_stats(timezone.now() - timedelta(hours=1))
        self.assertEqual((s["total"], s["failure_rate"]), (0, 0.0))
        self.assertFalse(s["meets_target"])


class MonitorPageTests(TestCase):
    def test_needs_staff(self):
        resp = self.client.get(reverse("chat:monitor"))
        self.assertEqual(resp.status_code, 302)

    def test_staff_sees_stats_and_failures(self):
        self.client.force_login(User.objects.create_user("admin", password="pw", is_staff=True))
        QueryLog.objects.create(question="is this a scam", latency_ms=900, status=QueryLog.ERROR, error="boom")
        resp = self.client.get(reverse("chat:monitor"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Recent failures")
        self.assertContains(resp, "boom")
        self.assertEqual(resp.context["windows"][0]["stats"]["total"], 1)
