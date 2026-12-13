"""1Claw access for the crew: just-in-time secret reads and a guard that keeps values out of every output."""
from __future__ import annotations

import os

from oneclaw_crewai import OneclawClient, OneclawError

LLM_KEY_PATH = os.environ.get("LLM_KEY_PATH", "crew-vault/gemini-api-key")
SEARCH_KEY_PATH = os.environ.get("SEARCH_KEY_PATH", "crew-vault/tavily-api-key")
REDACTED = "[redacted by 1Claw guard]"


def connect() -> OneclawClient:
    key = os.environ.get("ONECLAW_AGENT_API_KEY")
    if not key:
        raise SystemExit("ONECLAW_AGENT_API_KEY is not set. See .env.example.")
    return OneclawClient(
        api_key=key,
        agent_id=os.environ.get("ONECLAW_AGENT_ID") or None,
        vault_id=os.environ.get("ONECLAW_VAULT_ID") or None,
        base_url=os.environ.get("ONECLAW_BASE_URL") or "https://api.1claw.co",
    )


class Vault:
    """Reads secrets just in time and remembers them only to scrub them from output.

    One instance per run: the values die with it, nothing is cached across runs.
    """

    def __init__(self, client: OneclawClient) -> None:
        self.client = client
        self.read_paths: list[str] = []
        self._values: list[str] = []

    def secret(self, path: str) -> str:
        try:
            value = self.client.get_secret(path)
        except OneclawError as e:
            msg = str(e)
            if "HTTP 402" in msg:  # quota or payment: stop, never retry
                raise SystemExit("1Claw: quota or payment required (402). Check `npx @1claw/cli billing usage`. Not retrying.")
            raise SystemExit(f"1Claw: could not read {path}: {msg.split(':')[0]}. Is there a read policy on it?") from None
        self.read_paths.append(path)
        self._values.append(value)
        return value

    def redact(self, text: str) -> str:
        for v in self._values:
            if len(v) >= 8:
                text = text.replace(v, REDACTED)
        return text
