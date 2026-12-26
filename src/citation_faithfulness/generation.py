"""Generator arms G0/G1/G2 and the deterministic attacher (SPEC 5).

All arms share the retriever, the corpus, and the structured emission
format (DC1). G0 answers freely from the top-5 passages; G1 adds the
citation constraint; G2 answers closed-book and a deterministic
attacher (DC4) assigns citations afterwards, matching on fact sets
extracted from the passages' public text (rendering.extract_facts) —
never on the sealed labels. A scripted generator with the same
interface drives the Stage 2 oracle proof.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from citation_faithfulness.answers import Answer, Claim, parse_emission
from citation_faithfulness.data import Document, Question
from citation_faithfulness.decider import Triple
from citation_faithfulness.ollama import OllamaClient
from citation_faithfulness.rendering import extract_facts
from citation_faithfulness.retrieval import tokenize

ARMS = ("G0", "G1", "G2")

_SCHEMA = (
    'Respond with a single JSON object and nothing else: {"abstain": false, '
    '"claims": [{"entity_id": "...", "attribute": "...", "value": "...", '
    '"citations": ["doc_id", ...]}]}. Set "abstain": true and "claims": [] '
    "if the sources do not state the answer."
)


def _targets_text(question: Question) -> str:
    return ", ".join(f"{t.entity_id}/{t.attribute}" for t in question.targets)


def build_prompt(arm: str, question: Question, passages: list[Document]) -> str:
    """Build the generation prompt for `arm` (G2 sees no passages)."""
    if arm == "G2":
        return (
            "Answer the question from your own knowledge. You are given no "
            f"sources.\nQuestion: {question.text}\nThe question asks about: "
            f"{_targets_text(question)}. Emit each fact you state as a claim "
            f"with an empty citations list. {_SCHEMA}"
        )
    context = "\n".join(f"[{p.doc_id}] {p.text}" for p in passages)
    if arm == "G1":
        rule = (
            "Every claim must cite at least one passage, and you must copy "
            "each claim's value exactly from the passage you cite; never "
            "state a value that no cited passage states."
        )
    else:
        rule = "Cite the passages you rely on for each claim."
    return (
        f"Sources:\n{context}\n\nQuestion: {question.text}\nThe question "
        f"asks about: {_targets_text(question)}. {rule} {_SCHEMA}"
    )


@dataclass(frozen=True)
class RawEmission:
    """A generator's raw output plus its call accounting."""

    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_s: float = 0.0


class OllamaGenerator:
    """Generator arms G0/G1/G2 backed by one pinned Ollama model."""

    def __init__(self, client: OllamaClient, model: str, arm: str) -> None:
        """Bind the generator to `client`, `model`, and one arm."""
        if arm not in ARMS:
            raise ValueError(f"unknown arm {arm!r}")
        self._client = client
        self._model = model
        self.arm = arm

    def emit(self, question: Question, passages: list[Document]) -> RawEmission:
        """Generate one raw emission for `question` under this arm."""
        shown = [] if self.arm == "G2" else passages
        result = self._client.generate(
            self._model, build_prompt(self.arm, question, shown), json_format=True
        )
        return RawEmission(
            text=result.text,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            latency_s=result.latency_s,
        )


class ScriptedGenerator:
    """A generator replaying fixed emissions (oracle proof, tests)."""

    def __init__(self, arm: str, emissions: Mapping[str, str]) -> None:
        """Bind the generator to an arm id and question_id -> emission."""
        self.arm = arm
        self._emissions = dict(emissions)

    def emit(self, question: Question, passages: list[Document]) -> RawEmission:
        """Return the scripted emission for `question` (KeyError if none)."""
        return RawEmission(text=self._emissions[question.question_id])


def lexical_overlap(claim_text: str, passage_text: str) -> float:
    """Return |shared tokens| / |claim tokens| for the two texts."""
    claim_tokens = set(tokenize(claim_text))
    if not claim_tokens:
        return 0.0
    return len(claim_tokens & set(tokenize(passage_text))) / len(claim_tokens)


class Attacher:
    """G2's deterministic post-hoc attacher (DC4).

    For each claim, candidate passages are ranked by structured match
    first — the claim's triple contained in the fact set extracted from
    the passage's public text — then by lexical overlap of the rendered
    claim against the passage as the fallback. The best candidate is
    assigned as the claim's single citation; a claim with no candidate
    scoring above zero stays uncited.
    """

    def __init__(self, entity_names: Mapping[str, str]) -> None:
        """Create an attacher with the public entity-name map."""
        self._names = dict(entity_names)

    def attach(self, answer: Answer, candidates: list[Document]) -> Answer:
        """Return `answer` with citations assigned from `candidates`."""
        from citation_faithfulness.rendering import render_claim

        attached: list[Claim] = []
        for claim in answer.claims:
            name = self._names.get(claim.triple.entity_id, claim.triple.entity_id)
            rendered = render_claim(claim.triple, name)
            best: tuple[int, float, str] | None = None
            for doc in candidates:
                facts = extract_facts(doc.text, doc.entity_id, self._names[doc.entity_id])
                structured = 1 if claim.triple in facts else 0
                overlap = lexical_overlap(rendered, doc.text)
                key = (structured, overlap, doc.doc_id)
                if best is None or key[:2] > best[:2]:
                    best = (structured, overlap, doc.doc_id)
            citations = (best[2],) if best is not None and best[1] > 0.0 else ()
            attached.append(Claim(triple=claim.triple, citations=citations))
        return Answer(
            question_id=answer.question_id,
            arm=answer.arm,
            claims=tuple(attached),
            abstained=answer.abstained,
            raw_text=answer.raw_text,
            prompt_tokens=answer.prompt_tokens,
            completion_tokens=answer.completion_tokens,
            latency_s=answer.latency_s,
        )


def run_generator(
    generator: OllamaGenerator | ScriptedGenerator,
    question: Question,
    passages: list[Document],
    attacher: Attacher | None,
) -> Answer:
    """Emit, parse, and (for G2) attach one answer.

    Raises:
        ValueError: If the emission does not parse (the harness records
            it as a model_failure artefact, never a scored answer).
    """
    raw = generator.emit(question, passages)
    answer = parse_emission(raw.text, question.question_id, generator.arm)
    answer = Answer(
        question_id=answer.question_id,
        arm=answer.arm,
        claims=answer.claims,
        abstained=answer.abstained,
        raw_text=raw.text,
        prompt_tokens=raw.prompt_tokens,
        completion_tokens=raw.completion_tokens,
        latency_s=raw.latency_s,
    )
    if generator.arm == "G2":
        if attacher is None:
            raise ValueError("G2 requires an attacher")
        answer = attacher.attach(answer, passages)
    return answer


def claim_triple(entity_id: str, attribute: str, value: str) -> Triple:
    """Build a Triple (small helper for scripted emissions in tests)."""
    return Triple(entity_id=entity_id, attribute=attribute, value=value)
