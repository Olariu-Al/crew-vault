# crew-vault

A [CrewAI](https://www.crewai.com) crew (a **researcher** and a **writer**) whose API keys never sit in a `.env` file, a prompt or a log. The Gemini key and the Tavily key live in a [1Claw](https://1claw.co) vault and are read just in time with [`1claw-crewai-tools`](https://pypi.org/project/1claw-crewai-tools/).

![demo](docs/demo.gif)

## How 1Claw is used

| 1Claw feature | Where | Endpoint |
|---|---|---|
| Agent key exchanged for a cached JWT (`OneclawClient` from `1claw-crewai-tools`) | `crew_vault/vault.py` `connect()` | `POST /v1/auth/agent-token` |
| Gemini key read once to build the crew's LLM, then only kept to scrub output | `crew_vault/__main__.py`, `Vault.secret()` | `GET /v1/vaults/:id/secrets/crew-vault/gemini-api-key` |
| Tavily key read inside every `web_search` call, never given to the model | `crew_vault/tools.py` `WebSearch` | `GET /v1/vaults/:id/secrets/crew-vault/tavily-api-key` |
| `OneclawListSecretsTool`: the researcher can see which secrets exist, never a value | `crew_vault/tools.py` | `GET /v1/vaults/:id/secrets` |
| Path policy: the agent only reads what a human granted; a 403 or 402 stops the run cleanly | `Vault.secret()` | policies |
| Seeding the keys from hidden prompts with a human key | `setup_1claw.py` | `PUT /v1/vaults/:id/secrets/*path` |

`1claw-crewai-tools` also ships `OneclawVaultTool`, which returns raw secret values to the agent. It is left out on purpose: the model would see the key. Instead a small `WebSearch` tool uses the package's client to fetch the key inside the call, and every tool output and the final answer pass a guard that replaces any value it read with `[redacted by 1Claw guard]`.

The crew: the researcher (tools: `web_search`, `oneclaw_list_secrets`, `max_iter=3`) feeds a writer with no tools and no keys.

## Run it

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env     # add ONECLAW_API_KEY (1ck_), ONECLAW_VAULT_ID, ONECLAW_AGENT_API_KEY (ocv_)
.venv/bin/python setup_1claw.py      # stores the Gemini and Tavily keys under crew-vault/ (hidden prompts)
.venv/bin/python -m crew_vault "What is 1Claw used for?"
```

You need an agent with a read policy on `crew-vault/**` in that vault (for example `1claw agent create` and `1claw policy create`, then check that the agent is pinned to just that vault). Remove `ONECLAW_API_KEY` from `.env` after setup.

The demo here used a read-only agent pinned to one vault (it can read `crew-vault/*`, nothing else, and cannot write). The vault holds the keys under `crew-vault/`; the agent key is the only secret on disk.

## Tests

```bash
.venv/bin/python -m pytest -q                                  # mocked, no network
ONECLAW_SMOKE=1 .venv/bin/python -m pytest tests/test_smoke.py -s   # one live crew run
```

MIT licensed.
