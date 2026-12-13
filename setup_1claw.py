"""One-time seeding with your human key (ONECLAW_API_KEY, 1ck_...).

Stores the Gemini and Tavily keys (typed into hidden prompts) under crew-vault/ in the vault ONECLAW_VAULT_ID.
The crew's agent needs read access on crew-vault/** (see README); this script never prints a value.
"""
from __future__ import annotations

import os
import sys
from getpass import getpass

import httpx

from crew_vault.__main__ import ENV, load_env
from crew_vault.vault import LLM_KEY_PATH, SEARCH_KEY_PATH


def setup(http: httpx.Client, vault: str, ask=getpass, log=print) -> None:
    for path, label in [(LLM_KEY_PATH, "Gemini API key"), (SEARCH_KEY_PATH, "Tavily API key")]:
        value = ask(f"{label} for {path} (hidden, Enter to keep the stored one): ").strip()
        if not value:
            continue
        r = http.put(f"/v1/vaults/{vault}/secrets/{path}", json={"type": "api_key", "value": value})
        if r.status_code >= 400:
            hint = " Quota or payment required: not retrying." if r.status_code == 402 else ""
            raise SystemExit(f"1Claw: could not store {path} ({r.status_code}).{hint}")
        log(f"secret   {path} stored")


if __name__ == "__main__":
    load_env(ENV)
    key, vault = os.environ.get("ONECLAW_API_KEY"), os.environ.get("ONECLAW_VAULT_ID")
    if not (key and vault):
        sys.exit("Set ONECLAW_API_KEY (your 1ck_ key) and ONECLAW_VAULT_ID in .env first.")
    with httpx.Client(base_url=os.environ.get("ONECLAW_BASE_URL") or "https://api.1claw.co", headers={"Authorization": f"Bearer {key}"}, timeout=30) as http:
        setup(http, vault)
