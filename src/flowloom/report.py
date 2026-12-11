"""Token and cost accounting from a recorded trace."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any


@dataclass(frozen=True, slots=True)
class AgentUsage:
    """What one agent spent across its replies."""

    agent: str
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cost: float = 0.0

    def plus(self, prompt: int, completion: int, total: int, cost: float) -> AgentUsage:
        return AgentUsage(
            agent=self.agent,
            calls=self.calls + 1,
            prompt_tokens=self.prompt_tokens + prompt,
            completion_tokens=self.completion_tokens + completion,
            total_tokens=self.total_tokens + total,
            cost=self.cost + cost,
        )


@dataclass(frozen=True, slots=True)
class Report:
    """Aggregated usage for a run."""

    flow: str
    agents: Mapping[str, AgentUsage]
    price_input: float = 0.0
    price_output: float = 0.0

    @property
    def calls(self) -> int:
        return sum(usage.calls for usage in self.agents.values())

    @property
    def prompt_tokens(self) -> int:
        return sum(usage.prompt_tokens for usage in self.agents.values())

    @property
    def completion_tokens(self) -> int:
        return sum(usage.completion_tokens for usage in self.agents.values())

    @property
    def total_tokens(self) -> int:
        return sum(usage.total_tokens for usage in self.agents.values())

    @property
    def cost(self) -> float:
        return sum(usage.cost for usage in self.agents.values())

    def as_dict(self) -> dict[str, Any]:
        return {
            "flow": self.flow,
            "price_input": self.price_input,
            "price_output": self.price_output,
            "agents": {
                nome: {
                    "calls": usage.calls,
                    "prompt_tokens": usage.prompt_tokens,
                    "completion_tokens": usage.completion_tokens,
                    "total_tokens": usage.total_tokens,
                    "cost": round(usage.cost, 6),
                }
                for nome, usage in self.agents.items()
            },
            "total": {
                "calls": self.calls,
                "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens,
                "total_tokens": self.total_tokens,
                "cost": round(self.cost, 6),
            },
        }


def custo(
    prompt_tokens: int, completion_tokens: int, price_input: float, price_output: float
) -> float:
    """Cost in USD for the given token counts and per-million-token prices."""
    return prompt_tokens / 1_000_000 * price_input + completion_tokens / 1_000_000 * price_output


def build_report(
    events: Iterable[Mapping[str, Any]],
    price_input: float = 0.0,
    price_output: float = 0.0,
) -> Report:
    """Aggregates ``agent.reply`` usage events, per agent."""
    fluxo = "unknown"
    por_agente: dict[str, AgentUsage] = {}
    for evento in events:
        if evento.get("event") == "flow.start":
            fluxo = str(evento.get("flow") or fluxo)
            continue
        if evento.get("event") != "agent.reply":
            continue
        agente = str(evento.get("agent") or "unknown")
        uso = evento.get("usage") or {}
        prompt = int(uso.get("prompt_tokens") or 0)
        completion = int(uso.get("completion_tokens") or 0)
        total = int(uso.get("total_tokens") or 0) or prompt + completion
        valor = custo(prompt, completion, price_input, price_output)
        atual = por_agente.get(agente, AgentUsage(agent=agente))
        por_agente[agente] = atual.plus(prompt, completion, total, valor)
    return Report(
        flow=fluxo,
        agents=MappingProxyType(dict(sorted(por_agente.items()))),
        price_input=price_input,
        price_output=price_output,
    )
