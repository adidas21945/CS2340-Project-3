"""Story #9: run the known questions through the real answer flow adn score them.

    python manage.py eval_accuracy
    python manage.py eval_accuracy --verbose          # print every answer too
    python manage.py eval_accuracy --min-score 0.8    # error out if under 80%

Needs a built knowledge base (python manage.py ingest). With no OPENAI_API_KEY it still checks
intent, mode and sources, it jsut skips the text checks since theres no written answer.
"""
import time

from django.core.management.base import BaseCommand, CommandError

from chat.answer import answer_question
from chat.evaluation import QUESTIONS_FILE, check_answer, load_cases, summarize
from ingestion.pipeline.store import get_store


class Command(BaseCommand):
    help = "Score answers to known questions (intent, answer vs no match, cited source, key facts, format)."

    def add_arguments(self, parser):
        parser.add_argument("--file", default=str(QUESTIONS_FILE), help="questions json to use")
        parser.add_argument("--min-score", type=float, default=0.0, help="fail if accuracy is under this (0-1)")
        parser.add_argument("--verbose", action="store_true")

    def handle(self, *args, **opts):
        cases = load_cases(opts["file"])
        store = get_store()  # open it once so we arent reloading it every question
        results = []
        for case in cases:
            start = time.perf_counter()
            answer = answer_question(case["question"], store=store)
            ms = (time.perf_counter() - start) * 1000
            r = check_answer(case, answer)
            results.append(r)

            mark = self.style.SUCCESS("PASS") if r.passed else self.style.ERROR("FAIL")
            self.stdout.write(f"{mark} {r.question}  ({answer.mode}, {ms:.0f} ms)")
            for note in r.notes:
                self.stdout.write(f"     - {note}")
            if opts["verbose"]:
                if answer.text:
                    self.stdout.write("     " + answer.text.replace("\n", "\n     "))
                for s in answer.sources:
                    self.stdout.write(f"     [{s.number}] {s.title} ({s.url})")

        s = summarize(results)
        self.stdout.write(f"\nAccuracy: {s['passed']}/{s['total']} ({s['accuracy']:.0%})")
        for name, (passed, total) in s["per_check"].items():
            self.stdout.write(f"  {name:<9} {passed}/{total}")

        if s["accuracy"] < opts["min_score"]:
            raise CommandError(f"Accuracy {s['accuracy']:.0%} is under the minimum {opts['min_score']:.0%}")
