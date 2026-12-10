import json
import sys
from pathlib import Path

import pytest

from mcp_mesh.cli import main
from mcp_mesh.model import ReplayModel, Reply, ToolCall
from mcp_mesh.trace import compare_events, load_events

STUB = str(Path(__file__).with_name("stub_server.py")).replace("\\", "/")
PYTHON = sys.executable.replace("\\", "/")


def escrever_fluxo(tmp_path: Path) -> Path:
    caminho = tmp_path / "flow.toml"
    caminho.write_text(
        f"""
[flow]
name = "replay-test"
type = "sequential"
script = "script.json"

[servers.stub]
command = ["{PYTHON}", "{STUB}"]

[[agents]]
name = "a"
prompt = "some"
tools = ["stub.soma"]
""",
        encoding="utf-8",
    )
    (tmp_path / "script.json").write_text(
        json.dumps(
            [
                {
                    "text": "somando",
                    "tool_calls": [{"name": "stub.soma", "arguments": {"a": 1, "b": 2}}],
                },
                {"text": "total 3"},
            ]
        ),
        encoding="utf-8",
    )
    return caminho


class TestLoadEvents:
    def test_le_jsonl_ignorando_linhas_vazias(self, tmp_path):
        arquivo = tmp_path / "t.jsonl"
        arquivo.write_text('{"event": "a"}\n\n{"event": "b"}\n', encoding="utf-8")
        assert [evento["event"] for evento in load_events(arquivo)] == ["a", "b"]

    def test_json_invalido(self, tmp_path):
        arquivo = tmp_path / "t.jsonl"
        arquivo.write_text("{nao\n", encoding="utf-8")
        with pytest.raises(ValueError, match="line 1"):
            load_events(arquivo)


class TestCompareEvents:
    def test_identicos_ignoram_timestamp(self):
        a = [{"ts": 1, "event": "x", "agent": "a"}]
        b = [{"ts": 99, "event": "x", "agent": "a"}]
        assert compare_events(a, b) == []

    def test_divergencia_de_valor(self):
        a = [{"ts": 1, "event": "x", "agent": "a"}]
        b = [{"ts": 1, "event": "x", "agent": "b"}]
        assert len(compare_events(a, b)) == 1

    def test_evento_extra_no_replay(self):
        assert "extra" in compare_events([], [{"event": "x"}])[0]

    def test_evento_faltando_no_replay(self):
        assert "missing" in compare_events([{"event": "x"}], [])[0]


class TestReplayModel:
    def test_reconstroi_respostas_do_trace(self):
        eventos = [
            {"event": "flow.start"},
            {
                "event": "agent.reply",
                "text": "",
                "tool_calls": [{"name": "a.b", "arguments": {"x": 1}}],
            },
            {"event": "agent.reply", "text": "fim"},
        ]
        modelo = ReplayModel.from_events(eventos)
        assert len(modelo) == 2
        primeira = modelo.reply([], [])
        assert primeira.tool_calls == (ToolCall("a.b", {"x": 1}, ""),)
        assert modelo.reply([], []) == Reply(text="fim")


class TestComandoReplay:
    def test_replay_identico(self, tmp_path, capsys):
        fluxo = escrever_fluxo(tmp_path)
        trace = tmp_path / "run.jsonl"
        assert main(["run", str(fluxo), "--task", "some", "--trace", str(trace)]) == 0
        capsys.readouterr()

        assert main(["replay", str(trace)]) == 0
        saida = capsys.readouterr().out
        assert "trace identical" in saida
        assert "output: total 3" in saida

    def test_replay_grava_novo_trace(self, tmp_path):
        fluxo = escrever_fluxo(tmp_path)
        trace = tmp_path / "run.jsonl"
        main(["run", str(fluxo), "--task", "some", "--trace", str(trace)])
        novo = tmp_path / "novo.jsonl"
        assert main(["replay", str(trace), "--trace-out", str(novo)]) == 0
        assert len(load_events(novo)) == len(load_events(trace))

    def test_replay_detecta_divergencia(self, tmp_path, capsys):
        fluxo = escrever_fluxo(tmp_path)
        trace = tmp_path / "run.jsonl"
        main(["run", str(fluxo), "--task", "some", "--trace", str(trace)])
        capsys.readouterr()

        adulterado = trace.read_text(encoding="utf-8").replace('"result": "3"', '"result": "999"')
        trace.write_text(adulterado, encoding="utf-8")

        assert main(["replay", str(trace)]) == 1
        assert "divergences" in capsys.readouterr().out

    def test_replay_sem_source(self, tmp_path, capsys):
        trace = tmp_path / "vazio.jsonl"
        trace.write_text('{"event": "flow.start", "flow": "x", "task": "t"}\n', encoding="utf-8")
        assert main(["replay", str(trace)]) == 2
        assert "source" in capsys.readouterr().err

    def test_replay_sem_flow_start(self, tmp_path, capsys):
        trace = tmp_path / "vazio.jsonl"
        trace.write_text('{"event": "agent.start"}\n', encoding="utf-8")
        assert main(["replay", str(trace)]) == 2
        assert "flow.start" in capsys.readouterr().err
