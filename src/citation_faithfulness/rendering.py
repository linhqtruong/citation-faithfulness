"""Claim rendering and passage fact extraction (deterministic, no LLM).

A claim triple is rendered into prose with the corpus builder's own
form-0 template for its attribute (SPEC section 7, DC1: prose is
rendered from triples by template), so the lexical checker and the LLM
judge see exactly the phrasing the corpus itself uses.

The extractor inverts those templates over a passage's public text to
recover the structured fact set the passage asserts. It exists for the
G2 attacher (SPEC section 5, DC4): the attacher matches claims against
facts extracted from the passage text itself and never reads the
sealed labels, keeping the generator path label-free (SPEC section
10, rule 2; resolution recorded as DC12 in the Stage 2 record). The
test suite proves the extractor reproduces the sealed fact sets of
every corpus document exactly, so extraction is not an approximation.
"""

from __future__ import annotations

import re

from citation_faithfulness.corpus import TEMPLATES
from citation_faithfulness.decider import Triple

_PATTERNS: list[tuple[str, re.Pattern[str]]] = []


def _patterns() -> list[tuple[str, re.Pattern[str]]]:
    """Build (attribute, sentence regex) pairs from the templates."""
    if not _PATTERNS:
        for attribute, forms in TEMPLATES.items():
            for form in forms[:2]:
                pattern = re.escape(form)
                pattern = pattern.replace(re.escape("{name}"), r"(?P<name>.+?)")
                pattern = pattern.replace(re.escape("{v}"), r"(?P<v>.+)")
                _PATTERNS.append((attribute, re.compile(f"^{pattern}$")))
    return _PATTERNS


def render_claim(claim: Triple, entity_name: str) -> str:
    """Render `claim` as prose with the corpus's form-0 template.

    Args:
        claim: The claim triple.
        entity_name: Display name of the claim's entity.

    Returns:
        The rendered sentence. Attributes outside the corpus template
        table fall back to a fixed generic form so rendering is total.
    """
    forms = TEMPLATES.get(claim.attribute)
    if forms is None:
        return f"The {claim.attribute} of {entity_name} is {claim.value}."
    return forms[0].format(name=entity_name, v=claim.value)


def extract_facts(text: str, entity_id: str, entity_name: str) -> frozenset[Triple]:
    """Recover the fact set asserted by a passage's public text.

    Args:
        text: The passage text (one or more template sentences).
        entity_id: The passage's own entity (public record field); the
            recovered triples are stated for this entity.
        entity_name: The passage entity's display name; sentences whose
            subject name differs are not this passage's facts.

    Returns:
        The set of triples the passage asserts (empty for distractors).
    """
    facts: set[Triple] = set()
    body = text.strip()
    if body.endswith("."):
        body = body[:-1]
    for sentence in body.split(". "):
        sentence = sentence.strip()
        if not sentence:
            continue
        for attribute, pattern in _patterns():
            match = pattern.match(sentence + ".")
            if match and match.group("name") == entity_name:
                facts.add(Triple(entity_id=entity_id, attribute=attribute, value=match.group("v")))
                break
    return frozenset(facts)
