"""OpenAI-compatible chat-completions adapter.

Works with any endpoint that speaks the OpenAI chat-completions protocol, including
DeepSeek (``https://api.deepseek.com``), OpenAI, Together, vLLM and Ollama's
OpenAI-compatible mode. Only the standard library is used.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from typing import Any

from .mesh import ToolSpec
from .model import Message, ModelError, Reply, ToolCall, usage_from_dict

BASE_URL_OPENAI = "https://api.openai.com/v1"
BASE_URL_DEEPSEEK = "https://api.deepseek.com/v1"
MODEL_DEEPSEEK = "deepseek-chat"

_INVALIDO = re.compile(r"[^A-Za-z0-9_-]")


def _nome_api(name: str) -> str:
    """``server.tool`` -> ``server__tool`` (the API rejects dots in function names)."""
    return _INVALIDO.sub("_", name.replace(".", "__"))


class OpenAICompatModel:
    """Calls ``POST {base_url}/chat/completions`` with tool support."""

    def __init__(
        self,
        model: str = MODEL_DEEPSEEK,
        base_url: str = BASE_URL_DEEPSEEK,
        api_key: str | None = None,
        api_key_env: str = "DEEPSEEK_API_KEY",
        temperature: float = 0.0,
        timeout: float = 90.0,
        extra_body: Mapping[str, Any] | None = None,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.temperature = temperature
        self.timeout = timeout
        self.extra_body = dict(extra_body or {})
        self._api_key_env = api_key_env
        self.api_key = api_key or os.environ.get(api_key_env, "")
        if not self.api_key:
            raise ModelError(f"Missing API key: set {api_key_env} (or pass api_key=...).")

    # -- serialização ----------------------------------------------------

    def _mensagem(self, mensagem: Message) -> dict[str, Any]:
        if mensagem.role == "tool":
            return {
                "role": "tool",
                "tool_call_id": mensagem.tool_call_id or "call_0",
                "content": mensagem.content,
            }
        dados: dict[str, Any] = {"role": mensagem.role, "content": mensagem.content}
        if mensagem.role == "assistant" and mensagem.tool_calls:
            dados["content"] = mensagem.content or None
            dados["tool_calls"] = [
                {
                    "id": chamada.id or f"call_{indice}",
                    "type": "function",
                    "function": {
                        "name": _nome_api(chamada.name),
                        "arguments": json.dumps(dict(chamada.arguments), ensure_ascii=False),
                    },
                }
                for indice, chamada in enumerate(mensagem.tool_calls)
            ]
        return dados

    def _ferramenta(self, spec: ToolSpec) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": _nome_api(spec.name),
                "description": spec.description,
                "parameters": dict(spec.schema),
            },
        }

    # -- chamada ---------------------------------------------------------

    def reply(self, messages: Sequence[Message], tools: Sequence[ToolSpec]) -> Reply:
        corpo: dict[str, Any] = {
            "model": self.model,
            "messages": [self._mensagem(mensagem) for mensagem in messages],
            "temperature": self.temperature,
        }
        if tools:
            corpo["tools"] = [self._ferramenta(spec) for spec in tools]
            corpo["tool_choice"] = "auto"
        corpo.update(self.extra_body)

        pedido = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(corpo, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "User-Agent": "mcp-mesh",
            },
        )
        try:
            with urllib.request.urlopen(pedido, timeout=self.timeout) as resposta:
                dados = json.loads(resposta.read())
        except urllib.error.HTTPError as erro:
            detalhe = erro.read().decode("utf-8", "replace")[:500]
            raise ModelError(f"{self.base_url}: HTTP {erro.code}: {detalhe}") from erro
        except urllib.error.URLError as erro:
            raise ModelError(f"{self.base_url}: {erro.reason}") from erro
        except json.JSONDecodeError as erro:
            raise ModelError(f"{self.base_url}: invalid JSON response ({erro}).") from erro
        return self._resposta(dados)

    def _resposta(self, dados: Mapping[str, Any]) -> Reply:
        escolhas = dados.get("choices")
        if not isinstance(escolhas, list) or not escolhas:
            raise ModelError(f"Response without choices: {json.dumps(dados)[:200]}")
        mensagem = escolhas[0].get("message") or {}
        chamadas = []
        for item in mensagem.get("tool_calls") or []:
            funcao = item.get("function") or {}
            bruto = funcao.get("arguments") or "{}"
            try:
                argumentos = json.loads(bruto) if isinstance(bruto, str) else dict(bruto)
            except json.JSONDecodeError as erro:
                raise ModelError(
                    f"Invalid tool arguments for {funcao.get('name')!r}: {bruto}"
                ) from erro
            chamadas.append(
                ToolCall(
                    name=str(funcao.get("name", "")).replace("__", "."),
                    arguments=argumentos,
                    id=str(item.get("id", "")),
                )
            )
        return Reply(
            text=str(mensagem.get("content") or ""),
            tool_calls=tuple(chamadas),
            usage=usage_from_dict(dados.get("usage")),
        )
