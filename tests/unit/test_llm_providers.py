"""Live LLM providers (#83): the OpenAI-compatible client for local model
servers, and provider selection. No network: httpx.MockTransport stands in
for the server."""

import json
from types import SimpleNamespace

import httpx
import pytest

from wardline.common.config import get_settings
from wardline.query import llm_client
from wardline.query.llm_client import OpenAICompatibleLLMClient, get_llm_client


@pytest.fixture
def local_settings(monkeypatch):
    monkeypatch.setenv("LLM_CLIENT_MODE", "live")
    monkeypatch.setenv("LLM_PROVIDER", "openai-compatible")
    monkeypatch.setenv("LLM_BASE_URL", "http://local-llm:11434/v1/")
    monkeypatch.setenv("LLM_MODEL", "qwen2.5:7b")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _server(reply, seen, finish_reason="stop"):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        body = {
            "choices": [
                {"message": {"role": "assistant", "content": reply}, "finish_reason": finish_reason}
            ]
        }
        return httpx.Response(200, json=body)

    return httpx.MockTransport(handler)


def test_synthesize_sends_system_and_user_to_chat_completions(local_settings):
    seen = []
    client = OpenAICompatibleLLMClient(
        transport=_server("Lanternly was founded in 2019 [a].", seen)
    )
    answer = client.synthesize(
        "When was Lanternly founded?", [{"id": "a", "text": "Lanternly was founded in 2019."}]
    )
    assert answer == "Lanternly was founded in 2019 [a]."
    request = seen[0]
    assert str(request.url) == "http://local-llm:11434/v1/chat/completions"
    assert "authorization" not in request.headers
    body = json.loads(request.content)
    assert body["model"] == "qwen2.5:7b"
    assert [m["role"] for m in body["messages"]] == ["system", "user"]
    assert "When was Lanternly founded?" in body["messages"][1]["content"]


def test_api_key_is_sent_as_bearer_when_set(local_settings, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "local-secret")
    get_settings.cache_clear()
    seen = []
    OpenAICompatibleLLMClient(transport=_server("ok", seen)).synthesize("q", [])
    assert seen[0].headers["authorization"] == "Bearer local-secret"


def test_decompose_parses_fenced_json_and_falls_back_on_junk(local_settings):
    fenced = '```json\n{"subquestions": [{"q": "Who founded Lanternly?", "route": "both"}]}\n```'
    parsed = OpenAICompatibleLLMClient(transport=_server(fenced, [])).decompose(
        "Who founded Lanternly?"
    )
    assert [(s.q, s.route) for s in parsed] == [("Who founded Lanternly?", "both")]
    junk = OpenAICompatibleLLMClient(transport=_server("not json", [])).decompose(
        "Who founded Lanternly?"
    )
    assert [(s.q, s.route) for s in junk] == [("Who founded Lanternly?", "text")]


def test_content_filter_reads_as_declined(local_settings):
    client = OpenAICompatibleLLMClient(transport=_server("", [], finish_reason="content_filter"))
    assert client.synthesize("q", []) == "The model declined to answer this question."
    assert client.next_action("q", [])["tool"] == "finish"


def test_provider_selection(local_settings, monkeypatch):
    assert isinstance(get_llm_client(), OpenAICompatibleLLMClient)
    monkeypatch.setenv("LLM_BASE_URL", "")
    get_settings.cache_clear()
    with pytest.raises(ValueError, match="LLM_BASE_URL"):
        get_llm_client()
    monkeypatch.setenv("LLM_PROVIDER", "nope")
    get_settings.cache_clear()
    with pytest.raises(ValueError, match="unsupported LLM_PROVIDER"):
        get_llm_client()
    monkeypatch.setenv("LLM_CLIENT_MODE", "mock")
    get_settings.cache_clear()
    assert isinstance(get_llm_client(), llm_client.MockLLMClient)


class _FakeMessages:
    def __init__(self, stop_reason="end_turn"):
        self.calls = []
        self.stop_reason = stop_reason

    def create(self, **kwargs):
        self.calls.append(kwargs)
        block = SimpleNamespace(type="text", text="answer [a]")
        return SimpleNamespace(stop_reason=self.stop_reason, content=[block])


def _anthropic_client(monkeypatch, model, effort="auto", stop_reason="end_turn"):
    monkeypatch.setenv("LLM_MODEL", model)
    monkeypatch.setenv("LLM_EFFORT", effort)
    get_settings.cache_clear()
    client = llm_client.AnthropicLLMClient.__new__(llm_client.AnthropicLLMClient)
    client._model = model
    client._effort = get_settings().llm_effort
    fake = _FakeMessages(stop_reason)

    class Beta:
        messages = fake

    class Client:
        beta = Beta()

    client._client = Client()
    return client, fake


def test_anthropic_request_shape(monkeypatch):
    client, fake = _anthropic_client(monkeypatch, "claude-opus-5-5")
    assert client.synthesize("q", []) == "answer [a]"
    client.decompose("q")
    synth, plan = fake.calls
    assert synth["max_tokens"] == 16000
    assert synth["output_config"] == {"effort": "high"}
    assert plan["output_config"] == {"effort": "low"}
    assert synth["fallbacks"] == "default"
    assert synth["betas"] == ["server-side-fallback-2026-07-01"]
    get_settings.cache_clear()


def test_anthropic_older_model_gets_no_fallbacks_and_effort_can_be_off(monkeypatch):
    client, fake = _anthropic_client(monkeypatch, "claude-haiku-4-5", effort="")
    client.synthesize("q", [])
    assert "fallbacks" not in fake.calls[0]
    assert "output_config" not in fake.calls[0]
    get_settings.cache_clear()


def test_anthropic_refusal(monkeypatch):
    client, _ = _anthropic_client(monkeypatch, "claude-opus-5-5", stop_reason="refusal")
    assert client.synthesize("q", []) == "The model declined to answer this question."
    get_settings.cache_clear()


def test_footnote_markers_are_removed_before_the_model_sees_sources(local_settings):
    seen = []
    client = OpenAICompatibleLLMClient(transport=_server("ok", seen))
    sources = [{"id": "a", "text": "Lanternly makes lamps.[23][b] It was founded in 2019.[4]"}]
    client.synthesize("q", sources)
    prompt = json.loads(seen[0].content)["messages"][1]["content"]
    assert "Lanternly makes lamps. It was founded in 2019." in prompt
    assert "[23]" not in prompt
