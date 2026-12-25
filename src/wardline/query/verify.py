"""Citation verification (report 5.5 step 8, the primary anti-hallucination
control): every sentence in the synthesized answer must cite at least one
real, retrieved source ID. Sentences whose citations don't resolve to a
source actually in context are dropped, not silently trusted.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_CITATION_RE = re.compile(r"\[([\w\-]+)\]")
# Smaller models often copy the source markup (`[source id="c1"]`, `[id="c1"]`)
# instead of writing `[c1]`; read it as the same citation. The id is still
# checked below.
# Anything after the id must start with a separator, so the id and the rest
# can't overlap, and it stops at the next `[`: both kept matching linear on
# unclosed tags (`[id=----`, or many `[id=- ` in a row).
_SOURCE_TAG_RE = re.compile(
    r'\[\s*(?:source\s+)?id\s*=\s*"?([\w\-]+)"?(?:[\s,;][^\[\]]*)?\]', re.IGNORECASE
)
_LEADING_CITATIONS_RE = re.compile(r"(?:\s*\[[\w\-]+\])+")
# A list item's marker ("1. ", "- ", "* "), kept with the item instead of being
# read as a sentence of its own.
_LIST_MARKER_RE = re.compile(r"^\s*(?:\d{1,3}[.)]|[-*\u2022])\s+")


def _split_sentences(text: str) -> list[str]:
    """Split into sentences. Citations written after a full stop
    (`... Gebbia. [c1] Next sentence.`) belong to the sentence before."""
    sentences: list[str] = []
    for part in (s.strip() for s in _SENTENCE_SPLIT_RE.split(text)):
        lead = _LEADING_CITATIONS_RE.match(part)
        if sentences and lead:
            sentences[-1] = f"{sentences[-1]} {lead.group(0).strip()}"
            part = part[lead.end() :].strip()
        if part:
            sentences.append(part)
    return sentences


@dataclass
class Claim:
    id: str
    text: str
    supported_by: list[str]


@dataclass
class VerifiedAnswer:
    text: str
    claims: list[Claim] = field(default_factory=list)
    confidence: float = 0.0
    insufficient_evidence: bool = False


def verify_citations(raw_answer: str, valid_source_ids: set[str]) -> VerifiedAnswer:
    if not raw_answer.strip():
        return VerifiedAnswer(text="", insufficient_evidence=True)

    # Checked line by line, so a numbered or bulleted list keeps its markers
    # and line breaks. An uncited sentence is still dropped wherever it is.
    total = 0
    kept_lines: list[str] = []
    claims: list[Claim] = []

    for line in _SOURCE_TAG_RE.sub(r"[\1]", raw_answer).splitlines():
        marker = _LIST_MARKER_RE.match(line)
        prefix = marker.group(0).strip() + " " if marker else ""
        sentences = _split_sentences(line[marker.end() :] if marker else line)
        total += len(sentences)
        kept: list[str] = []
        for sentence in sentences:
            cited_ids = [cid for cid in _CITATION_RE.findall(sentence) if cid in valid_source_ids]
            if not cited_ids:
                continue
            kept.append(sentence)
            claims.append(Claim(id=f"c{len(claims) + 1}", text=sentence, supported_by=cited_ids))
        if kept:
            kept_lines.append(prefix + " ".join(kept))

    if not kept_lines:
        return VerifiedAnswer(text="", insufficient_evidence=True)

    confidence = len(claims) / total if total else 0.0
    return VerifiedAnswer(
        text="\n".join(kept_lines),
        claims=claims,
        confidence=confidence,
        insufficient_evidence=False,
    )
