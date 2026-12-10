"""Trace em JSONL: uma linha por evento, com carimbo de tempo."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from types import TracebackType
from typing import Any, TextIO


def load_events(path: str | Path) -> list[dict[str, Any]]:
    """Reads a JSONL trace, skipping blank lines."""
    arquivo = Path(path)
    eventos: list[dict[str, Any]] = []
    for numero, linha in enumerate(arquivo.read_text(encoding="utf-8").splitlines(), 1):
        linha = linha.strip()
        if not linha:
            continue
        try:
            evento = json.loads(linha)
        except json.JSONDecodeError as erro:
            raise ValueError(f"{arquivo.name} line {numero}: invalid JSON ({erro}).") from erro
        if not isinstance(evento, dict):
            raise ValueError(f"{arquivo.name} line {numero}: event must be an object.")
        eventos.append(evento)
    return eventos


def _assinatura(evento: dict[str, Any]) -> str:
    corpo = {chave: valor for chave, valor in evento.items() if chave != "ts"}
    return json.dumps(corpo, sort_keys=True, ensure_ascii=False)


def compare_events(original: list[dict[str, Any]], replay: list[dict[str, Any]]) -> list[str]:
    """Returns a human-readable divergence per mismatched event (timestamps ignored)."""
    divergencias: list[str] = []
    for indice in range(max(len(original), len(replay))):
        esquerda = original[indice] if indice < len(original) else None
        direita = replay[indice] if indice < len(replay) else None
        if esquerda is None:
            divergencias.append(
                f"#{indice + 1}: extra event in replay: {_assinatura(direita or {})}"
            )
        elif direita is None:
            divergencias.append(f"#{indice + 1}: missing event in replay: {_assinatura(esquerda)}")
        elif _assinatura(esquerda) != _assinatura(direita):
            divergencias.append(
                f"#{indice + 1}: expected {_assinatura(esquerda)} got {_assinatura(direita)}"
            )
    return divergencias


@dataclass(slots=True)
class Trace:
    """Grava os eventos da execução; ``path=None`` guarda só em memória."""

    path: Path | None = None
    events: list[dict[str, Any]] = field(default_factory=list)
    _arquivo: TextIO | None = field(default=None, repr=False)

    def __enter__(self) -> Trace:
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._arquivo = self.path.open("w", encoding="utf-8", newline="\n")
        return self

    def __exit__(
        self,
        tipo: type[BaseException] | None,
        valor: BaseException | None,
        rastro: TracebackType | None,
    ) -> None:
        self.close()

    def event(self, name: str, **data: Any) -> None:
        registro = {"ts": round(time.time(), 3), "event": name, **data}
        self.events.append(registro)
        if self._arquivo is not None:
            self._arquivo.write(json.dumps(registro, ensure_ascii=False) + "\n")
            self._arquivo.flush()

    def close(self) -> None:
        if self._arquivo is not None:
            self._arquivo.close()
            self._arquivo = None
