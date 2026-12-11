"""Minimal MCP client over stdio, using only the standard library.

One :class:`StdioSession` speaks JSON-RPC 2.0 to a single server process:
``initialize`` handshake, ``tools/list`` and ``tools/call``.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Mapping, Sequence
from types import TracebackType
from typing import Any

PROTOCOL_VERSION = "2025-06-18"

_TIMEOUT_PADRAO = 20.0


class MCPError(RuntimeError):
    """The server answered with an error, or the transport broke."""


class StdioSession:
    """A running MCP server plus the JSON-RPC conversation with it."""

    def __init__(self, command: Sequence[str], nome: str = "mcp") -> None:
        if not command:
            raise ValueError("Server command cannot be empty.")
        self.nome = nome
        self._processo = subprocess.Popen(
            list(command),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        self._proximo_id = 0
        self.server_info: dict[str, Any] = {}

    # -- ciclo de vida ---------------------------------------------------

    def __enter__(self) -> StdioSession:
        self.iniciar()
        return self

    def __exit__(
        self,
        tipo: type[BaseException] | None,
        valor: BaseException | None,
        rastro: TracebackType | None,
    ) -> None:
        self.fechar()

    def iniciar(self, cliente: str = "flowloom") -> None:
        """Runs the MCP handshake."""
        resposta = self.request(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": cliente, "version": "0.1.0"},
            },
        )
        self.server_info = resposta.get("serverInfo", {})
        self.notify("notifications/initialized")

    def fechar(self) -> None:
        if self._processo.stdin and not self._processo.stdin.closed:
            self._processo.stdin.close()
        try:
            self._processo.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self._processo.kill()
            self._processo.wait(timeout=5)

    # -- transporte ------------------------------------------------------

    def _enviar(self, mensagem: Mapping[str, Any]) -> None:
        if self._processo.stdin is None:
            raise MCPError(f"{self.nome}: process is not running.")
        try:
            self._processo.stdin.write(json.dumps(mensagem, ensure_ascii=False) + "\n")
            self._processo.stdin.flush()
        except (BrokenPipeError, ValueError) as erro:
            raise MCPError(f"{self.nome}: server is gone ({erro}).") from erro

    def _ler(self) -> dict[str, Any]:
        if self._processo.stdout is None:
            raise MCPError(f"{self.nome}: process has no stdout.")
        while True:
            linha = self._processo.stdout.readline()
            if not linha:
                self._morreu("server closed stdout")
            linha = linha.strip()
            if not linha:
                continue
            try:
                return json.loads(linha)
            except json.JSONDecodeError:
                # Servidores podem logar em stdout; ignora linhas que não são JSON-RPC.
                continue

    def _morreu(self, motivo: str) -> None:
        erro = ""
        if self._processo.stderr is not None:
            erro = self._processo.stderr.read().strip()
        detalhe = f" ({erro.splitlines()[-1]})" if erro else ""
        raise MCPError(f"{self.nome}: {motivo}{detalhe}")

    def request(self, metodo: str, params: Mapping[str, Any] | None = None) -> dict[str, Any]:
        self._proximo_id += 1
        identificador = self._proximo_id
        mensagem: dict[str, Any] = {"jsonrpc": "2.0", "id": identificador, "method": metodo}
        if params is not None:
            mensagem["params"] = dict(params)
        self._enviar(mensagem)
        while True:
            resposta = self._ler()
            if resposta.get("id") != identificador:
                continue
            if "error" in resposta:
                erro = resposta["error"] or {}
                raise MCPError(f"{self.nome}: {metodo} falhou: {erro.get('message', erro)}")
            resultado = resposta.get("result")
            return resultado if isinstance(resultado, dict) else {}

    def notify(self, metodo: str, params: Mapping[str, Any] | None = None) -> None:
        mensagem: dict[str, Any] = {"jsonrpc": "2.0", "method": metodo}
        if params is not None:
            mensagem["params"] = dict(params)
        self._enviar(mensagem)

    # -- ferramentas -----------------------------------------------------

    def listar_ferramentas(self) -> tuple[dict[str, Any], ...]:
        resposta = self.request("tools/list")
        ferramentas = resposta.get("tools", [])
        return tuple(item for item in ferramentas if isinstance(item, dict))

    def chamar_ferramenta(self, nome: str, argumentos: Mapping[str, Any]) -> str:
        resposta = self.request("tools/call", {"name": nome, "arguments": dict(argumentos)})
        conteudo = resposta.get("content") or []
        textos = [
            str(item.get("text", ""))
            for item in conteudo
            if isinstance(item, dict) and item.get("type") == "text"
        ]
        saida = "\n".join(texto for texto in textos if texto)
        if resposta.get("isError"):
            raise MCPError(saida or f"{self.nome}: tool {nome!r} failed")
        return saida
