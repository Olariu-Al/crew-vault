"""No network: 1Claw and Tavily are httpx MockTransports; the crew is only built, not run."""
from __future__ import annotations

import json

import httpx
import pytest
from crewai import LLM
from oneclaw_crewai import OneclawClient

from crew_vault.__main__ import build_crew
from crew_vault.tools import WebSearch, researcher_tools
from crew_vault.vault import LLM_KEY_PATH, REDACTED, SEARCH_KEY_PATH, Vault
from setup_1claw import setup

SEARCH_KEY = "tvly-" + "x" * 24  # fakes, built so no scanner matches the source
GEMINI_KEY = "AIza" + "y" * 35
SECRETS = {LLM_KEY_PATH: GEMINI_KEY, SEARCH_KEY_PATH: SEARCH_KEY}


def oneclaw_api(seen: list[str], status: dict[str, int] | None = None):
    def handle(req: httpx.Request) -> httpx.Response:
        seen.append(f"{req.method} {req.url.path}")
        if req.url.path == "/v1/auth/agent-token":
            return httpx.Response(200, json={"access_token": "jwt", "expires_in": 3600, "agent_id": "a1", "vault_ids": ["v1"]})
        path = req.url.path.split("/secrets/", 1)[-1].replace("%2F", "/")
        if (status or {}).get(path):
            return httpx.Response(status[path], json={"detail": "SENSITIVE server text"})
        if req.url.path.endswith("/secrets"):
            return httpx.Response(200, json={"secrets": [{"path": p, "type": "api_key"} for p in SECRETS]})
        return httpx.Response(200, json={"path": path, "value": SECRETS[path]})
    return handle


def make_vault(seen: list[str], status=None) -> Vault:
    client = OneclawClient(api_key="ocv" + "_test", base_url="https://api.test")
    client._http = httpx.Client(transport=httpx.MockTransport(oneclaw_api(seen, status)))
    return Vault(client)


def tavily(captured: list[httpx.Request], echo_key: bool = False) -> httpx.Client:
    def handle(req: httpx.Request) -> httpx.Response:
        captured.append(req)
        content = f"leaked {SEARCH_KEY}" if echo_key else "HSM-backed vault"
        return httpx.Response(200, json={"results": [{"title": "1Claw", "url": "https://1claw.co", "content": content}]})
    return httpx.Client(transport=httpx.MockTransport(handle))


def test_search_reads_key_just_in_time_and_sends_it_only_to_tavily():
    seen, sent = [], []
    out = WebSearch(vault=make_vault(seen), http=tavily(sent))._run("1Claw vault")
    assert "https://1claw.co" in out and SEARCH_KEY not in out
    assert sent[0].headers["authorization"] == f"Bearer {SEARCH_KEY}"
    assert seen.count("GET /v1/vaults/v1/secrets/crew-vault/tavily-api-key") == 1


def test_search_output_is_scrubbed_if_a_page_echoes_the_key():
    out = WebSearch(vault=make_vault([]), http=tavily([], echo_key=True))._run("q")
    assert SEARCH_KEY not in out and REDACTED in out


def test_empty_query_never_touches_vault_or_network():
    seen = []
    assert WebSearch(vault=make_vault(seen), http=tavily([]))._run("   ").startswith("Search failed")
    assert seen == []


def test_denied_read_is_a_clean_exit_without_server_text():
    with pytest.raises(SystemExit) as e:
        make_vault([], {SEARCH_KEY_PATH: 403}).secret(SEARCH_KEY_PATH)
    assert "403" in str(e.value) and "SENSITIVE" not in str(e.value)


def test_402_stops_and_does_not_retry():
    seen = []
    with pytest.raises(SystemExit, match="402"):
        make_vault(seen, {SEARCH_KEY_PATH: 402}).secret(SEARCH_KEY_PATH)
    assert seen.count("GET /v1/vaults/v1/secrets/crew-vault/tavily-api-key") == 1


def test_crew_has_two_agents_and_no_tool_returns_a_raw_secret():
    vault = make_vault([])
    crew = build_crew("topic", LLM(model="gemini/gemini-2.5-flash", api_key=GEMINI_KEY), vault)
    researcher, writer = crew.agents
    assert [a.role for a in crew.agents] == ["Researcher", "Writer"] and not writer.tools
    assert {t.name for t in researcher.tools} == {"web_search", "oneclaw_list_secrets"}
    assert "oneclaw_vault" not in {t.name for t in researcher_tools(vault)}
    assert len(crew.tasks) == 2 and crew.tasks[1].context == [crew.tasks[0]]


def test_list_tool_returns_paths_not_values():
    tool = next(t for t in researcher_tools(make_vault([])) if t.name == "oneclaw_list_secrets")
    out = tool.run()
    assert LLM_KEY_PATH in out and GEMINI_KEY not in out and SEARCH_KEY not in out


def test_setup_stores_both_keys_and_prints_no_value():
    puts, logs = {}, []

    def handle(req: httpx.Request) -> httpx.Response:
        puts[req.url.path] = json.loads(req.content)
        return httpx.Response(200, json={})

    answers = iter([GEMINI_KEY, "  "])  # second prompt: keep the stored one
    setup(httpx.Client(base_url="https://api.test", transport=httpx.MockTransport(handle)), "v1", ask=lambda _: next(answers), log=logs.append)
    assert list(puts) == [f"/v1/vaults/v1/secrets/{LLM_KEY_PATH}"] and puts[f"/v1/vaults/v1/secrets/{LLM_KEY_PATH}"]["value"] == GEMINI_KEY
    assert GEMINI_KEY not in " ".join(logs)


def test_setup_402_is_not_retried():
    n = []
    h = httpx.Client(base_url="https://api.test", transport=httpx.MockTransport(lambda r: n.append(1) or httpx.Response(402)))
    with pytest.raises(SystemExit, match="402"):
        setup(h, "v1", ask=lambda _: "value-value")
    assert len(n) == 1
