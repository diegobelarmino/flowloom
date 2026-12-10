"""Trace em JSONL: uma linha por evento, com carimbo de tempo."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from types import TracebackType
from typing import Any, TextIO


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
