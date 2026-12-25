"""LLM client abstraction for the query/agent planes.

`settings.llm_client_mode` selects the implementation: "mock" (default in
this environment — no LLM_API_KEY is configured) or "live" (real calls to
`settings.llm_provider`'s API). Both implement the same Protocol so
query/pipeline.py and agent/loop.py never know which one they're talking to.
"""

from __future__ import annotations

import json
import re
from typing import Protocol

from wardline.common.config import get_settings
from wardline.common.logging import get_logger
from wardline.query.prompts import (
    DECOMPOSITION_PROMPT,
    SYSTEM_SYNTHESIS,
    build_synthesis_user_message,
)

logger = get_logger(__name__)


class SubQuestion:
    def __init__(self, q: str, route: str):
        self.q = q
        self.route = route


class LLMClient(Protocol):
    def decompose(self, question: str) -> list[SubQuestion]: ...
    def synthesize(self, question: str, sources: list[dict]) -> str: ...
    def next_action(self, question: str, history: list[dict]) -> dict:
        """Agent loop (report 5.8): given the question and prior
        {tool, args, result} steps, return the next {"tool": ..., "args": ...}
        to take. Tool set: search_text | graph_lookup | resolve_entity | finish."""


# Relationship-style keywords route to "both" (text + graph) even in mock mode,
# so Phase 5's graph_lookup gets exercised without needing a live LLM.
_RELATIONSHIP_HINTS = re.compile(
    r"\b(founders?|founded|co-?founded?|subsidiary|acquir|owns?|parent company|relationship|related to)\b",
    re.IGNORECASE,
)


class MockLLMClient:
    """Deterministic, no-network synthesizer used when LLM_CLIENT_MODE=mock.

    Not a stub that returns a canned string — it does real extractive work
    over whatever sources retrieval actually found, so the query pipeline's
    plumbing (citation verification, audit logging, response shaping) is
    exercised meaningfully without requiring a real API key.
    """

    def decompose(self, question: str) -> list[SubQuestion]:
        route = "both" if _RELATIONSHIP_HINTS.search(question) else "text"
        return [SubQuestion(q=question, route=route)]

    def synthesize(self, question: str, sources: list[dict]) -> str:
        picked = _pick_sentences(question, sources)
        if not picked:
            return "The provided sources do not answer this question."
        # The citation bracket must sit *before* the sentence-ending period:
        # verify.py splits sentences on `[.!?]\s+`, so "sentence. [id]" puts the
        # split between "." and "[", shifting every citation onto the next
        # sentence. "sentence [id]." keeps the id inside its own sentence.
        return " ".join(f"{text.rstrip('.!?')} [{sid}]." for text, sid in picked)

    def next_action(self, question: str, history: list[dict]) -> dict:
        # A real, if scripted, multi-step trajectory: search text first, then
        # check the graph, then finish citing whatever was actually gathered —
        # not a canned string, so the loop's budget/dedup/citation-enforcement
        # logic gets genuinely exercised.
        if len(history) == 0:
            return {"tool": "search_text", "args": {"query": question, "k": 8}}
        if len(history) == 1:
            return {"tool": "graph_lookup", "args": {"entity": question, "hops": 1}}

        gathered: list[dict] = []
        for step in history:
            result = step.get("result")
            items = result if isinstance(result, list) else [result]
            for item in items:
                if isinstance(item, dict) and item.get("id"):
                    gathered.append(item)

        if not gathered:
            return {"tool": "finish", "args": {"answer": "", "citations": []}}
        answer = self.synthesize(question, gathered[:5])
        return {
            "tool": "finish",
            "args": {"answer": answer, "citations": [g["id"] for g in gathered[:5]]},
        }


# --- keyless answers: pick whole sentences that match the question ---------------
# verify.py keeps only sentences that carry a citation, so the keyless answer is
# built from whole source sentences, one citation each. Cutting a chunk at a
# fixed length left only its last fragment after verification.
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|\n+")
_WORD_RE = re.compile(r"[a-z0-9]+")
_FOOTNOTE_RE = re.compile(r"\[(?:\d+|[a-z]|note \d+|citation needed)\]")
_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "did",
        "do",
        "does",
        "for",
        "from",
        "had",
        "has",
        "have",
        "how",
        "in",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "that",
        "the",
        "their",
        "them",
        "they",
        "this",
        "to",
        "was",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "whom",
        "whose",
        "why",
        "with",
        "you",
        "your",
        "about",
        "into",
        "than",
        "then",
        "there",
        "these",
        "those",
        "can",
        "could",
        "would",
        "should",
        "will",
    }
)
_MAX_SENTENCES = 3


def _terms(text: str) -> set[str]:
    # A 5-letter prefix stands in for a stem: founded, founder and founding all match.
    return {w[:5] for w in _WORD_RE.findall(text.lower()) if w not in _STOPWORDS and len(w) > 1}


def _is_prose(sentence: str) -> bool:
    words = sentence.split()
    if not 5 <= len(words) <= 60:
        return False
    if sentence.count("|") >= 2:  # table rows (infoboxes, wikitables)
        return False
    if re.match(r"^\W*\^", sentence):  # reference-list markers such as "^ a b"
        return False
    if sentence[:1] in "\"\u201c'\u2018":  # quoted titles from reference lists
        return False
    letters = sum(c.isalpha() for c in sentence)
    return letters >= 0.6 * len(sentence.replace(" ", ""))


def _pick_sentences(question: str, sources: list[dict]) -> list[tuple[str, str]]:
    wanted = _terms(question)
    if not wanted:
        return []
    need = max(1, -(-len(wanted) // 2))  # at least half the question's key words
    scored: list[tuple[tuple[int, int, int], str, str]] = []
    for rank, src in enumerate(sources):
        # Footnotes go first: "Tallinn.[4] It moved" only splits once "[4]" is gone.
        text = _FOOTNOTE_RE.sub("", src.get("text") or "").strip()
        for n, raw in enumerate(_SENTENCE_RE.split(text)):
            sentence = " ".join(raw.split())
            if not _is_prose(sentence):
                continue
            hits = len(wanted & _terms(sentence))
            if hits >= need:
                # More key words first, then the better-ranked source, then earlier in it.
                scored.append(((-hits, rank, n), sentence, src["id"]))
    scored.sort()
    # Only sentences that match as many key words as the best one: an answer, not background.
    best = scored[0][0][0] if scored else 0
    scored = [x for x in scored if x[0][0] == best]
    picked: list[tuple[str, str]] = []
    seen: set[str] = set()
    for _, sentence, sid in scored:
        if sentence.lower() in seen:
            continue
        seen.add(sentence.lower())
        picked.append((sentence, sid))
        if len(picked) == _MAX_SENTENCES:
            break
    return picked


class AnthropicLLMClient:
    """Live LLM client, Anthropic backend. Requires LLM_API_KEY
    (LLM_CLIENT_MODE=live, LLM_PROVIDER=anthropic — the default and, for
    now, only implemented provider)."""

    def __init__(self):
        import anthropic

        settings = get_settings()
        self._model = settings.llm_model
        self._client = anthropic.Anthropic(api_key=settings.llm_api_key)

    def decompose(self, question: str) -> list[SubQuestion]:
        response = self._client.messages.create(
            model=self._model,
            max_tokens=1024,
            system=DECOMPOSITION_PROMPT,
            messages=[{"role": "user", "content": question}],
        )
        text = next((b.text for b in response.content if b.type == "text"), "{}")
        try:
            payload = json.loads(_strip_code_fence(text))
            return [SubQuestion(q=sq["q"], route=sq["route"]) for sq in payload["subquestions"]]
        except (json.JSONDecodeError, KeyError) as exc:
            logger.error("llm.decompose_parse_failed", error=str(exc), raw=text[:500])
            return [SubQuestion(q=question, route="text")]

    def synthesize(self, question: str, sources: list[dict]) -> str:
        user_message = build_synthesis_user_message(question, sources)
        response = self._client.messages.create(
            model=self._model,
            max_tokens=2048,
            system=SYSTEM_SYNTHESIS,
            messages=[{"role": "user", "content": user_message}],
        )
        if response.stop_reason == "refusal":
            logger.error("llm.synthesis_refused")
            return "The model declined to answer this question."
        return next((b.text for b in response.content if b.type == "text"), "")

    def next_action(self, question: str, history: list[dict]) -> dict:
        from wardline.agent.prompts import AGENT_SYSTEM_PROMPT, build_agent_user_message

        response = self._client.messages.create(
            model=self._model,
            max_tokens=1024,
            system=AGENT_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": build_agent_user_message(question, history)}],
        )
        if response.stop_reason == "refusal":
            return {
                "tool": "finish",
                "args": {"answer": "The model declined to answer.", "citations": []},
            }
        text = next((b.text for b in response.content if b.type == "text"), "{}")
        try:
            return json.loads(_strip_code_fence(text))
        except json.JSONDecodeError as exc:
            logger.error("llm.next_action_parse_failed", error=str(exc), raw=text[:500])
            return {"tool": "finish", "args": {"answer": "", "citations": []}}


def _strip_code_fence(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```[a-zA-Z]*\n?", "", stripped)
        stripped = re.sub(r"```$", "", stripped.strip())
    return stripped


def get_llm_client() -> LLMClient:
    settings = get_settings()
    if settings.llm_client_mode != "live":
        return MockLLMClient()
    if settings.llm_provider == "anthropic":
        return AnthropicLLMClient()
    raise ValueError(f"unsupported LLM_PROVIDER: {settings.llm_provider!r}")
