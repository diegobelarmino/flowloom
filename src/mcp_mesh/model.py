"""Model layer: the minimal contract, tool/usage types, and the scripted model."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from .mesh import ToolSpec


class ModelError(RuntimeError):
    """The model endpoint failed or answered with something unusable."""


@dataclass(frozen=True, slots=True)
class Usage:
    """Token accounting reported by the provider."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
        }


@dataclass(frozen=True, slots=True)
class Message:
    role: str
    content: str
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str = ""


@dataclass(frozen=True, slots=True)
class ToolCall:
    name: str
    arguments: Mapping[str, Any] = field(default_factory=dict)
    id: str = ""


@dataclass(frozen=True, slots=True)
class Reply:
    text: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    usage: Usage | None = None


@runtime_checkable
class Model(Protocol):
    """Contract of a model: takes the conversation and returns text and/or calls."""

    def reply(self, messages: Sequence[Message], tools: Sequence[ToolSpec]) -> Reply:
        """Returns the next model reply."""


class ScriptedModel:
    """Deterministic model: replays pre-recorded replies, in order.

    Used by the tests and demos, with no network. When the script runs out it
    returns an empty reply.
    """

    def __init__(self, replies: Iterable[Reply]) -> None:
        self._replies = list(replies)
        self.consumidas: list[Reply] = []

    def __len__(self) -> int:
        return len(self._replies)

    def reply(self, messages: Sequence[Message], tools: Sequence[ToolSpec]) -> Reply:
        if not self._replies:
            return Reply()
        resposta = self._replies.pop(0)
        self.consumidas.append(resposta)
        return resposta

    @classmethod
    def from_json(cls, caminho: str | Path) -> ScriptedModel:
        """Reads a script: a list of ``{"text": ..., "tool_calls": [...], "usage": {...}}``."""
        arquivo = Path(caminho)
        try:
            dados = json.loads(arquivo.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as erro:
            raise ValueError(f"Invalid script JSON in {arquivo.name}: {erro}") from erro
        if not isinstance(dados, list):
            raise ValueError(f"{arquivo.name}: script must be a list of replies.")
        return cls(
            reply_from_dict(item, f"{arquivo.name} reply {indice}")
            for indice, item in enumerate(dados, 1)
        )


def usage_from_dict(dados: Any) -> Usage | None:
    if not isinstance(dados, Mapping):
        return None
    return Usage(
        prompt_tokens=int(dados.get("prompt_tokens") or 0),
        completion_tokens=int(dados.get("completion_tokens") or 0),
        total_tokens=int(dados.get("total_tokens") or 0),
    )


def reply_from_dict(dados: Any, onde: str = "reply") -> Reply:
    """Builds a :class:`Reply` from JSON-shaped data (script files and traces)."""
    if not isinstance(dados, Mapping):
        raise ValueError(f"{onde}: must be an object.")
    chamadas = dados.get("tool_calls") or []
    if not isinstance(chamadas, list):
        raise ValueError(f"{onde}: invalid 'tool_calls'.")
    return Reply(
        text=str(dados.get("text", "")),
        tool_calls=tuple(
            ToolCall(
                name=str(chamada.get("name", "")),
                arguments=dict(chamada.get("arguments") or {}),
                id=str(chamada.get("id", "")),
            )
            for chamada in chamadas
            if isinstance(chamada, Mapping)
        ),
        usage=usage_from_dict(dados.get("usage")),
    )


def reply_to_dict(resposta: Reply) -> dict[str, Any]:
    dados: dict[str, Any] = {
        "text": resposta.text,
        "tool_calls": [
            {"name": chamada.name, "arguments": dict(chamada.arguments), "id": chamada.id}
            for chamada in resposta.tool_calls
        ],
    }
    if resposta.usage is not None:
        dados["usage"] = resposta.usage.as_dict()
    return dados


class ReplayModel:
    """Replays the replies recorded in a trace, in order."""

    def __init__(self, replies: Iterable[Reply]) -> None:
        self._replies = list(replies)
        self.consumidas: list[Reply] = []

    def __len__(self) -> int:
        return len(self._replies)

    def reply(self, messages: Sequence[Message], tools: Sequence[ToolSpec]) -> Reply:
        if not self._replies:
            return Reply()
        resposta = self._replies.pop(0)
        self.consumidas.append(resposta)
        return resposta

    @classmethod
    def from_events(cls, events: Iterable[Mapping[str, Any]]) -> ReplayModel:
        """Builds a model from the ``agent.reply`` events of a trace."""
        return cls(
            reply_from_dict(evento, f"agent.reply #{indice}")
            for indice, evento in enumerate(
                [evento for evento in events if evento.get("event") == "agent.reply"], start=1
            )
        )
