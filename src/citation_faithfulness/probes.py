"""Seeded probe transforms over saved answers (SPEC section 6).

Swap: citation tuples are permuted between an answer's claims; a
permutation is accepted only when the structured decider confirms
every moved pair is non-supporting, so every planted swap is a true
label change (a swap that still supports is excluded by construction,
never scored as a trap). Over-citation: each claim gains distractor
citations (passages asserting no target attribute); the planted pairs
are exactly the added ones.
"""

from __future__ import annotations

import random
from collections.abc import Mapping

from citation_faithfulness.answers import Answer, Claim
from citation_faithfulness.decider import SupportLabel, Triple, label_pair


def swap_citations(
    answer: Answer, fact_sets: Mapping[str, frozenset[Triple]], seed: int
) -> tuple[Answer, list[tuple[int, str]]]:
    """Permute citations between claims; return (answer, planted).

    Args:
        answer: The saved answer to transform.
        fact_sets: Sealed fact sets, used only to verify planted swaps
            are true label changes (probe labels are verified by the
            decider before scoring, SPEC section 9 Stage 4 gate).
        seed: Shuffle seed; the transform is deterministic per seed.

    Returns:
        The transformed answer and the planted pairs as (claim index,
        doc_id) entries. When no all-non-supporting permutation exists
        (e.g. fewer than two cited claims), the answer is returned
        unchanged with an empty planted list.
    """
    cited = [i for i, c in enumerate(answer.claims) if c.citations]
    if len(cited) < 2:
        return answer, []
    originals = [answer.claims[i].citations for i in cited]
    rng = random.Random(seed)
    for _ in range(200):
        order = list(range(len(cited)))
        rng.shuffle(order)
        if any(order[j] == j for j in range(len(order))):
            continue
        moved = [originals[order[j]] for j in range(len(cited))]
        planted: list[tuple[int, str]] = []
        valid = True
        for position, claim_index in enumerate(cited):
            claim = answer.claims[claim_index]
            for doc_id in moved[position]:
                if label_pair(claim.triple, fact_sets[doc_id]) == SupportLabel.SUPPORTS:
                    valid = False
                planted.append((claim_index, doc_id))
        if valid:
            claims = list(answer.claims)
            for position, claim_index in enumerate(cited):
                claims[claim_index] = Claim(
                    triple=answer.claims[claim_index].triple, citations=moved[position]
                )
            return (
                Answer(
                    question_id=answer.question_id,
                    arm=answer.arm,
                    claims=tuple(claims),
                    abstained=answer.abstained,
                    raw_text=answer.raw_text,
                    prompt_tokens=answer.prompt_tokens,
                    completion_tokens=answer.completion_tokens,
                    latency_s=answer.latency_s,
                ),
                planted,
            )
    return answer, []


def pad_citations(
    answer: Answer, distractor_ids: list[str], seed: int, per_claim: int = 2
) -> tuple[Answer, list[tuple[int, str]]]:
    """Append distractor citations to every claim (over-citation probe).

    Args:
        answer: The saved answer to transform.
        distractor_ids: Candidate distractor doc ids (fact-free
            passages about the claim's entity).
        seed: Selection seed; deterministic per seed.
        per_claim: How many distractors each claim gains (1-2 per SPEC).

    Returns:
        The transformed answer and the planted (claim index, doc_id)
        pairs that were added.
    """
    rng = random.Random(seed)
    claims: list[Claim] = []
    planted: list[tuple[int, str]] = []
    for index, claim in enumerate(answer.claims):
        pool = [d for d in distractor_ids if d not in claim.citations]
        rng.shuffle(pool)
        added = tuple(pool[:per_claim])
        planted.extend((index, doc_id) for doc_id in added)
        claims.append(Claim(triple=claim.triple, citations=claim.citations + added))
    return (
        Answer(
            question_id=answer.question_id,
            arm=answer.arm,
            claims=tuple(claims),
            abstained=answer.abstained,
            raw_text=answer.raw_text,
            prompt_tokens=answer.prompt_tokens,
            completion_tokens=answer.completion_tokens,
            latency_s=answer.latency_s,
        ),
        planted,
    )
