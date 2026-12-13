"""Opt-in live check: ONECLAW_SMOKE=1 .venv/bin/python -m pytest tests/test_smoke.py -s
A few 1Claw calls, 1 Tavily search and a short Gemini crew run. Never prints secret values."""
import os

import pytest

from crew_vault.__main__ import ENV, load_env, main
from crew_vault.vault import LLM_KEY_PATH, SEARCH_KEY_PATH, Vault, connect

pytestmark = pytest.mark.skipif(os.environ.get("ONECLAW_SMOKE") != "1", reason="set ONECLAW_SMOKE=1 to run against the live API")


def test_live_crew_run(capsys):
    load_env(ENV)
    v = Vault(connect())
    assert len(v.secret(LLM_KEY_PATH)) > 20 and len(v.secret(SEARCH_KEY_PATH)) > 20
    assert main(["What is 1Claw used for? One short paragraph."]) == 0
    out = capsys.readouterr()
    assert len(out.out.strip()) > 40 and v.secret(LLM_KEY_PATH) not in out.out + out.err
    assert "No value was shown" in out.err
