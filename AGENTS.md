# AGENTS.md

Instructions for code agents working in this repository.

## Commands

```bash
pip install -e ".[dev]"   # install with dev dependencies
pytest                    # tests
ruff check .              # lint
ruff format .             # format
python -m flowloom run examples/flow.toml --task "preciso de 500 parafusos M6"
```

## Rules

- **No runtime dependencies.** The core uses only the standard library. New dependencies
  need an issue and a justification first.
- Code, docstrings and error messages in **English**; example flows may use Portuguese.
- Type hints on every public function; `from __future__ import annotations` at the top.
- Values are immutable: `@dataclass(frozen=True, slots=True)`, `MappingProxyType` for exposed
  mappings.
- Behaviour changes need a test. Tests live in `tests/test_<module>.py` and must not touch the
  network: use `tests/stub_server.py` (a real stdio MCP server) and `ScriptedModel`.
- Keep `src/flowloom/__init__.py` `__all__` in sync with the public API.

## Structure

```text
src/flowloom/
  transport.py      # StdioSession: JSON-RPC 2.0 over stdio
  mesh.py           # Mesh, ToolSpec: several servers, namespaced tools
  model.py          # Message, ToolCall, Reply, Usage, Model, ScriptedModel
  openai_compat.py  # OpenAI-compatible adapter (DeepSeek, OpenAI, vLLM)
  agents.py         # Agent, run_sequential, run_supervisor
  flow.py           # TOML loading and validation, Flow.run
  trace.py          # JSONL trace, loading and diffing
  report.py         # token and cost accounting per agent
  cli.py            # argparse: run, validate, replay, report
tests/          # pytest, offline, real values (no mocks)
examples/       # demo flow, scripted model, example MCP server
```

## Before finishing a task

Run `pytest` and `ruff check .`. If behaviour changed, update `README.md` (Roadmap included).
