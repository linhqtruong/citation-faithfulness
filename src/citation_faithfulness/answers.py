"""Answer records and the structured-emission parser (SPEC DC1).

A generator emits one JSON object: ``{"abstain": bool, "claims":
[{"entity_id", "attribute", "value", "citations": [doc_id, ...]}]}``.
The parser turns that text into an :class:`Answer` of structured
claims; prose is rendered from the claims by template (rendering.py),
never the other way round, so no model ever segments text (SPEC
section 1). Parse failures raise ValueError: the harness records them
as model_failure artefacts, never as scored answers.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, cast

from citation_faithfulness.decider import Triple


@dataclass(frozen=True)
class Claim:
    """One emitted claim: a triple plus its cited document ids."""

    triple: Triple
    citations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        """Serialise to the saved-answer JSON shape."""
        return {
            "entity_id": self.triple.entity_id,
            "attribute": self.triple.attribute,
            "value": self.triple.value,
            "citations": list(self.citations),
        }

    @staticmethod
    def from_dict(record: dict[str, Any]) -> Claim:
        """Deserialise from the saved-answer JSON shape."""
        return Claim(
            triple=Triple(
                entity_id=str(record["entity_id"]),
                attribute=str(record["attribute"]),
                value=str(record["value"]),
            ),
            citations=tuple(str(c) for c in cast("list[Any]", record["citations"])),
        )


@dataclass(frozen=True)
class Answer:
    """One saved answer: the unit checkers and scorers consume.

    Attributes:
        question_id: The question answered.
        arm: Generator arm id ("G0", "G1", "G2", or a scripted id).
        claims: The emitted claims, in emission order.
        abstained: True iff the emission declared abstention (scoring
            derives correctness from the claims themselves, DC6; this
            flag is provenance, not the verdict).
        raw_text: The generator's raw emission text (provenance).
        prompt_tokens: Prompt tokens of the generation call (0 for
            scripted generators).
        completion_tokens: Completion tokens of the generation call.
        latency_s: Wall-clock seconds of the generation call.
    """

    question_id: str
    arm: str
    claims: tuple[Claim, ...]
    abstained: bool
    raw_text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_s: float = 0.0

    def pairs(self) -> list[tuple[Claim, str]]:
        """Return every (claim, cited doc_id) pair, in emission order."""
        return [(claim, doc_id) for claim in self.claims for doc_id in claim.citations]

    def to_dict(self) -> dict[str, Any]:
        """Serialise to the saved-answer JSON shape."""
        return {
            "question_id": self.question_id,
            "arm": self.arm,
            "claims": [c.to_dict() for c in self.claims],
            "abstained": self.abstained,
            "raw_text": self.raw_text,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "latency_s": self.latency_s,
        }

    @staticmethod
    def from_dict(record: dict[str, Any]) -> Answer:
        """Deserialise from the saved-answer JSON shape."""
        return Answer(
            question_id=str(record["question_id"]),
            arm=str(record["arm"]),
            claims=tuple(
                Claim.from_dict(cast("dict[str, Any]", c))
                for c in cast("list[Any]", record["claims"])
            ),
            abstained=bool(record["abstained"]),
            raw_text=str(record.get("raw_text", "")),
            prompt_tokens=int(record.get("prompt_tokens", 0)),
            completion_tokens=int(record.get("completion_tokens", 0)),
            latency_s=float(record.get("latency_s", 0.0)),
        )


def parse_emission(text: str, question_id: str, arm: str) -> Answer:
    """Parse one structured emission into an Answer.

    Args:
        text: The generator's raw output; a single JSON object,
            optionally wrapped in a markdown code fence.
        question_id: The question the emission answers.
        arm: The generator arm id to stamp on the answer.

    Returns:
        The parsed Answer (citations may be empty per claim; an
        abstaining emission has no claims).

    Raises:
        ValueError: On any malformed emission: not a JSON object,
            missing fields, or a claim that is not a well-formed
            (entity_id, attribute, value, citations) record.
    """
    body = text.strip()
    if body.startswith("```"):
        lines = body.splitlines()
        body = "\n".join(lines[1:-1] if lines[-1].startswith("```") else lines[1:])
    try:
        parsed: Any = json.loads(body)
    except json.JSONDecodeError as exc:
        raise ValueError(f"emission is not JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValueError("emission is not a JSON object")
    record = cast("dict[str, Any]", parsed)
    raw_claims = record.get("claims", [])
    if not isinstance(raw_claims, list):
        raise ValueError("emission claims field is not a list")
    claims: list[Claim] = []
    for item in raw_claims:
        if not isinstance(item, dict):
            raise ValueError("emission claim is not an object")
        claim_record = cast("dict[str, Any]", item)
        for field in ("entity_id", "attribute", "value"):
            if not isinstance(claim_record.get(field), str) or not claim_record[field]:
                raise ValueError(f"emission claim lacks a string {field}")
        citations = claim_record.get("citations", [])
        if not isinstance(citations, list) or not all(isinstance(c, str) for c in citations):
            raise ValueError("emission claim citations is not a list of strings")
        claims.append(
            Claim(
                triple=Triple(
                    entity_id=str(claim_record["entity_id"]),
                    attribute=str(claim_record["attribute"]),
                    value=str(claim_record["value"]),
                ),
                citations=tuple(citations),
            )
        )
    return Answer(
        question_id=question_id,
        arm=arm,
        claims=tuple(claims),
        abstained=bool(record.get("abstain", False)),
        raw_text=text,
    )
