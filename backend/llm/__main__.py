"""Try the configured LLM from the command line.

Usage::

    python -m backend.llm status                       # configuration only, no model call
    python -m backend.llm check                        # one tiny real call
    python -m backend.llm ask "Say hello" [--stream]   # free-form prompt
    python -m backend.llm intent "Top 5 products by revenue"   # structured intent only
    python -m backend.llm sql "Top 5 products by revenue"      # intent, then SQL proposal

Add ``--provider gemini|ollama`` and ``--model NAME`` to override the settings.
The ``sql`` command only prints the proposed query; it never runs it — see Phase 8
for validation and execution.
"""

import argparse
import asyncio
import sys
from collections.abc import Sequence
from uuid import uuid4

from backend.agents import IntentExtractor, TextToSqlPipeline
from backend.agents.pipeline import DATASET_TODAY
from backend.config import Settings, get_settings
from backend.core.exceptions import AppError
from backend.database.engine import create_db_engine
from backend.llm import LLMMessage, LLMProvider, create_llm_provider
from backend.prompts import get_prompt
from backend.repositories.schema_repository import SchemaRepository
from backend.repositories.table_repository import TableRepository
from backend.services.schema_service import SchemaService


def main(argv: Sequence[str] | None = None, *, provider: LLMProvider | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m backend.llm", description=__doc__)
    parser.add_argument("--provider", choices=["gemini", "ollama"])
    parser.add_argument("--model")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status")
    commands.add_parser("check")
    ask = commands.add_parser("ask")
    ask.add_argument("prompt")
    ask.add_argument("--stream", action="store_true")
    intent = commands.add_parser("intent")
    intent.add_argument("question")
    sql = commands.add_parser("sql")
    sql.add_argument("question")
    args = parser.parse_args(argv)

    settings = _apply_overrides(get_settings(), args.provider, args.model)
    llm = provider or create_llm_provider(settings)
    try:
        return asyncio.run(_run(args, settings, llm))
    except AppError as exc:
        print(f"Error [{exc.code}]: {exc.message}", file=sys.stderr)
        return 1


def _apply_overrides(settings: Settings, provider: str | None, model: str | None) -> Settings:
    updates: dict[str, object] = {}
    if provider:
        updates["llm_provider"] = provider
    if model:
        chosen = provider or settings.llm_provider
        updates["gemini_model" if chosen == "gemini" else "ollama_model"] = model
    return settings.model_copy(update=updates) if updates else settings


async def _run(args: argparse.Namespace, settings: Settings, llm: LLMProvider) -> int:
    if args.command == "status":
        status = llm.status()
        print(f"provider={status.provider} model={status.model} configured={status.configured}")
        if status.detail:
            print(status.detail)
        return 0 if status.configured else 1

    if args.command == "check":
        messages = get_prompt("connectivity_check").render(nonce=uuid4().hex[:8])
        response = await llm.generate(messages)
        print(
            f"{response.provider}/{response.model}: {response.text.strip()!r} "
            f"in {response.latency_ms:.0f} ms"
        )
        return 0

    if args.command == "ask":
        messages = [LLMMessage("user", args.prompt)]
        if args.stream:
            async for fragment in llm.stream(messages):
                print(fragment, end="", flush=True)
            print()
        else:
            response = await llm.generate(messages)
            print(response.text.strip())
            _print_usage(response.latency_ms, response.usage)
        return 0

    engine = create_db_engine(settings.database_url)
    try:
        service = SchemaService(SchemaRepository(engine), TableRepository(engine))

        if args.command == "intent":
            query_spec = await IntentExtractor(llm).extract(args.question, service.prompt_context())
            print(query_spec.model_dump_json(indent=2))
            return 0

        result = await TextToSqlPipeline(llm, service).run(args.question)
    finally:
        engine.dispose()

    print(result.model_dump_json(indent=2))
    print(f"[today={DATASET_TODAY}, total {result.total_latency_ms:.0f} ms]", file=sys.stderr)
    return 0


def _print_usage(latency_ms: float, usage: object) -> None:
    tokens = getattr(usage, "total_tokens", None)
    extra = f", {tokens} tokens" if tokens else ""
    print(f"[{latency_ms:.0f} ms{extra}]", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
