# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-11

### Added

- Declarative flows in TOML with `sequential` and `supervisor` topologies.
- MCP servers over stdio with namespaced tools (`server.tool`).
- `ScriptedModel` for deterministic, offline runs and traces.
- OpenAI-compatible model adapter with tool calling (DeepSeek included).
- JSONL trace with `flowloom replay` to re-run and diff a recorded run.
- Token and cost accounting per agent with `flowloom report`.
- CLI: `run`, `validate`, `replay`, `report` and `--version`.
- Test suite offline using a scripted model and a real stdio MCP stub server.

[Unreleased]: https://github.com/diegobelarmino/flowloom/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/diegobelarmino/flowloom/releases/tag/v0.1.0
