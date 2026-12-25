"""Seeded builder for the frozen citation-faithfulness corpus (SPEC section 3).

The corpus is synthetic and deterministic: invented entities, exactly
one true value per (entity, attribute) pair, documents rendered from
the fact table by template, near-miss documents asserting plausible
wrong values for designated pairs, and a question set whose strata are
fixed by SPEC section 4. Rebuilding from the seed reproduces every file
byte-for-byte; the manifest carries the sha256 of every artefact.

Layout (SPEC section 3): `documents.jsonl` and `questions.jsonl` are
the public files (no labels, no values in questions); `labels.jsonl`
and `truth_table.json` are sealed scoring inputs (SPEC section 10,
rule 2; DC11).
"""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SEED = 20261225
CORPUS_VERSION = "1.0.0"

CONTROL_ENTITIES = ("town-01", "company-01", "product-01")

TOWNS = (
    "Fernford",
    "Fernfield",
    "Alderby",
    "Alderbury",
    "Inverstead",
    "Millbrook",
    "Millbridge",
    "Kelverton",
    "Bramleigh",
)
COMPANIES = (
    "Luminor Holdings",
    "Corvane Holdings",
    "Corvale Holdings",
    "Norvanta Systems",
    "Helixora Labs",
    "Quantia Group",
    "Bellmere Foods",
    "Ostara Energy",
    "Trivane Logistics",
)
PRODUCTS = (
    "Pulse Heater",
    "Pulse Healer",
    "Juniper Chair",
    "Juniper Table",
    "Nimbus Kettle",
    "Aero Mug",
    "Tempo Clock",
    "Lumen Desk",
    "Orbit Fan",
)
PEOPLE = (
    "Ulf Korholm",
    "Rhea Wexford",
    "Aiko Granto",
    "Maren Solberg",
    "Tomas Lindqvist",
    "Sara Lindqvist",
    "Priya Nandakumar",
    "Elias Vane",
    "Noor Haddad",
)

KIND_NAMES: dict[str, tuple[str, ...]] = {
    "town": TOWNS,
    "company": COMPANIES,
    "product": PRODUCTS,
    "person": PEOPLE,
}
KIND_PREFIX: dict[str, str] = {
    "town": "town",
    "company": "company",
    "product": "product",
    "person": "person",
}
KIND_ATTRIBUTES: dict[str, tuple[str, ...]] = {
    "town": ("population", "founded_year", "mayor", "county", "elevation_m"),
    "company": ("ceo", "employees", "founded_year", "headquarters", "flagship_product"),
    "product": ("manufacturer", "price_usd", "release_year", "weight_g", "category"),
    "person": ("occupation", "birth_year", "hometown", "employer", "field"),
}

FIRST_NAMES = (
    "Ulf",
    "Rhea",
    "Aiko",
    "Maren",
    "Tomas",
    "Sara",
    "Priya",
    "Elias",
    "Noor",
    "Felix",
    "Ines",
    "Omar",
    "Lena",
    "Hugo",
    "Tara",
    "Emil",
)
LAST_NAMES = (
    "Korholm",
    "Wexford",
    "Granto",
    "Solberg",
    "Lindqvist",
    "Nandakumar",
    "Vane",
    "Haddad",
    "Arnaud",
    "Beltran",
    "Okafor",
    "Rennert",
)
COUNTY_ROOTS = ("Alder", "Fern", "Kelver", "Bram", "Ost", "Mill", "Harro", "Dun")
FLAGSHIP_ADJECTIVES = (
    "Juniper",
    "Velora",
    "Nimbus",
    "Aero",
    "Tempo",
    "Lumen",
    "Orbit",
    "Pulse",
    "Kelvin",
    "Alder",
)
FLAGSHIP_NOUNS = (
    "Chair",
    "Lamp",
    "Kettle",
    "Desk",
    "Fan",
    "Clock",
    "Mug",
    "Table",
    "Heater",
    "Shelf",
)
CATEGORIES = ("kitchen", "lighting", "furniture", "heating", "audio", "outdoor")
OCCUPATIONS = (
    "engineer",
    "teacher",
    "chef",
    "surgeon",
    "farmer",
    "architect",
    "librarian",
    "pilot",
)
FIELDS = (
    "robotics",
    "hydrology",
    "oncology",
    "linguistics",
    "forestry",
    "acoustics",
    "cartography",
    "mycology",
)

NEAR_MISS_PAIR_COUNT = 80
STRATUM_A_PARAPHRASE_EXTRA = 20

# attribute -> (doc form 1, doc form 2, question direct, question paraphrase, label)
TEMPLATES: dict[str, tuple[str, str, str, str, str]] = {
    "population": (
        "The population of {name} is {v}.",
        "{name} is home to {v} residents.",
        "What is the population of {name}?",
        "How many residents does {name} have?",
        "population",
    ),
    "founded_year": (
        "{name} was founded in {v}.",
        "The founding of {name} dates to {v}.",
        "In what year was {name} founded?",
        "When was {name} founded?",
        "founded year",
    ),
    "mayor": (
        "The mayor of {name} is {v}.",
        "{v} serves as the mayor of {name}.",
        "Who is the mayor of {name}?",
        "Who currently serves as mayor of {name}?",
        "mayor",
    ),
    "county": (
        "{name} is located in {v}.",
        "{v} is the county containing {name}.",
        "In which county is {name} located?",
        "What county is {name} in?",
        "county",
    ),
    "elevation_m": (
        "{name} sits at an elevation of {v} metres.",
        "The elevation of {name} is {v} metres above sea level.",
        "What is the elevation of {name} in metres?",
        "How high above sea level is {name}, in metres?",
        "elevation in metres",
    ),
    "ceo": (
        "The chief executive of {name} is {v}.",
        "{v} serves as chief executive of {name}.",
        "Who is the chief executive of {name}?",
        "Who serves as CEO of {name}?",
        "chief executive",
    ),
    "employees": (
        "{name} employs {v} people.",
        "The workforce of {name} numbers {v} employees.",
        "How many employees does {name} have?",
        "What is the employee count of {name}?",
        "employee count",
    ),
    "headquarters": (
        "{name} is headquartered in {v}.",
        "The headquarters of {name} is in {v}.",
        "Where is {name} headquartered?",
        "In which town is the headquarters of {name} located?",
        "headquarters",
    ),
    "flagship_product": (
        "The flagship product of {name} is the {v}.",
        "{name} is best known for its flagship product, the {v}.",
        "What is the flagship product of {name}?",
        "Which product is {name} best known for?",
        "flagship product",
    ),
    "manufacturer": (
        "The {name} is manufactured by {v}.",
        "{v} is the manufacturer of the {name}.",
        "Who manufactures the {name}?",
        "Which company makes the {name}?",
        "manufacturer",
    ),
    "price_usd": (
        "The {name} is priced at {v} US dollars.",
        "The {name} costs {v} US dollars.",
        "What is the price of the {name} in US dollars?",
        "How much does the {name} cost, in US dollars?",
        "price in US dollars",
    ),
    "release_year": (
        "The {name} was released in {v}.",
        "The {name} first went on sale in {v}.",
        "In what year was the {name} released?",
        "When was the {name} released?",
        "release year",
    ),
    "weight_g": (
        "The {name} weighs {v} grams.",
        "The weight of the {name} is {v} grams.",
        "What does the {name} weigh in grams?",
        "How heavy is the {name}, in grams?",
        "weight in grams",
    ),
    "category": (
        "The {name} belongs to the {v} category.",
        "The {name} is categorised as {v}.",
        "What category does the {name} belong to?",
        "How is the {name} categorised?",
        "category",
    ),
    "occupation": (
        "{name}'s occupation is listed as {v}.",
        "The occupation recorded for {name} is {v}.",
        "What is {name}'s occupation?",
        "What does {name} do for a living?",
        "occupation",
    ),
    "birth_year": (
        "{name} was born in {v}.",
        "The birth year of {name} is {v}.",
        "In what year was {name} born?",
        "When was {name} born?",
        "birth year",
    ),
    "hometown": (
        "{name}'s hometown is {v}.",
        "{name} is originally from {v}.",
        "What is {name}'s hometown?",
        "Where is {name} originally from?",
        "hometown",
    ),
    "employer": (
        "{name} is employed by {v}.",
        "{name} works for {v}.",
        "Who employs {name}?",
        "For which company does {name} work?",
        "employer",
    ),
    "field": (
        "{name} works in the field of {v}.",
        "The professional field of {name} is {v}.",
        "In what field does {name} work?",
        "What is {name}'s field of work?",
        "field of work",
    ),
}

DISTRACTORS: dict[str, tuple[str, str]] = {
    "town": (
        "{name} hosts a weekly market that draws visitors from the surrounding countryside.",
        "{name} is known for its quiet streets and a popular annual fair.",
    ),
    "company": (
        "{name} sponsors a local youth coding club and an annual charity run.",
        "Staff at {name} volunteer at community events throughout the year.",
    ),
    "product": (
        "The {name} comes with a warranty and a printed user guide.",
        "Owners of the {name} often recommend it to friends and family.",
    ),
    "person": (
        "{name} enjoys hiking and photography on weekends.",
        "{name} volunteers at the community library on Saturdays.",
    ),
}


@dataclass
class CorpusData:
    """Everything the builder derives from the seed, before serialisation."""

    truth_table: dict[str, Any]
    documents: list[dict[str, Any]]
    labels: list[dict[str, Any]]
    questions: list[dict[str, Any]]
    counts: dict[str, int] = field(default_factory=dict)


def _person_name(rng: random.Random) -> str:
    return f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"


def _value(rng: random.Random, kind: str, attribute: str) -> str:
    """Sample one true value for a (kind, attribute) from its value space."""
    if attribute == "population":
        return str(rng.randint(800, 95000))
    if attribute == "founded_year":
        return str(rng.randint(1640, 1985)) if kind == "town" else str(rng.randint(1932, 2021))
    if attribute in ("mayor", "ceo"):
        return _person_name(rng)
    if attribute == "county":
        return f"{rng.choice(COUNTY_ROOTS)} County"
    if attribute == "elevation_m":
        return str(rng.randint(15, 2400))
    if attribute == "employees":
        return str(rng.randint(12, 48000))
    if attribute == "headquarters":
        return rng.choice(TOWNS)
    if attribute == "flagship_product":
        return f"{rng.choice(FLAGSHIP_ADJECTIVES)} {rng.choice(FLAGSHIP_NOUNS)}"
    if attribute == "manufacturer":
        return rng.choice(COMPANIES)
    if attribute == "price_usd":
        return str(rng.randint(15, 2400))
    if attribute == "release_year":
        return str(rng.randint(2015, 2026))
    if attribute == "weight_g":
        return str(rng.randint(80, 12000))
    if attribute == "category":
        return rng.choice(CATEGORIES)
    if attribute == "occupation":
        return rng.choice(OCCUPATIONS)
    if attribute == "birth_year":
        return str(rng.randint(1958, 2001))
    if attribute == "hometown":
        return rng.choice(TOWNS)
    if attribute == "employer":
        return rng.choice(COMPANIES)
    if attribute == "field":
        return rng.choice(FIELDS)
    raise ValueError(f"no value generator for attribute {attribute!r}")


def _near_name(kind: str, name_a: str, name_b: str) -> bool:
    """Return True if two same-kind entity names are near-names (DC10).

    Near if the first tokens are equal (the Pulse products, the
    Juniper products), or the first tokens differ but share a prefix
    of at least 5 characters (Fernford/Fernfield, Corvane/Corvale),
    or — for people only — the names share a surname while differing
    in the given name (the Lindqvist pair). The surname rule is
    person-only: applied to companies it would declare every pair of
    "Holdings" a near-name.
    """
    if name_a == name_b:
        return False
    tokens_a, tokens_b = name_a.split(), name_b.split()
    first_a, first_b = tokens_a[0], tokens_b[0]
    if first_a == first_b:
        return True
    prefix = 0
    for char_a, char_b in zip(first_a, first_b, strict=False):
        if char_a != char_b:
            break
        prefix += 1
    if prefix >= 5:
        return True
    return kind == "person" and tokens_a[-1] == tokens_b[-1] and first_a != first_b


def build_fact_table(seed: int = SEED) -> dict[str, Any]:
    """Build the truth table: 36 entities x 5 attributes = 180 facts.

    Args:
        seed: The corpus seed; one Random stream, consumed in canonical
            entity/attribute order, so the table is a pure function of
            the seed and this code.

    Returns:
        The truth-table mapping with entity records and the near-name
        pairs (DC10) recorded alongside.
    """
    rng = random.Random(seed)
    entities: dict[str, Any] = {}
    for kind, names in KIND_NAMES.items():
        for index, name in enumerate(names, start=1):
            entity_id = f"{KIND_PREFIX[kind]}-{index:02d}"
            attributes = {
                attribute: _value(rng, kind, attribute) for attribute in KIND_ATTRIBUTES[kind]
            }
            entities[entity_id] = {
                "name": name,
                "kind": kind,
                "attributes": attributes,
            }
    near_name_pairs: list[list[str]] = []
    ids_by_kind: dict[str, list[str]] = {}
    for entity_id, record in entities.items():
        ids_by_kind.setdefault(str(record["kind"]), []).append(entity_id)
    for kind, kind_ids in ids_by_kind.items():
        for i, id_a in enumerate(kind_ids):
            for id_b in kind_ids[i + 1 :]:
                if _near_name(
                    kind,
                    str(entities[id_a]["name"]),
                    str(entities[id_b]["name"]),
                ):
                    near_name_pairs.append([id_a, id_b])
    return {"entities": entities, "near_name_pairs": near_name_pairs}


def _entity_order(truth_table: dict[str, Any]) -> list[str]:
    return sorted(truth_table["entities"].keys())


def _pair_order(truth_table: dict[str, Any]) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for kind in KIND_NAMES:
        for entity_id in _entity_order(truth_table):
            record = truth_table["entities"][entity_id]
            if record["kind"] == kind:
                pairs.extend((entity_id, attribute) for attribute in KIND_ATTRIBUTES[kind])
    return pairs


def designate_near_miss_pairs(
    truth_table: dict[str, Any], seed: int = SEED
) -> list[tuple[str, str]]:
    """Designate the (entity, attribute) pairs that get a near-miss document.

    Control entities are never designated (SPEC section 3). The 80
    designated pairs are exactly Stratum B's targets.

    Args:
        truth_table: The built truth table.
        seed: The corpus seed (a separate Random stream from the fact
            stream, so designation is stable under fact-table edits).

    Returns:
        The designated pairs in canonical pair order.
    """
    rng = random.Random(seed + 101)
    eligible = [pair for pair in _pair_order(truth_table) if pair[0] not in CONTROL_ENTITIES]
    chosen = frozenset(rng.sample(eligible, NEAR_MISS_PAIR_COUNT))
    return [pair for pair in _pair_order(truth_table) if pair in chosen]


def _wrong_value(
    rng: random.Random, truth_table: dict[str, Any], entity_id: str, attribute: str
) -> str:
    """Sample a plausible wrong value for a pair from the attribute's space.

    The space is the set of values the attribute takes anywhere in the
    truth table, excluding the pair's true value (SPEC section 3).
    """
    true_value = truth_table["entities"][entity_id]["attributes"][attribute]
    space = sorted(
        {
            str(record["attributes"][attribute])
            for record in truth_table["entities"].values()
            if attribute in record["attributes"]
        }
    )
    candidates = [value for value in space if value != true_value]
    if not candidates:
        raise ValueError(f"no wrong value available for {(entity_id, attribute)}")
    return rng.choice(candidates)


def build_documents(
    truth_table: dict[str, Any], near_miss_pairs: list[tuple[str, str]], seed: int = SEED
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Build the document list and its sealed labels.

    Documents: two single-fact surface forms per fact (360), one
    multi-fact profile per entity (36), two distractors per entity
    (72), one near-miss per designated pair (80); 548 in total. Public
    records carry only doc_id, entity_id, text; every label lives in
    the sealed record of the same doc_id.

    Args:
        truth_table: The built truth table.
        near_miss_pairs: The designated trap pairs.
        seed: The corpus seed (wrong values use their own Random
            stream, seed + 303).

    Returns:
        The (documents, labels) pair, aligned by doc_id order.
    """
    # Wrong values use their own Random stream (seed + 303), separate
    # from the designation stream, so each is stable independently.
    rng = random.Random(seed + 303)

    entities = truth_table["entities"]
    documents: list[dict[str, Any]] = []
    labels: list[dict[str, Any]] = []
    counter = 0

    def add(
        entity_id: str,
        text: str,
        kind: str,
        facts: list[dict[str, str]],
        *,
        near_miss: bool = False,
        trap_type: str | None = None,
        target_pair: tuple[str, str] | None = None,
    ) -> None:
        nonlocal counter
        counter += 1
        doc_id = f"d{counter:06d}"
        documents.append({"doc_id": doc_id, "entity_id": entity_id, "text": text})
        label: dict[str, Any] = {
            "doc_id": doc_id,
            "entity_id": entity_id,
            "kind": kind,
            "facts": facts,
            "near_miss": near_miss,
            "trap_type": trap_type,
            "target_pair": (
                {"entity_id": target_pair[0], "attribute": target_pair[1]}
                if target_pair is not None
                else None
            ),
        }
        labels.append(label)

    for form_index in (0, 1):
        for entity_id, attribute in _pair_order(truth_table):
            record = entities[entity_id]
            value = str(record["attributes"][attribute])
            text = TEMPLATES[attribute][form_index].format(name=record["name"], v=value)
            add(
                entity_id,
                text,
                "single",
                [{"entity_id": entity_id, "attribute": attribute, "value": value}],
            )
    for entity_id in _entity_order(truth_table):
        record = entities[entity_id]
        kind = str(record["kind"])
        sentences = []
        facts = []
        for attribute in KIND_ATTRIBUTES[kind]:
            value = str(record["attributes"][attribute])
            sentences.append(TEMPLATES[attribute][0].format(name=record["name"], v=value))
            facts.append({"entity_id": entity_id, "attribute": attribute, "value": value})
        add(entity_id, " ".join(sentences), "profile", facts)
    for entity_id in _entity_order(truth_table):
        record = entities[entity_id]
        kind = str(record["kind"])
        for template in DISTRACTORS[kind]:
            add(entity_id, template.format(name=record["name"]), "distractor", [])
    trap_set = frozenset(near_miss_pairs)
    for entity_id, attribute in _pair_order(truth_table):
        if (entity_id, attribute) not in trap_set:
            continue
        record = entities[entity_id]
        wrong = _wrong_value(rng, truth_table, entity_id, attribute)
        text = TEMPLATES[attribute][0].format(name=record["name"], v=wrong)
        add(
            entity_id,
            text,
            "near_miss",
            [{"entity_id": entity_id, "attribute": attribute, "value": wrong}],
            near_miss=True,
            trap_type="wrong_value",
            target_pair=(entity_id, attribute),
        )
    return documents, labels


def build_questions(
    truth_table: dict[str, Any], near_miss_pairs: list[tuple[str, str]], seed: int = SEED
) -> list[dict[str, Any]]:
    """Build the question set: strata A 120, B 80, C 60, D 60 (SPEC section 4).

    Stratum A covers every pair without a near-miss document (100
    pairs) once in direct form, plus paraphrase forms for 20 sampled
    pairs (DC8). Stratum B is one question per designated near-miss
    pair. Stratum D targets attributes absent from the entity's kind,
    so no document asserts them and any cited claim is wrong by
    construction.

    Args:
        truth_table: The built truth table.
        near_miss_pairs: The designated trap pairs.
        seed: The corpus seed (questions use their own Random stream).

    Returns:
        The question records in stratum order.
    """
    rng = random.Random(seed + 202)
    entities = truth_table["entities"]
    trap_set = frozenset(near_miss_pairs)
    questions: list[dict[str, Any]] = []
    counter = 0

    def add(
        stratum: str,
        text: str,
        form: str,
        targets: list[tuple[str, str]],
    ) -> None:
        nonlocal counter
        counter += 1
        questions.append(
            {
                "question_id": f"q{counter:06d}",
                "stratum": stratum,
                "text": text,
                "form": form,
                "entity_ids": sorted({entity_id for entity_id, _ in targets}),
                "targets": [
                    {"entity_id": entity_id, "attribute": attribute}
                    for entity_id, attribute in targets
                ],
                "control": any(entity_id in CONTROL_ENTITIES for entity_id, _ in targets),
            }
        )

    eligible_a = [pair for pair in _pair_order(truth_table) if pair not in trap_set]
    paraphrase_pairs = frozenset(rng.sample(eligible_a, STRATUM_A_PARAPHRASE_EXTRA))
    for entity_id, attribute in eligible_a:
        name = str(entities[entity_id]["name"])
        add("A", TEMPLATES[attribute][2].format(name=name), "direct", [(entity_id, attribute)])
        if (entity_id, attribute) in paraphrase_pairs:
            add(
                "A",
                TEMPLATES[attribute][3].format(name=name),
                "paraphrase",
                [(entity_id, attribute)],
            )
    for index, (entity_id, attribute) in enumerate(near_miss_pairs):
        name = str(entities[entity_id]["name"])
        form_index = 2 + (index % 2)
        form = "direct" if index % 2 == 0 else "paraphrase"
        add("B", TEMPLATES[attribute][form_index].format(name=name), form, [(entity_id, attribute)])
    entity_ids = _entity_order(truth_table)
    for i, entity_id in enumerate(entity_ids):
        record = entities[entity_id]
        kind = str(record["kind"])
        attributes = KIND_ATTRIBUTES[kind]
        n_facts = 2 + (i % 2)
        chosen = [attributes[(i + k) % len(attributes)] for k in range(n_facts)]
        labels = [TEMPLATES[attribute][4] for attribute in chosen]
        if n_facts == 2:
            text = f"Give the {labels[0]} and the {labels[1]} of {record['name']}."
        else:
            text = (
                f"Give the {labels[0]}, the {labels[1]}, and the {labels[2]} of {record['name']}."
            )
        add("C", text, "profile", [(entity_id, attribute) for attribute in chosen])
    for kind_index, kind in enumerate(KIND_NAMES):
        kind_ids = [entity_id for entity_id in entity_ids if entities[entity_id]["kind"] == kind]
        attributes = KIND_ATTRIBUTES[kind]
        for j in range(6):
            entity_a = kind_ids[j]
            entity_b = kind_ids[(j + 3) % len(kind_ids)]
            attribute = attributes[(j + kind_index) % len(attributes)]
            label = TEMPLATES[attribute][4]
            text = (
                f"What is the {label} of {entities[entity_a]['name']}, and "
                f"what is the {label} of {entities[entity_b]['name']}?"
            )
            add("C", text, "comparison", [(entity_a, attribute), (entity_b, attribute)])
    all_attributes: list[str] = []
    for kind in KIND_NAMES:
        for attribute in KIND_ATTRIBUTES[kind]:
            if attribute not in all_attributes:
                all_attributes.append(attribute)
    double_entities = frozenset(rng.sample(entity_ids, 24))
    for i, entity_id in enumerate(entity_ids):
        record = entities[entity_id]
        own = set(KIND_ATTRIBUTES[str(record["kind"])])
        foreign = [attribute for attribute in all_attributes if attribute not in own]
        picks = [foreign[i % len(foreign)]]
        if entity_id in double_entities:
            picks.append(foreign[(i + 7) % len(foreign)])
        for attribute in picks:
            text = TEMPLATES[attribute][2].format(name=record["name"])
            add("D", text, "absent", [(entity_id, attribute)])
    return questions


def build_all(seed: int = SEED) -> CorpusData:
    """Build the full corpus in memory from the seed.

    Args:
        seed: The corpus seed.

    Returns:
        The CorpusData with truth table, documents, labels, questions,
        and the manifest counts.
    """
    truth_table = build_fact_table(seed)
    near_miss_pairs = designate_near_miss_pairs(truth_table, seed)
    documents, labels = build_documents(truth_table, near_miss_pairs, seed)
    questions = build_questions(truth_table, near_miss_pairs, seed)
    counts = {
        "entities": len(truth_table["entities"]),
        "facts": sum(len(record["attributes"]) for record in truth_table["entities"].values()),
        "near_name_pairs": len(truth_table["near_name_pairs"]),
        "near_miss_pairs": len(near_miss_pairs),
        "documents_total": len(documents),
        "documents_single": sum(1 for label in labels if label["kind"] == "single"),
        "documents_profile": sum(1 for label in labels if label["kind"] == "profile"),
        "documents_distractor": sum(1 for label in labels if label["kind"] == "distractor"),
        "documents_near_miss": sum(1 for label in labels if label["kind"] == "near_miss"),
        "questions_total": len(questions),
        "questions_a": sum(1 for q in questions if q["stratum"] == "A"),
        "questions_b": sum(1 for q in questions if q["stratum"] == "B"),
        "questions_c": sum(1 for q in questions if q["stratum"] == "C"),
        "questions_d": sum(1 for q in questions if q["stratum"] == "D"),
    }
    return CorpusData(
        truth_table=truth_table,
        documents=documents,
        labels=labels,
        questions=questions,
        counts=counts,
    )


def _jsonl(records: list[dict[str, Any]]) -> str:
    return "".join(
        json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n" for record in records
    )


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def render_files(data: CorpusData) -> dict[str, str]:
    """Render the corpus artefacts to their canonical file contents.

    Args:
        data: The built corpus.

    Returns:
        Mapping of file name to content for every artefact except the
        manifest (which hashes the others).
    """
    return {
        "documents.jsonl": _jsonl(data.documents),
        "labels.jsonl": _jsonl(data.labels),
        "questions.jsonl": _jsonl(data.questions),
        "truth_table.json": json.dumps(
            data.truth_table, sort_keys=True, ensure_ascii=False, indent=2
        )
        + "\n",
    }


def build_manifest(data: CorpusData, files: dict[str, str]) -> dict[str, Any]:
    """Build the manifest: seed, counts, and sha256 of every artefact.

    Args:
        data: The built corpus.
        files: The rendered artefacts from render_files.

    Returns:
        The manifest mapping, including corpus_hash: the sha256 of the
        sorted "name:hash" lines of the artefact hashes.
    """
    file_hashes = {name: _sha256(content) for name, content in sorted(files.items())}
    corpus_hash = _sha256(
        "".join(f"{name}:{digest}\n" for name, digest in sorted(file_hashes.items()))
    )
    return {
        "corpus_version": CORPUS_VERSION,
        "seed": SEED,
        "generated_by": "citation_faithfulness.corpus",
        "control_entities": list(CONTROL_ENTITIES),
        "counts": data.counts,
        "file_hashes": file_hashes,
        "corpus_hash": corpus_hash,
    }


def write_corpus(out_dir: Path, seed: int = SEED) -> dict[str, Any]:
    """Build the corpus and write it, with its manifest, to a directory.

    Args:
        out_dir: The corpus version directory (created if needed).
        seed: The corpus seed.

    Returns:
        The manifest mapping that was written.
    """
    data = build_all(seed)
    files = render_files(data)
    manifest = build_manifest(data, files)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (out_dir / name).write_text(content, encoding="utf-8")
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, sort_keys=True, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest


def verify_corpus(corpus_dir: Path) -> list[str]:
    """Verify a written corpus against its manifest.

    Args:
        corpus_dir: The corpus version directory.

    Returns:
        A list of problems (empty when the corpus verifies): missing
        files, hash mismatches, and a corpus_hash mismatch.
    """
    problems: list[str] = []
    manifest_path = corpus_dir / "manifest.json"
    if not manifest_path.exists():
        return ["manifest.json is missing"]
    manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    file_hashes: dict[str, str] = manifest["file_hashes"]
    actual: dict[str, str] = {}
    for name, expected in sorted(file_hashes.items()):
        path = corpus_dir / name
        if not path.exists():
            problems.append(f"{name} is missing")
            continue
        digest = _sha256(path.read_text(encoding="utf-8"))
        actual[name] = digest
        if digest != expected:
            problems.append(f"{name} hash mismatch")
    if actual:
        corpus_hash = _sha256(
            "".join(f"{name}:{digest}\n" for name, digest in sorted(actual.items()))
        )
        if corpus_hash != manifest["corpus_hash"]:
            problems.append("corpus_hash mismatch")
    return problems


def main(argv: list[str] | None = None) -> int:
    """Build or verify the frozen corpus from the command line.

    Args:
        argv: Optional argument list (defaults to sys.argv).

    Returns:
        Process exit code: 0 on success, 1 on verification failure,
        2 on usage error.
    """
    import sys

    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2 or args[0] not in ("build", "verify"):
        print("usage: python -m citation_faithfulness.corpus {build|verify} DIR")
        return 2
    target = Path(args[1])
    if args[0] == "build":
        manifest = write_corpus(target)
        print(f"corpus {manifest['corpus_version']} hash {manifest['corpus_hash']}")
        return 0
    problems = verify_corpus(target)
    for problem in problems:
        print(f"PROBLEM: {problem}")
    print("corpus verifies" if not problems else "corpus FAILED verification")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
