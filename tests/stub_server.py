"""Servidor MCP mínimo usado nos testes (JSON-RPC sobre stdin/stdout)."""

from __future__ import annotations

import json
import sys
from typing import Any

TOOLS: list[dict[str, Any]] = [
    {
        "name": "echo",
        "description": "Devolve o texto recebido.",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
    {
        "name": "soma",
        "description": "Soma dois números.",
        "inputSchema": {
            "type": "object",
            "properties": {"a": {"type": "number"}, "b": {"type": "number"}},
            "required": ["a", "b"],
        },
    },
    {
        "name": "explode",
        "description": "Sempre falha (para testar isError).",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def responder(identificador: int, resultado: dict[str, Any]) -> None:
    print(json.dumps({"jsonrpc": "2.0", "id": identificador, "result": resultado}), flush=True)


def erro(identificador: int, mensagem: str) -> None:
    print(
        json.dumps(
            {"jsonrpc": "2.0", "id": identificador, "error": {"code": -1, "message": mensagem}}
        ),
        flush=True,
    )


def chamar(nome: str, argumentos: dict[str, Any]) -> tuple[str, bool]:
    if nome == "echo":
        return str(argumentos.get("text", "")), False
    if nome == "soma":
        return str(int(argumentos.get("a", 0)) + int(argumentos.get("b", 0))), False
    if nome == "explode":
        return "falha proposital", True
    return f"ferramenta desconhecida: {nome}", True


def principal() -> None:
    for linha in sys.stdin:
        linha = linha.strip()
        if not linha:
            continue
        mensagem = json.loads(linha)
        metodo = mensagem.get("method")
        identificador = mensagem.get("id")
        if metodo == "initialize":
            responder(
                identificador,
                {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "stub", "version": "0.0.1"},
                },
            )
        elif metodo == "notifications/initialized":
            continue
        elif metodo == "tools/list":
            responder(identificador, {"tools": TOOLS})
        elif metodo == "tools/call":
            params = mensagem.get("params") or {}
            texto, falhou = chamar(str(params.get("name")), params.get("arguments") or {})
            responder(
                identificador,
                {"content": [{"type": "text", "text": texto}], "isError": falhou},
            )
        elif identificador is not None:
            erro(identificador, f"método desconhecido: {metodo}")


if __name__ == "__main__":
    principal()
