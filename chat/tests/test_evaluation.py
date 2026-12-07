"""Story #9 tests. Uses fake Answers adn the in-memory store so it never calls OpenAI."""
import json
import tempfile
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase

from chat.answer import EXTRACTIVE, LLM, NO_MATCH, Answer, SourceRef
from chat.evaluation import check_answer, load_cases, summarize
from chat.intents import Intent
from chat.llm import LLMError

from .test_views import make_store

GIFT_URL = "https://consumer.ftc.gov/articles/gift-cards"
GIFT_CARD = {"question": "They want me to pay with a gift card", "expected_intent": "scam_check",
             "expected_url_contains": ["gift-cards"], "must_mention": ["gift card"]}
OFF_TOPIC = {"question": "What is a good banana bread recipe?", "expected_mode": "no_match"}


def src(url):
    return SourceRef(1, "Gift card scams", url, "FTC", "", "", "")


def llm_answer(text, url=GIFT_URL, intent=Intent.SCAM_CHECK):
    return Answer(text, LLM, sources=[src(url)], intent=intent)


class CheckAnswerTests(SimpleTestCase):
    def test_good_answer_passes_everything(self):
        r = check_answer(GIFT_CARD, llm_answer("Risk: High. Anyone who wants a gift card is a scammer [1]."))
        self.assertTrue(r.passed, r.notes)
        self.assertEqual(set(r.checks), {"intent", "mode", "source", "mentions", "format"})

    def test_wrong_intent_fails(self):
        r = check_answer(GIFT_CARD, llm_answer("Risk: High. gift card [1]", intent=Intent.FACTUAL))
        self.assertFalse(r.checks["intent"])

    def test_wrong_source_fails(self):
        r = check_answer(GIFT_CARD, llm_answer("Risk: High. gift card [1]", url="https://ftc.gov/romance"))
        self.assertFalse(r.checks["source"])
        self.assertIn("romance", r.notes[0])

    def test_missing_fact_fails(self):
        r = check_answer(GIFT_CARD, llm_answer("Risk: High. Hang up [1]."))
        self.assertFalse(r.checks["mentions"])

    def test_scam_check_without_risk_line_fails_format(self):
        r = check_answer(GIFT_CARD, llm_answer("A gift card request is a scam [1]."))
        self.assertFalse(r.checks["format"])

    # no LLM means no text, so only intent/mode/source get checked
    def test_extractive_skips_text_checks(self):
        r = check_answer(GIFT_CARD, Answer("", EXTRACTIVE, sources=[src(GIFT_URL)], intent=Intent.SCAM_CHECK))
        self.assertTrue(r.passed)
        self.assertEqual(set(r.checks), {"intent", "mode", "source"})

    def test_off_topic_has_to_be_no_match(self):
        self.assertTrue(check_answer(OFF_TOPIC, Answer("couldnt find", NO_MATCH)).passed)
        self.assertFalse(check_answer(OFF_TOPIC, llm_answer("Bake it [1]")).passed)

    def test_answerable_question_cant_be_no_match(self):
        r = check_answer(GIFT_CARD, Answer("couldnt find", NO_MATCH, intent=Intent.SCAM_CHECK))
        self.assertFalse(r.checks["mode"])

    def test_summary(self):
        results = [check_answer(GIFT_CARD, llm_answer("Risk: High. gift card [1]")),
                   check_answer(OFF_TOPIC, llm_answer("Bake it [1]"))]
        s = summarize(results)
        self.assertEqual((s["passed"], s["total"]), (1, 2))
        self.assertEqual(s["per_check"]["mode"], (1, 2))

    # catch typos in the json before they make the eval look broken
    def test_shipped_questions_file_is_valid(self):
        intents = {i.value for i in Intent}
        for case in load_cases():
            self.assertTrue(case["question"])
            self.assertIn(case.get("expected_mode", "answer"), {"answer", "no_match"})
            if "expected_intent" in case:
                self.assertIn(case["expected_intent"], intents)


class EvalCommandTests(TestCase):
    def setUp(self):
        for target, kwargs in [("chat.management.commands.eval_accuracy.get_store", {"return_value": make_store()}),
                               ("chat.answer.generate", {"side_effect": LLMError("no key")})]:
            p = mock.patch(target, **kwargs)
            p.start()
            self.addCleanup(p.stop)

    def write_cases(self, cases):
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        json.dump(cases, f)
        f.close()
        self.addCleanup(Path(f.name).unlink)
        return f.name

    def test_command_scores_the_cases(self):
        out = StringIO()
        call_command("eval_accuracy", file=self.write_cases([GIFT_CARD, OFF_TOPIC]), stdout=out)
        self.assertIn("Accuracy: 2/2 (100%)", out.getvalue())

    def test_min_score_fails_when_accuracy_is_low(self):
        bad = {**GIFT_CARD, "expected_url_contains": ["romance"]}
        with self.assertRaises(CommandError):
            call_command("eval_accuracy", file=self.write_cases([bad]), min_score=1.0, stdout=StringIO())
