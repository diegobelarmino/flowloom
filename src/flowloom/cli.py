"""Linha de comando: ``run`` e ``validate``."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .agents import FlowError
from .flow import Flow, load_flow
from .model import Model, ModelError, ReplayModel, ScriptedModel
from .openai_compat import OpenAICompatModel
from .report import build_report
from .trace import Trace, compare_events, load_events
from .transport import MCPError


def _construir_modelo(args: argparse.Namespace, fluxo: Flow) -> Model:
    if args.script:
        return ScriptedModel.from_json(args.script)
    if fluxo.model.kind == "openai-compatible":
        return OpenAICompatModel(
            model=fluxo.model.model,
            base_url=fluxo.model.base_url,
            api_key_env=fluxo.model.api_key_env,
            temperature=fluxo.model.temperature,
        )
    if fluxo.script:
        return ScriptedModel.from_json(fluxo.script)
    raise ValueError(
        "No model configured: pass --script, set [flow].script, "
        'or set [model].type = "openai-compatible".'
    )


def _comando_run(args: argparse.Namespace) -> int:
    fluxo = load_flow(args.flow)
    modelo = _construir_modelo(args, fluxo)
    tarefa = args.task or ""
    if args.input:
        tarefa = Path(args.input).read_text(encoding="utf-8-sig").strip()
    if not tarefa:
        raise ValueError("Provide --task or --input.")

    with Trace(Path(args.trace) if args.trace else None) as trace:
        saida = fluxo.run(tarefa, modelo, trace)
        if args.trace:
            print(f"trace: {Path(args.trace)}", file=sys.stderr)
    print(saida)
    return 0


def _comando_replay(args: argparse.Namespace) -> int:
    eventos = load_events(args.trace)
    inicio = next((evento for evento in eventos if evento.get("event") == "flow.start"), None)
    if inicio is None:
        raise ValueError(f"{Path(args.trace).name}: no flow.start event.")
    origem = args.flow or inicio.get("source")
    if not origem:
        raise ValueError("trace has no flow source; pass --flow flow.toml.")
    fluxo = load_flow(origem)
    tarefa = args.task or str(inicio.get("task") or "")
    if not tarefa:
        raise ValueError("trace has no task; pass --task.")

    modelo = ReplayModel.from_events(eventos)
    with Trace(Path(args.trace_out) if args.trace_out else None) as trace:
        saida = fluxo.run(tarefa, modelo, trace)

    divergencias = compare_events(eventos, trace.events)
    print(f"replay: {len(eventos)} event(s) recorded, {len(trace.events)} produced")
    print(f"output: {saida}")
    if divergencias:
        print(f"divergences ({len(divergencias)}):")
        for divergencia in divergencias[:10]:
            print(f"  {divergencia}")
        return 1
    print("trace identical")
    return 0


def _comando_report(args: argparse.Namespace) -> int:
    eventos = load_events(args.trace)
    relatorio = build_report(eventos, price_input=args.price_in, price_output=args.price_out)
    if args.json:
        print(json.dumps(relatorio.as_dict(), ensure_ascii=False, indent=2))
        return 0

    print(f"flow: {relatorio.flow}")
    print(f"{'agent':<20}{'calls':>6}{'prompt':>10}{'completion':>12}{'tokens':>10}{'cost':>12}")
    linhas = list(relatorio.agents.values())
    for usage in linhas:
        print(
            f"{usage.agent:<20}{usage.calls:>6}{usage.prompt_tokens:>10}"
            f"{usage.completion_tokens:>12}{usage.total_tokens:>10}{usage.cost:>12.6f}"
        )
    print(
        f"{'total':<20}{relatorio.calls:>6}{relatorio.prompt_tokens:>10}"
        f"{relatorio.completion_tokens:>12}{relatorio.total_tokens:>10}{relatorio.cost:>12.6f}"
    )
    if not relatorio.total_tokens:
        print("no usage recorded: use a real model (traces from ScriptedModel have no usage).")
    return 0


def _comando_validate(args: argparse.Namespace) -> int:
    fluxo = load_flow(args.flow)
    print(f"flow: {fluxo.name} ({fluxo.kind})")
    print(f"servers ({len(fluxo.servers)}): {', '.join(fluxo.servers) or '-'}")
    for agente in fluxo.agents:
        ferramentas = ", ".join(agente.tools) or "-"
        print(f"  agent {agente.name}: tools={ferramentas} max_steps={agente.max_steps}")
    if fluxo.script:
        print(f"script: {fluxo.script}")
    return 0


def _construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="flowloom",
        description="Declarative, deterministic multi-agent orchestration over MCP.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="comando", required=True)

    rodar = sub.add_parser("run", help="Roda um fluxo.")
    rodar.add_argument("flow", help="Path to the flow TOML.")
    rodar.add_argument("--task", help="Task text for the flow.")
    rodar.add_argument("--input", help="Read the task from a file instead.")
    rodar.add_argument("--script", help="Scripted model JSON (deterministic).")
    rodar.add_argument("--trace", help="Write a JSONL trace to this path.")
    rodar.set_defaults(func=_comando_run)

    validar = sub.add_parser("validate", help="Valida o fluxo sem executar.")
    validar.add_argument("flow", help="Path to the flow TOML.")
    validar.set_defaults(func=_comando_validate)

    replay = sub.add_parser(
        "replay",
        help="Re-run a trace deterministically and diff it against the original.",
    )
    replay.add_argument("trace", help="JSONL trace produced by 'run --trace'.")
    replay.add_argument("--flow", help="Flow TOML (defaults to the trace's source).")
    replay.add_argument("--task", help="Task text (defaults to the trace's task).")
    replay.add_argument("--trace-out", help="Write the new trace to this path.")
    replay.set_defaults(func=_comando_replay)

    relatorio = sub.add_parser(
        "report",
        help="Token and cost accounting for a recorded trace.",
    )
    relatorio.add_argument("trace", help="JSONL trace produced by 'run --trace'.")
    relatorio.add_argument(
        "--price-in",
        type=float,
        default=0.0,
        help="Input price in USD per million tokens (default: 0).",
    )
    relatorio.add_argument(
        "--price-out",
        type=float,
        default=0.0,
        help="Output price in USD per million tokens (default: 0).",
    )
    relatorio.add_argument("--json", action="store_true", help="JSON output.")
    relatorio.set_defaults(func=_comando_report)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _construir_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as saida:
        return int(saida.code or 0)
    try:
        return int(args.func(args))
    except (ValueError, OSError, MCPError, FlowError, ModelError) as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
