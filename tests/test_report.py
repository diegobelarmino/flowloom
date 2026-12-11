import json

import pytest

from flowloom.cli import main
from flowloom.report import build_report, custo


def evento(agente: str, prompt: int, completion: int, total: int | None = None) -> dict:
    return {
        "event": "agent.reply",
        "agent": agente,
        "usage": {
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "total_tokens": total if total is not None else prompt + completion,
        },
    }


class TestCusto:
    def test_preco_por_milhao(self):
        assert custo(1_000_000, 0, 0.27, 1.10) == pytest.approx(0.27)
        assert custo(0, 1_000_000, 0.27, 1.10) == pytest.approx(1.10)

    def test_sem_preco_e_zero(self):
        assert custo(5000, 5000, 0.0, 0.0) == 0.0


class TestBuildReport:
    def test_agrega_por_agente(self):
        eventos = [
            {"event": "flow.start", "flow": "demo"},
            evento("pesquisador", 100, 10),
            evento("pesquisador", 200, 20),
            evento("relator", 50, 5),
        ]
        relatorio = build_report(eventos, price_input=1.0, price_output=2.0)
        assert relatorio.flow == "demo"
        assert relatorio.calls == 3
        assert relatorio.prompt_tokens == 350
        assert relatorio.completion_tokens == 35
        assert relatorio.agents["pesquisador"].calls == 2
        assert relatorio.agents["pesquisador"].prompt_tokens == 300
        esperado = 350 / 1_000_000 * 1.0 + 35 / 1_000_000 * 2.0
        assert relatorio.cost == pytest.approx(esperado)

    def test_eventos_sem_uso_nao_quebram(self):
        eventos = [
            {"event": "agent.reply", "agent": "a", "text": "sem usage"},
            {"event": "tool.result", "agent": "a"},
        ]
        relatorio = build_report(eventos)
        assert relatorio.calls == 1
        assert relatorio.total_tokens == 0

    def test_total_ausente_usa_soma(self):
        relatorio = build_report([evento("a", 7, 3, total=0)])
        assert relatorio.total_tokens == 10

    def test_fluxo_desconhecido(self):
        assert build_report([]).flow == "unknown"


class TestComandoReport:
    def test_saida_texto(self, tmp_path, capsys):
        trace = tmp_path / "run.jsonl"
        trace.write_text(
            json.dumps({"event": "flow.start", "flow": "demo"})
            + "\n"
            + json.dumps(evento("a", 1000, 100))
            + "\n",
            encoding="utf-8",
        )
        assert main(["report", str(trace), "--price-in", "1", "--price-out", "2"]) == 0
        saida = capsys.readouterr().out
        assert "flow: demo" in saida
        assert "a" in saida
        assert "1100" in saida

    def test_saida_json(self, tmp_path, capsys):
        trace = tmp_path / "run.jsonl"
        trace.write_text(json.dumps(evento("a", 10, 5)) + "\n", encoding="utf-8")
        main(["report", str(trace), "--json"])
        dados = json.loads(capsys.readouterr().out)
        assert dados["total"]["calls"] == 1
        assert dados["total"]["total_tokens"] == 15
        assert dados["agents"]["a"]["completion_tokens"] == 5

    def test_trace_sem_uso_avisa(self, tmp_path, capsys):
        trace = tmp_path / "run.jsonl"
        trace.write_text(json.dumps({"event": "flow.start", "flow": "x"}) + "\n", encoding="utf-8")
        assert main(["report", str(trace)]) == 0
        assert "no usage recorded" in capsys.readouterr().out

    def test_trace_com_chamadas_e_sem_tokens_avisa(self, tmp_path, capsys):
        trace = tmp_path / "run.jsonl"
        trace.write_text(json.dumps(evento("a", 0, 0)) + "\n", encoding="utf-8")
        assert main(["report", str(trace)]) == 0
        assert "no usage recorded" in capsys.readouterr().out

    def test_trace_inexistente(self, tmp_path, capsys):
        assert main(["report", str(tmp_path / "nao.jsonl")]) == 2
        assert "erro" in capsys.readouterr().err
