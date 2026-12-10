"""Modelo de linguagem: protocolo mínimo e um modelo roteirizado (determinístico)."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from .mesh import ToolSpec


@dataclass(frozen=True, slots=True)
class Message:
    role: str
    content: str


@dataclass(frozen=True, slots=True)
class ToolCall:
    name: str
    arguments: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Reply:
    text: str = ""
    tool_calls: tuple[ToolCall, ...] = ()


@runtime_checkable
class Model(Protocol):
    """Contrato de um modelo: recebe a conversa e devolve texto e/ou chamadas."""

    def reply(self, messages: Sequence[Message], tools: Sequence[ToolSpec]) -> Reply:
        """Devolve a próxima resposta do modelo."""


class ScriptedModel:
    """Modelo determinístico: devolve respostas pré-gravadas, em ordem.

    Usado nos testes e em demonstrações, sem rede. Quando o roteiro acaba,
    devolve uma resposta vazia.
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
        """Lê um roteiro: lista de ``{"text": ..., "tool_calls": [...]}``."""
        arquivo = Path(caminho)
        try:
            dados = json.loads(arquivo.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as erro:
            raise ValueError(f"Invalid script JSON in {arquivo.name}: {erro}") from erro
        if not isinstance(dados, list):
            raise ValueError(f"{arquivo.name}: script must be a list of replies.")
        respostas: list[Reply] = []
        for indice, item in enumerate(dados, start=1):
            if not isinstance(item, Mapping):
                raise ValueError(f"{arquivo.name}: reply {indice} must be an object.")
            chamadas = item.get("tool_calls") or []
            if not isinstance(chamadas, list):
                raise ValueError(f"{arquivo.name}: reply {indice} has invalid 'tool_calls'.")
            respostas.append(
                Reply(
                    text=str(item.get("text", "")),
                    tool_calls=tuple(
                        ToolCall(
                            name=str(chamada.get("name", "")),
                            arguments=dict(chamada.get("arguments") or {}),
                        )
                        for chamada in chamadas
                        if isinstance(chamada, Mapping)
                    ),
                )
            )
        return cls(respostas)
