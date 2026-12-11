"""Ferramentas de vários servidores MCP agrupadas em uma malha só."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import TracebackType
from typing import Any

from .transport import MCPError, StdioSession


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """Uma ferramenta MCP, com o nome qualificado pelo servidor."""

    name: str
    server: str
    tool: str
    description: str
    schema: Mapping[str, Any]


class Mesh:
    """Sobe os servidores MCP declarados no fluxo e expõe as ferramentas."""

    def __init__(self, servers: Mapping[str, Sequence[str]]) -> None:
        self._servers = dict(servers)
        self._sessoes: dict[str, StdioSession] = {}
        self._tools: tuple[ToolSpec, ...] = ()

    def __enter__(self) -> Mesh:
        self.connect()
        return self

    def __exit__(
        self,
        tipo: type[BaseException] | None,
        valor: BaseException | None,
        rastro: TracebackType | None,
    ) -> None:
        self.close()

    def connect(self) -> None:
        try:
            for nome, comando in self._servers.items():
                sessao = StdioSession(comando, nome=nome)
                sessao.iniciar()
                self._sessoes[nome] = sessao
            self._tools = tuple(
                ToolSpec(
                    name=f"{nome}.{ferramenta.get('name', '')}",
                    server=nome,
                    tool=str(ferramenta.get("name", "")),
                    description=str(ferramenta.get("description", "")),
                    schema=ferramenta.get("inputSchema") or {},
                )
                for nome, sessao in self._sessoes.items()
                for ferramenta in sessao.listar_ferramentas()
            )
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        for sessao in self._sessoes.values():
            sessao.fechar()
        self._sessoes.clear()
        self._tools = ()

    @property
    def tools(self) -> tuple[ToolSpec, ...]:
        return self._tools

    def select(self, prefixos: Sequence[str]) -> tuple[ToolSpec, ...]:
        """Ferramentas permitidas: ``"servidor.ferramenta"`` ou ``"servidor.*"``."""
        if not prefixos:
            return ()
        escolhidas = [
            spec
            for spec in self._tools
            if any(
                spec.name == prefixo or (prefixo.endswith(".*") and spec.server == prefixo[:-2])
                for prefixo in prefixos
            )
        ]
        desconhecidas = [
            prefixo
            for prefixo in prefixos
            if not any(
                spec.name == prefixo or (prefixo.endswith(".*") and spec.server == prefixo[:-2])
                for spec in self._tools
            )
        ]
        if desconhecidas:
            disponiveis = ", ".join(spec.name for spec in self._tools) or "nenhuma"
            raise MCPError(
                f"Ferramenta(s) não encontrada(s): {', '.join(desconhecidas)}. "
                f"Disponíveis: {disponiveis}."
            )
        return tuple(escolhidas)

    def call(self, name: str, arguments: Mapping[str, Any]) -> str:
        servidor, _, ferramenta = name.partition(".")
        if servidor not in self._sessoes or not ferramenta:
            raise MCPError(f"Ferramenta inválida: {name!r}.")
        return self._sessoes[servidor].chamar_ferramenta(ferramenta, arguments)
