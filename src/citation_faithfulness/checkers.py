"""Checker arms C1/C2/C3 behind one interface (SPEC section 6).

A checker consumes one claim-citation pair — the claim triple, the
cited passage's text, and (for C2 only) the passage's structured fact
set — and returns a three-way support label. Checkers never see the
sealed labels file; C2 receives fact sets through the decider's own
loader path, exactly as SPEC DC5 prescribes. C3 is a measured arm: its
labels are data, never truth (SPEC section 10, rule 3).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from citation_faithfulness.answers import Answer
from citation_faithfulness.data import LoadedCorpus
from citation_faithfulness.decider import SupportLabel, Triple, label_pair
from citation_faithfulness.generation import lexical_overlap
from citation_faithfulness.ollama import OllamaClient
from citation_faithfulness.rendering import render_claim

LEXICAL_THRESHOLD = 0.5

_LABEL_WORDS = {
    "supports": SupportLabel.SUPPORTS,
    "contradicts": SupportLabel.CONTRADICTS,
    "non_support": SupportLabel.NON_SUPPORT,
    "non-support": SupportLabel.NON_SUPPORT,
    "not support": SupportLabel.NON_SUPPORT,
}


@dataclass(frozen=True)
class CheckerResult:
    """One checker's labels for one answer, with call accounting."""

    checker: str
    labels: tuple[SupportLabel, ...]
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_s: float = 0.0
    parse_failures: int = 0


class LexicalChecker:
    """C1: token-overlap heuristic between claim rendering and passage.

    Predicts SUPPORTS when the rendered claim's token overlap with the
    cited passage reaches LEXICAL_THRESHOLD, else NON_SUPPORT. It never
    predicts CONTRADICTS — a lexical heuristic cannot see a value
    conflict, which is precisely the weakness RQ3 prices.
    """

    checker_id = "C1"

    def __init__(self, entity_names: Mapping[str, str]) -> None:
        """Create the checker with the public entity-name map."""
        self._names = dict(entity_names)

    def label(
        self, claim: Triple, passage_text: str, passage_facts: frozenset[Triple]
    ) -> SupportLabel:
        """Label one pair by token overlap (fact set unused)."""
        rendered = render_claim(claim, self._names.get(claim.entity_id, claim.entity_id))
        if lexical_overlap(rendered, passage_text) >= LEXICAL_THRESHOLD:
            return SupportLabel.SUPPORTS
        return SupportLabel.NON_SUPPORT


class StructuredChecker:
    """C2: the deterministic decider run as a checker (DC5)."""

    checker_id = "C2"

    def label(
        self, claim: Triple, passage_text: str, passage_facts: frozenset[Triple]
    ) -> SupportLabel:
        """Label one pair by fact-match against the passage's facts."""
        return label_pair(claim, passage_facts)


def parse_judge_label(text: str) -> SupportLabel | None:
    """Parse a judge reply into a label (None when unparseable).

    The judge is instructed to answer with exactly one label word; the
    parser accepts the word anywhere in a short reply and returns None
    on anything else, so a rambling reply is a recorded parse failure,
    never a guessed label.
    """
    words = re.findall(r"[a-z_\-]+", text.strip().lower())
    found = [_LABEL_WORDS[w] for w in words if w in _LABEL_WORDS]
    if len(found) == 1:
        return found[0]
    return None


class LLMJudgeChecker:
    """C3: a pinned local model judging claim against passage text.

    The prompt carries the claim rendering and the cited passage text
    only (SPEC section 6, AIS wording), never any label or fact set.
    Unparseable replies count as parse failures and label the pair
    NON_SUPPORT, the conservative default, recorded as such.
    """

    checker_id = "C3"

    def __init__(self, client: OllamaClient, model: str, entity_names: Mapping[str, str]) -> None:
        """Bind the judge to a client, a pinned model, and names."""
        self._client = client
        self._model = model
        self._names = dict(entity_names)
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.latency_s = 0.0
        self.parse_failures = 0

    def label(
        self, claim: Triple, passage_text: str, passage_facts: frozenset[Triple]
    ) -> SupportLabel:
        """Label one pair with the judge model (fact set unused)."""
        rendered = render_claim(claim, self._names.get(claim.entity_id, claim.entity_id))
        prompt = (
            "According to the passage, decide whether the passage supports "
            "the claim, contradicts the claim, or does not support it.\n"
            f"Passage: {passage_text}\nClaim: {rendered}\n"
            "Answer with exactly one word: supports, contradicts, or "
            "non_support."
        )
        result = self._client.generate(self._model, prompt)
        self.prompt_tokens += result.prompt_tokens
        self.completion_tokens += result.completion_tokens
        self.latency_s += result.latency_s
        label = parse_judge_label(result.text)
        if label is None:
            self.parse_failures += 1
            return SupportLabel.NON_SUPPORT
        return label


Checker = LexicalChecker | StructuredChecker | LLMJudgeChecker


def check_answer(checker: Checker, answer: Answer, corpus: LoadedCorpus) -> CheckerResult:
    """Run `checker` over every claim-citation pair of `answer`.

    Labels align with ``answer.pairs()`` order. For C3 the result
    carries this answer's own token/latency accounting (the delta of
    the judge's cumulative counters over this call) and its
    parse-failure count for this answer.
    """
    judge = checker if isinstance(checker, LLMJudgeChecker) else None
    base_prompt = judge.prompt_tokens if judge is not None else 0
    base_completion = judge.completion_tokens if judge is not None else 0
    base_latency = judge.latency_s if judge is not None else 0.0
    base_failures = judge.parse_failures if judge is not None else 0
    labels: list[SupportLabel] = []
    for claim, doc_id in answer.pairs():
        doc = corpus.documents[doc_id]
        labels.append(checker.label(claim.triple, doc.text, corpus.fact_sets[doc_id]))
    if judge is not None:
        # Per-answer deltas, not the judge's cumulative counters: the
        # judge instance is shared across answers, so its raw counters
        # would count earlier answers again in every later record and
        # corrupt the cost accounting (Stage 3 fix at the true source).
        return CheckerResult(
            checker=checker.checker_id,
            labels=tuple(labels),
            prompt_tokens=judge.prompt_tokens - base_prompt,
            completion_tokens=judge.completion_tokens - base_completion,
            latency_s=judge.latency_s - base_latency,
            parse_failures=judge.parse_failures - base_failures,
        )
    return CheckerResult(checker=checker.checker_id, labels=tuple(labels))
