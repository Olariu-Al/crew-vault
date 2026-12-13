"""Tools the crew may call. None of them can return a secret value."""
from __future__ import annotations

import sys
from typing import Any

import httpx
from crewai.tools import BaseTool
from oneclaw_crewai import OneclawListSecretsTool
from pydantic import BaseModel, Field

from .vault import SEARCH_KEY_PATH, Vault

TAVILY_URL = "https://api.tavily.com/search"


class SearchInput(BaseModel):
    query: str = Field(..., description="What to search the web for")


class WebSearch(BaseTool):
    """Tavily search. The key is read from 1Claw inside the call; the model only ever sees the results."""

    name: str = "web_search"
    description: str = "Search the web for current information. Returns titles, URLs and snippets."
    args_schema: type[BaseModel] = SearchInput
    vault: Any = None
    http: Any = None

    def _run(self, query: str) -> str:
        query = query.strip()[:400]  # the model's argument is untrusted input
        if not query:
            return "Search failed: empty query"
        key = self.vault.secret(SEARCH_KEY_PATH)
        body = {"query": query, "max_results": 3, "search_depth": "basic"}
        resp = (self.http or httpx.Client(timeout=20)).post(TAVILY_URL, json=body, headers={"Authorization": f"Bearer {key}"})
        if resp.status_code >= 400:
            out = f"Search failed: HTTP {resp.status_code}"
        else:
            hits = resp.json().get("results", [])[:3]
            out = "\n".join(f"- {h.get('title')} ({h.get('url')}): {str(h.get('content', ''))[:400]}" for h in hits) or "No results."
        print(f"  tool web_search({query[:60]!r}) -> {len(out)} chars", file=sys.stderr)
        return self.vault.redact(out)


def researcher_tools(vault: Vault, http: httpx.Client | None = None) -> list[BaseTool]:
    # 1claw-crewai-tools' OneclawVaultTool is left out on purpose: it hands raw secret values to the model.
    return [WebSearch(vault=vault, http=http), OneclawListSecretsTool(client=vault.client)]
