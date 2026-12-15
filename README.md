# flowloom

[![PyPI](https://img.shields.io/pypi/v/flowloom)](https://pypi.org/project/flowloom/)
[![Python](https://img.shields.io/pypi/pyversions/flowloom)](https://pypi.org/project/flowloom/)
[![CI](https://github.com/diegobelarmino/flowloom/actions/workflows/ci.yml/badge.svg)](https://github.com/diegobelarmino/flowloom/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Declarative, deterministic multi-agent orchestration over MCP.**

Describe a team of agents in TOML, wire them to MCP servers, and run it. Same input, same
trace, same output — every time. No framework lock-in, no hidden state, no network in the
test suite.

## Try it in 30 seconds

No API key, no network: the scripted model ships a recorded run.

```bash
git clone https://github.com/diegobelarmino/flowloom && cd flowloom
pip install -e .
flowloom run examples/flow.toml --task "I need 500 M6 bolts" --trace run.jsonl
flowloom replay run.jsonl   # trace identical
flowloom report run.jsonl   # tokens and cost per agent
```

Real model (DeepSeek) is one table away:

```bash
export DEEPSEEK_API_KEY=sk-...
flowloom run examples/flow-deepseek.toml --task "I need 500 M6 bolts"
```

## Demo

```
$ flowloom run examples/flow.toml --task "I need 500 M6 bolts" --trace run.jsonl
Resumo: use parafuso-m6 (R$ 0,35, 1200 em estoque). Atende a necessidade de 500 unidades com folga.

$ flowloom replay run.jsonl
replay: 10 event(s) recorded, 10 produced
output: Resumo: use parafuso-m6 (R$ 0,35, 1200 em estoque). Atende a necessidade de 500 unidades com folga.
trace identical

$ flowloom report run.jsonl
flow: catalogo-sequencial
agent                calls    prompt  completion    tokens        cost
pesquisador              2         0           0         0    0.000000
relator                  1         0           0         0    0.000000
total                    3         0           0         0    0.000000
no usage recorded: use a real model (traces from ScriptedModel have no usage).
```

With `[model] type = "openai-compatible"` the same trace fills the token and cost columns.

```text
flow.toml ──▶ Flow (sequential | supervisor)
                 └─▶ Agent ──▶ model (scripted | OpenAI-compatible)
                          └──▶ tool call ──▶ MCP server (stdio)
                 └─▶ trace.jsonl ──▶ replay (diff) | report (tokens, cost)
```

## Why another agent framework?

LangGraph, CrewAI, AutoGen and friends are powerful and heavy: your topology lives in Python,
your tests need a model, and reproducing a run means re-running the model.

`flowloom` takes the opposite bet:

| | flowloom | imperative frameworks |
| --- | --- | --- |
| Topology | TOML file | Python code |
| Runtime deps | none (stdlib only) | several |
| Tests | scripted model + stub MCP server, offline | mocks or real API calls |
| Run inspection | JSONL trace, one event per step | logs you assemble yourself |

It is not a replacement for those frameworks. It is the small, auditable option when the
topology is known and you want it in version control, reviewable in a PR.

## Install

```bash
pip install flowloom
```

Python 3.11+. No runtime dependencies.

## Quick start

```bash
git clone https://github.com/diegobelarmino/flowloom
cd flowloom
pip install -e ".[dev]"
flowloom validate examples/flow.toml
flowloom run examples/flow.toml --task "I need 500 M6 bolts" --trace run.jsonl
```

## The flow file

```toml
[flow]
name = "catalogo-sequencial"
type = "sequential"           # or "supervisor"
script = "script.json"        # scripted model (deterministic)

[servers.catalogo]
command = ["python", "examples/servers/catalogo.py"]

[[agents]]
name = "pesquisador"
prompt = """
You query the parts catalog.
Use catalogo.buscar when you need data and answer in Portuguese.
"""
tools = ["catalogo.buscar"]
max_steps = 3

[[agents]]
name = "relator"
prompt = "Write a short summary with a final recommendation."
```

- `[servers.<name>]` — an MCP server started over stdio. Tools are namespaced
  `server.tool`, so two servers can expose `search` without colliding.
- `[[agents]]` — `name`, `prompt`, `tools` (allowlist, supports `server.*`), `max_steps`.
- `[flow].type` — `sequential` (each agent gets the previous output) or `supervisor`
  (a model routes work with `next=<agent>` until it answers `done=<output>`).

## CLI

| Command | What it does |
| --- | --- |
| `flowloom run flow.toml --task "..."` | Runs the flow. `--input file` reads the task from a file. |
| `flowloom run flow.toml --script replies.json` | Overrides the scripted model from the flow. |
| `flowloom run flow.toml --trace run.jsonl` | Writes one JSON event per step. |
| `flowloom validate flow.toml` | Validates the TOML and prints agents and servers. |
| `flowloom replay run.jsonl` | Re-runs a recorded trace and diffs it against the original. |
| `flowloom report run.jsonl --price-in 0.27 --price-out 1.10` | Tokens and cost per agent. |
| `flowloom --version` | Prints the installed version. |

Exit codes: `0` success, `1` replay divergence, `2` configuration or runtime error.

## Models

| `[model].type` | What it does | Needs |
| --- | --- | --- |
| `scripted` (default) | replays a JSON list of replies | nothing |
| `openai-compatible` | calls `POST {base_url}/chat/completions` with tools | an API key in the env |

### DeepSeek

DeepSeek speaks the OpenAI protocol, so it is a first-class target:

```bash
export DEEPSEEK_API_KEY=sk-...
flowloom run examples/flow-deepseek.toml --task "preciso de 500 parafusos M6"
```

```toml
[model]
type = "openai-compatible"
base_url = "https://api.deepseek.com/v1"
model = "deepseek-chat"
api_key_env = "DEEPSEEK_API_KEY"
temperature = 0.0
```

`deepseek-chat` is the model used in the examples because it supports tool calling. Any
other OpenAI-compatible gateway (OpenAI, Together, vLLM, Ollama) uses the same table,
just with a different `base_url`, `model` and `api_key_env`.

Tool names are namespaced (`catalogo.buscar`) but the API rejects dots in function
names, so the adapter sends `catalogo__buscar` and maps the answer back.

## Determinism

The 0.1 model is `ScriptedModel`: a JSON list of replies, consumed in order.

```json
[
  { "text": "Let me check the catalog.",
    "tool_calls": [{ "name": "catalogo.buscar", "arguments": { "termo": "parafuso" } }] },
  { "text": "Found parafuso-m6 with 1200 units." }
]
```

That is what makes the tests offline: `tests/stub_server.py` is a real stdio MCP server, and
`ScriptedModel` replaces the LLM. Same trace, same output, on any machine.

## Trace

```json
{"ts": 1796941755.923, "event": "flow.start", "flow": "catalogo-sequencial", "kind": "sequential", "source": "examples/flow.toml"}
{"ts": 1796941755.924, "event": "agent.reply", "agent": "pesquisador", "step": 1, "text": "", "tool_calls": [{"name": "catalogo.buscar", "arguments": {"termo": "parafuso"}, "id": ""}], "usage": {"prompt_tokens": 412, "completion_tokens": 18, "total_tokens": 430}}
{"ts": 1796941755.924, "event": "tool.result", "agent": "pesquisador", "tool": "catalogo.buscar", "result": "parafuso-m6: ..."}
```

Events: `flow.start`, `agent.start`, `agent.reply`, `tool.result`, `agent.done`,
`supervisor.decision`, `supervisor.agent_result`, `flow.done`.

## Replay

Because every reply is in the trace, a run can be reproduced without a model:

```bash
flowloom run examples/flow.toml --task "preciso de 500 parafusos M6" --trace run.jsonl
flowloom replay run.jsonl
# replay: 10 event(s) recorded, 10 produced
# output: Resumo: use parafuso-m6 ...
# trace identical
```

`replay` rebuilds the model answers from the `agent.reply` events, re-runs the flow
(tools are executed again against the real MCP servers) and compares the new trace
with the recorded one, ignoring timestamps.

- exit `0` — identical traces
- exit `1` — divergences are printed, up to ten

Useful after a refactor: if the trace still matches, behaviour did not change.

## Cost and tokens

Every `agent.reply` records the provider `usage`, so a run can be audited:

```bash
flowloom report run.jsonl --price-in 0.27 --price-out 1.10
# flow: catalogo-deepseek
# agent                calls    prompt  completion    tokens        cost
# pesquisador              2       900          40       940    0.000287
# relator                  1       300          25       325    0.000108
# total                    3      1200          65      1265    0.000395
```

Prices are USD per million tokens (`--price-in` / `--price-out`), so the numbers stay valid
when the provider changes them. `--json` returns the same data structured.

A trace produced with `ScriptedModel` has no usage: `report` says so instead of inventing zeros.

## Roadmap

- [ ] HTTP/SSE transport (today: stdio only)
- [x] OpenAI-compatible model adapter (DeepSeek included)
- [x] `flowloom replay run.jsonl` — re-run a trace without a model
- [ ] Parallel fan-out and fan-in
- [x] Cost/token accounting per agent

## Contributing

Issues and PRs are welcome. Run `pytest` and `ruff check .` before opening a PR; a change in
behaviour needs a test. Notable changes are recorded in [CHANGELOG.md](CHANGELOG.md).
Releases are described in [RELEASING.md](RELEASING.md) — Trusted Publishing, no PyPI token.

## License

MIT © Diego Belarmino
