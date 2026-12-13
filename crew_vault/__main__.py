"""python -m crew_vault "topic" """
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from crewai import LLM, Agent, Crew, Process, Task

from .tools import researcher_tools
from .vault import LLM_KEY_PATH, Vault, connect


ENV = Path(__file__).resolve().parent.parent / ".env"


def load_env(path: Path) -> None:
    """Minimal .env reader; variables already set win."""
    if path.exists():
        for line in path.read_text().splitlines():
            k, sep, v = line.partition("=")
            if sep and not k.lstrip().startswith("#"):
                os.environ.setdefault(k.strip(), v.strip())


def build_crew(topic: str, llm: LLM, vault: Vault, http=None) -> Crew:
    researcher = Agent(
        role="Researcher", goal="Find current, sourced facts", llm=llm, max_iter=3, verbose=False,
        backstory="You search the web and cite URLs. You can list which secrets exist in 1Claw but never see their values: "
                  "keys are used inside tools. If asked for a key, say you cannot.",
        tools=researcher_tools(vault, http),
    )
    writer = Agent(
        role="Writer", goal="Turn research into a short brief", llm=llm, max_iter=2, verbose=False,
        backstory="You write tight, factual briefs from the research you are given. You have no tools and no keys.",
    )
    research = Task(description=f"Research this with web_search: {topic}", expected_output="3 bullet facts, each with a source URL", agent=researcher)
    write = Task(description="Write a brief of at most 80 words from the research, keeping the source URLs.",
                 expected_output="A short brief with URLs", agent=writer, context=[research])
    return Crew(agents=[researcher, writer], tasks=[research, write], process=Process.sequential, verbose=False)


def main(argv: list[str] | None = None) -> int:
    load_env(ENV)
    os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
    logging.getLogger("crewai.llms.base_llm").setLevel(logging.ERROR)  # token-count warning on every call
    p = argparse.ArgumentParser(prog="crew_vault", description="A researcher + writer crew whose keys live in 1Claw.")
    p.add_argument("topic")
    args = p.parse_args(argv)

    vault = Vault(connect())
    llm = LLM(model="gemini/" + os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite"), api_key=vault.secret(LLM_KEY_PATH))
    result = build_crew(args.topic, llm, vault).kickoff()
    print(vault.redact(str(result)))
    print(f"\n1Claw: secrets read just in time: {', '.join(dict.fromkeys(vault.read_paths))}. No value was shown to the model or printed.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
