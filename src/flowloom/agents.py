"""Agente: prompt + ferramentas permitidas + laço de chamadas até a resposta final."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .mesh import Mesh, ToolSpec
from .model import Message, Model, reply_to_dict
from .trace import Trace


class FlowError(RuntimeError):
    """O fluxo não pôde ser executado como declarado."""


@dataclass(frozen=True, slots=True)
class Agent:
    """Um papel do fluxo, declarado no TOML."""

    name: str
    prompt: str
    tools: tuple[str, ...] = ()
    max_steps: int = 4

    def tool_specs(self, mesh: Mesh) -> tuple[ToolSpec, ...]:
        return mesh.select(self.tools)

    def run(self, task: str, mesh: Mesh, model: Model, trace: Trace) -> str:
        """Roda o agente até uma resposta sem chamadas de ferramenta."""
        specs = self.tool_specs(mesh)
        permitidas = {spec.name for spec in specs}
        mensagens: list[Message] = [
            Message("system", self.prompt),
            Message("user", task),
        ]
        trace.event("agent.start", agent=self.name, tools=[spec.name for spec in specs])

        for passo in range(1, self.max_steps + 1):
            resposta = model.reply(mensagens, specs)
            trace.event("agent.reply", agent=self.name, step=passo, **reply_to_dict(resposta))
            if not resposta.tool_calls:
                trace.event("agent.done", agent=self.name, output=resposta.text)
                return resposta.text
            mensagens.append(Message("assistant", resposta.text, tool_calls=resposta.tool_calls))
            for chamada in resposta.tool_calls:
                if chamada.name not in permitidas:
                    raise FlowError(
                        f"Agent {self.name!r} tried to call {chamada.name!r}, "
                        "which is not in its tools allowlist."
                    )
                resultado = mesh.call(chamada.name, chamada.arguments)
                trace.event(
                    "tool.result",
                    agent=self.name,
                    tool=chamada.name,
                    arguments=dict(chamada.arguments),
                    result=resultado,
                )
                mensagens.append(
                    Message(
                        "tool", f"{chamada.name} -> {resultado}".strip(), tool_call_id=chamada.id
                    )
                )
        raise FlowError(f"Agent {self.name!r} exceeded max_steps={self.max_steps}.")


def run_sequential(
    agents: Sequence[Agent],
    task: str,
    mesh: Mesh,
    model: Model,
    trace: Trace,
) -> str:
    """Cada agente recebe a saída do anterior."""
    atual = task
    for agente in agents:
        atual = agente.run(atual, mesh, model, trace)
    return atual


def run_supervisor(
    agents: Sequence[Agent],
    supervisor_prompt: str,
    task: str,
    mesh: Mesh,
    model: Model,
    trace: Trace,
    max_rounds: int = 8,
) -> str:
    """O modelo escolhe o próximo agente (``next=<nome>``) até decidir (``done=<saída>``)."""
    por_nome = {agente.name: agente for agente in agents}
    nomes = ", ".join(por_nome)
    mensagens: list[Message] = [
        Message("system", supervisor_prompt),
        Message("user", f"Task: {task}\nAvailable agents: {nomes}"),
    ]
    for rodada in range(1, max_rounds + 1):
        resposta = model.reply(mensagens, ())
        decisao = resposta.text.strip()
        trace.event("supervisor.decision", round=rodada, decision=decisao)
        if decisao.startswith("done="):
            return decisao.partition("=")[2].strip()
        if decisao.startswith("next="):
            nome = decisao.partition("=")[2].strip()
            if nome not in por_nome:
                raise FlowError(f"Supervisor chose unknown agent {nome!r}.")
            saida = por_nome[nome].run(task, mesh, model, trace)
            trace.event("supervisor.agent_result", agent=nome, output=saida)
            mensagens.append(Message("assistant", decisao))
            mensagens.append(Message("user", f"Result from {nome}: {saida}"))
            continue
        raise FlowError(
            f"Supervisor must answer 'next=<agent>' or 'done=<output>', received {decisao!r}."
        )
    raise FlowError(f"Supervisor exceeded max_rounds={max_rounds}.")
