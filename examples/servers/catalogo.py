"""Catálogo de exemplo: servidor MCP com duas ferramentas, só com a stdlib."""

from __future__ import annotations

import json
import sys
from typing import Any

CATALOGO: dict[str, dict[str, Any]] = {
    "parafuso-m6": {"nome": "Parafuso M6", "preco": 0.35, "estoque": 1200},
    "parafuso-m8": {"nome": "Parafuso M8", "preco": 0.55, "estoque": 340},
    "porca-m6": {"nome": "Porca M6", "preco": 0.20, "estoque": 880},
}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "buscar",
        "description": "Busca itens do catálogo por termo.",
        "inputSchema": {
            "type": "object",
            "properties": {"termo": {"type": "string"}},
            "required": ["termo"],
        },
    },
    {
        "name": "estoque",
        "description": "Informa o estoque de um SKU.",
        "inputSchema": {
            "type": "object",
            "properties": {"sku": {"type": "string"}},
            "required": ["sku"],
        },
    },
]


def buscar(termo: str) -> str:
    achados = [
        f"{sku}: {item['nome']} (R$ {item['preco']:.2f}, {item['estoque']} em estoque)"
        for sku, item in CATALOGO.items()
        if termo.casefold() in sku.casefold() or termo.casefold() in item["nome"].casefold()
    ]
    return "\n".join(achados) if achados else f"nada encontrado para {termo!r}"


def estoque(sku: str) -> str:
    item = CATALOGO.get(sku)
    if item is None:
        return f"SKU {sku!r} não existe"
    return f"{item['estoque']} unidades de {item['nome']}"


def responder(identificador: int, resultado: dict[str, Any]) -> None:
    print(json.dumps({"jsonrpc": "2.0", "id": identificador, "result": resultado}), flush=True)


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
                    "serverInfo": {"name": "catalogo", "version": "0.1.0"},
                },
            )
        elif metodo == "notifications/initialized":
            continue
        elif metodo == "tools/list":
            responder(identificador, {"tools": TOOLS})
        elif metodo == "tools/call":
            params = mensagem.get("params") or {}
            nome = str(params.get("name"))
            argumentos = params.get("arguments") or {}
            if nome == "buscar":
                texto = buscar(str(argumentos.get("termo", "")))
            elif nome == "estoque":
                texto = estoque(str(argumentos.get("sku", "")))
            else:
                texto = f"ferramenta desconhecida: {nome}"
            responder(
                identificador,
                {"content": [{"type": "text", "text": texto}], "isError": False},
            )


if __name__ == "__main__":
    principal()
