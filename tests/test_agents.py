import sys
from pathlib import Path

import pytest

from flowloom.agents import Agent, FlowError, run_sequential, run_supervisor
from flowloom.mesh import Mesh
from flowloom.model import Reply, ScriptedModel, ToolCall
from flowloom.trace import Trace

STUB = str(Path(__file__).with_name("stub_server.py"))


@pytest.fixture()
def mesh():
    with Mesh({"stub": [sys.executable, STUB]}) as malha:
        yield malha


class TestAgent:
    def test_resposta_direta_sem_ferramenta(self, mesh):
        agente = Agent(name="eco", prompt="responda")
        modelo = ScriptedModel([Reply(text="pronto")])
        with Trace() as trace:
            assert agente.run("oi", mesh, modelo, trace) == "pronto"
        assert [evento["event"] for evento in trace.events] == [
            "agent.start",
            "agent.reply",
            "agent.done",
        ]

    def test_chama_ferramenta_e_usa_o_resultado(self, mesh):
        agente = Agent(name="calc", prompt="calcule", tools=("stub.soma",))
        modelo = ScriptedModel(
            [
                Reply(tool_calls=(ToolCall("stub.soma", {"a": 20, "b": 22}),)),
                Reply(text="a resposta é 42"),
            ]
        )
        with Trace() as trace:
            assert agente.run("quanto é 20+22?", mesh, modelo, trace) == "a resposta é 42"
        resultados = [e for e in trace.events if e["event"] == "tool.result"]
        assert resultados[0]["result"] == "42"

    def test_ferramenta_fora_da_allowlist_falha(self, mesh):
        agente = Agent(name="curto", prompt="x", tools=("stub.echo",))
        modelo = ScriptedModel([Reply(tool_calls=(ToolCall("stub.soma", {"a": 1, "b": 1}),))])
        with Trace() as trace, pytest.raises(FlowError, match="allowlist"):
            agente.run("x", mesh, modelo, trace)

    def test_max_steps_excedido(self, mesh):
        agente = Agent(name="loop", prompt="x", tools=("stub.echo",), max_steps=2)
        modelo = ScriptedModel(
            [
                Reply(tool_calls=(ToolCall("stub.echo", {"text": "a"}),)),
                Reply(tool_calls=(ToolCall("stub.echo", {"text": "b"}),)),
            ]
        )
        with Trace() as trace, pytest.raises(FlowError, match="max_steps"):
            agente.run("x", mesh, modelo, trace)


class TestFluxos:
    def test_sequencial_passa_a_saida_adiante(self, mesh):
        agentes = [Agent(name="a", prompt="a"), Agent(name="b", prompt="b")]
        modelo = ScriptedModel([Reply(text="primeiro"), Reply(text="segundo")])
        with Trace() as trace:
            assert run_sequential(agentes, "tarefa", mesh, modelo, trace) == "segundo"
        assert modelo.consumidas[1].text == "segundo"

    def test_supervisor_decide_e_encerra(self, mesh):
        agentes = [Agent(name="eco", prompt="eco", tools=("stub.echo",))]
        modelo = ScriptedModel(
            [
                Reply(text="next=eco"),
                Reply(tool_calls=(ToolCall("stub.echo", {"text": "dados"}),)),
                Reply(text="usei os dados"),
                Reply(text="done=resumo final"),
            ]
        )
        with Trace() as trace:
            saida = run_supervisor(agentes, "você é o supervisor", "tarefa", mesh, modelo, trace)
        assert saida == "resumo final"

    def test_supervisor_com_agente_desconhecido(self, mesh):
        agentes = [Agent(name="eco", prompt="eco")]
        modelo = ScriptedModel([Reply(text="next=fantasma")])
        with Trace() as trace, pytest.raises(FlowError, match="unknown agent"):
            run_supervisor(agentes, "supervisor", "tarefa", mesh, modelo, trace)

    def test_supervisor_com_resposta_invalida(self, mesh):
        agentes = [Agent(name="eco", prompt="eco")]
        modelo = ScriptedModel([Reply(text="faz aí")])
        with Trace() as trace, pytest.raises(FlowError, match="next=<agent>"):
            run_supervisor(agentes, "supervisor", "tarefa", mesh, modelo, trace)

    def test_supervisor_com_max_rounds(self, mesh):
        agentes = [Agent(name="eco", prompt="eco")]
        modelo = ScriptedModel([Reply(text="next=eco")] * 3)
        with Trace() as trace, pytest.raises(FlowError, match="max_rounds"):
            run_supervisor(agentes, "supervisor", "tarefa", mesh, modelo, trace, max_rounds=2)
