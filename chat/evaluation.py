"""Story #9: check if the answers to known questions are actually right, not just the search.

Each case in chat/eval/accuracy_questions.json says what a good answer looks like:
- expected_intent: what intents.py should call it
- expected_mode: "answer" (default) or "no_match" for off topic stuff we should say we dont know
- expected_url_contains: at least one source we show has to come from one of these pages
- must_mention: the answer has to say at least one of these (only checked when the LLM answered)

smoke_retrieval only checks the search part, this checks teh whole answer the user sees.
"""
import json
from dataclasses import dataclass, field
from pathlib import Path

from .answer import LLM, NO_MATCH, Answer
from .intents import Intent

QUESTIONS_FILE = Path(__file__).resolve().parent / "eval" / "accuracy_questions.json"

# the prompt for each intent (story #8) tells the LLM to answer a certian way, so check it did
FORMAT_MARKERS = {
    Intent.SCAM_CHECK: ["risk:"],
    Intent.RECOVERY: ["do now:", "today:", "this week:"],
    Intent.HOW_TO: ["1."],
}


@dataclass
class CaseResult:
    question: str
    checks: dict[str, bool] = field(default_factory=dict)  # check name -> passed or not
    notes: list[str] = field(default_factory=list)  # why something failed

    @property
    def passed(self) -> bool:
        return all(self.checks.values())


def load_cases(path=QUESTIONS_FILE) -> list[dict]:
    return json.loads(Path(path).read_text())


# run every check that applies to this case adn say why anything failed
def check_answer(case: dict, answer: Answer) -> CaseResult:
    result = CaseResult(case["question"])

    expected_intent = case.get("expected_intent")
    if expected_intent:
        result.checks["intent"] = answer.intent.value == expected_intent
        if not result.checks["intent"]:
            result.notes.append(f"intent was {answer.intent.value}, wanted {expected_intent}")

    # off topic questions should get "couldnt find this", everything else should get an answer
    wants_answer = case.get("expected_mode", "answer") == "answer"
    result.checks["mode"] = (answer.mode != NO_MATCH) == wants_answer
    if not result.checks["mode"]:
        result.notes.append(f"mode was {answer.mode}, wanted {'an answer' if wants_answer else 'no_match'}")
    if not wants_answer:
        return result  # nothing else to check on a no match

    expected_urls = [u.lower() for u in case.get("expected_url_contains", [])]
    if expected_urls:
        urls = [s.url.lower() for s in answer.sources]
        result.checks["source"] = any(e in u for u in urls for e in expected_urls)
        if not result.checks["source"]:
            result.notes.append(f"sources were {urls or 'none'}")

    # the text checks only make sense when the LLM actualy wrote something
    if answer.mode != LLM:
        return result
    text = answer.text.lower()

    must_mention = [m.lower() for m in case.get("must_mention", [])]
    if must_mention:
        result.checks["mentions"] = any(m in text for m in must_mention)
        if not result.checks["mentions"]:
            result.notes.append(f"answer didnt mention any of {must_mention}")

    markers = FORMAT_MARKERS.get(answer.intent)
    if markers:
        result.checks["format"] = any(m in text for m in markers)
        if not result.checks["format"]:
            result.notes.append(f"{answer.intent.value} answer was missing {markers}")
    return result


# overall accuracy (case passes only if every check passed) plus how each check did on its own
def summarize(results: list[CaseResult]) -> dict:
    per_check: dict[str, tuple[int, int]] = {}
    for r in results:
        for name, ok in r.checks.items():
            passed, total = per_check.get(name, (0, 0))
            per_check[name] = (passed + ok, total + 1)
    passed = sum(r.passed for r in results)
    return {
        "passed": passed,
        "total": len(results),
        "accuracy": passed / len(results) if results else 0.0,
        "per_check": per_check,
    }
