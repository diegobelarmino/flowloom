"""Example catalog: an MCP server with two tools, stdlib only."""

from __future__ import annotations

import json
import sys
from typing import Any

CATALOG: dict[str, dict[str, Any]] = {
    "bolt-m6": {"name": "M6 bolt", "price": 0.35, "stock": 1200},
    "bolt-m8": {"name": "M8 bolt", "price": 0.55, "stock": 340},
    "nut-m6": {"name": "M6 nut", "price": 0.20, "stock": 880},
}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "search",
        "description": "Search catalog items by term.",
        "inputSchema": {
            "type": "object",
            "properties": {"term": {"type": "string"}},
            "required": ["term"],
        },
    },
    {
        "name": "stock",
        "description": "Report the stock of a SKU.",
        "inputSchema": {
            "type": "object",
            "properties": {"sku": {"type": "string"}},
            "required": ["sku"],
        },
    },
]


def search(term: str) -> str:
    found = [
        f"{sku}: {item['name']} (${item['price']:.2f}, {item['stock']} in stock)"
        for sku, item in CATALOG.items()
        if term.casefold() in sku.casefold() or term.casefold() in item["name"].casefold()
    ]
    return "\n".join(found) if found else f"nothing found for {term!r}"


def stock(sku: str) -> str:
    item = CATALOG.get(sku)
    if item is None:
        return f"SKU {sku!r} does not exist"
    return f"{item['stock']} units of {item['name']}"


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
                    "serverInfo": {"name": "catalog", "version": "0.1.0"},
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
            if nome == "search":
                texto = search(str(argumentos.get("term", "")))
            elif nome == "stock":
                texto = stock(str(argumentos.get("sku", "")))
            else:
                texto = f"unknown tool: {nome}"
            responder(
                identificador,
                {"content": [{"type": "text", "text": texto}], "isError": False},
            )


if __name__ == "__main__":
    principal()
