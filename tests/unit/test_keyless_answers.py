"""Keyless answers (LLM_CLIENT_MODE=mock): built from whole source sentences that match
the question, each with its citation, so citation verification keeps all of them."""

from __future__ import annotations

from wardline.query.llm_client import MockLLMClient
from wardline.query.verify import verify_citations

# A made-up company in the shape of an ingested encyclopedia page: an infobox table,
# reference-list markers, and the answer well past the first 220 characters.
INFOBOX = (
    "| Lanternly, Inc. | | |---|---| | Type | Private | | Founded | March 2011 | "
    "| Founders | Mara Ilves Tomas Reed | | Headquarters | Tallinn, Estonia |"
)
ARTICLE = (
    "Lanternly is a service for booking guided night walks in old towns. "
    "It runs in forty cities across Europe and Asia, and most of its guides work part time. "
    "The company grew quickly after a feature in a travel magazine in 2013. "
    "Lanternly was founded in 2011 by Mara Ilves and Tomas Reed in Tallinn.[4] "
    "It moved its headquarters twice before settling in Tallinn again."
)
REFS = (
    '- ^ a b "Why did Lanternly leave Riga?". Baltic Business Weekly. 2015.\n'
    '"Meet the Lanternly founders who turned night walks into a business". Night Times. 2016.'
)

SOURCES = [
    {"id": "chunk_infobox", "text": INFOBOX},
    {"id": "chunk_refs", "text": REFS},
    {"id": "chunk_article", "text": ARTICLE},
]


def test_the_answer_is_the_sentence_that_names_the_founders():
    answer = MockLLMClient().synthesize("Who founded Lanternly?", SOURCES)
    assert (
        answer
        == "Lanternly was founded in 2011 by Mara Ilves and Tomas Reed in Tallinn [chunk_article]."
    )


def test_table_rows_reference_titles_and_footnotes_never_appear():
    answer = MockLLMClient().synthesize("Who founded Lanternly?", SOURCES)
    assert "|" not in answer and "^" not in answer and "[4]" not in answer


def test_every_sentence_survives_citation_verification():
    answer = MockLLMClient().synthesize("Who founded Lanternly?", SOURCES)
    verified = verify_citations(answer, {s["id"] for s in SOURCES})
    assert not verified.insufficient_evidence
    assert verified.confidence == 1.0
    assert verified.claims[0].supported_by == ["chunk_article"]


def test_a_question_the_sources_do_not_cover_is_insufficient_evidence():
    answer = MockLLMClient().synthesize("What is the boiling point of mercury?", SOURCES)
    assert verify_citations(answer, {s["id"] for s in SOURCES}).insufficient_evidence


def test_no_sources_is_insufficient_evidence():
    answer = MockLLMClient().synthesize("Who founded Lanternly?", [])
    assert verify_citations(answer, set()).insufficient_evidence


def test_at_most_three_sentences_and_no_duplicates():
    many = [
        {"id": f"c{i}", "text": "Lanternly was founded by two friends who liked walking at night."}
        for i in range(6)
    ]
    many.append(
        {
            "id": "c9",
            "text": "Lanternly was founded as a side project by a walking club in Tallinn.",
        }
    )
    answer = MockLLMClient().synthesize("Who founded Lanternly?", many)
    verified = verify_citations(answer, {s["id"] for s in many})
    assert len(verified.claims) == 2
