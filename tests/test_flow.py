import json
import sys
from pathlib import Path

import pytest

from mcp_mesh.cli import main
from mcp_mesh.flow import load_flow

STUB = str(Path(__file__).with_name("stub_server.py"))


def escrever_fluxo(tmp_path: Path, texto: str) -> Path:
    caminho = tmp_path / "flow.toml"
    caminho.write_text(texto, encoding="utf-8")
    return caminho


def fluxo_sequencial(tmp_path: Path, extra: str = "") -> Path:
    servidor = STUB.replace("\\", "/")
    python = sys.executable.replace("\\", "/")
    return escrever_fluxo(
        tmp_path,
        f"""
[flow]
name = "teste"
type = "sequential"
script = "script.json"

[servers.stub]
command = ["{python}", "{servidor}"]
{extra}

[[agents]]
name = "a"
prompt = "primeiro"
tools = ["stub.soma"]

[[agents]]
name = "b"
prompt = "segundo"
""",
    )


class TestLoadFlow:
    def test_fluxo_valido(self, tmp_path):
        fluxo = load_flow(fluxo_sequencial(tmp_path))
        assert fluxo.name == "teste"
        assert fluxo.kind == "sequential"
        assert [agente.name for agente in fluxo.agents] == ["a", "b"]
        assert (
            fluxo.servers["stub"][0].replace("\\", "/").endswith("python.exe")
            or Path(fluxo.servers["stub"][0]).exists()
        )

    def test_tipo_invalido(self, tmp_path):
        caminho = escrever_fluxo(
            tmp_path,
            """
[flow]
type = "magia"

[[agents]]
name = "a"
prompt = "x"
""",
        )
        with pytest.raises(ValueError, match="type must be one of"):
            load_flow(caminho)

    def test_sem_agentes(self, tmp_path):
        caminho = escrever_fluxo(tmp_path, '[flow]\ntype = "sequential"\n')
        with pytest.raises(ValueError, match="agents"):
            load_flow(caminho)

    def test_agente_duplicado(self, tmp_path):
        caminho = escrever_fluxo(
            tmp_path,
            """
[flow]
type = "sequential"

[[agents]]
name = "a"
prompt = "x"

[[agents]]
name = "a"
prompt = "y"
""",
        )
        with pytest.raises(ValueError, match="Duplicate"):
            load_flow(caminho)

    def test_supervisor_exige_prompt(self, tmp_path):
        caminho = escrever_fluxo(
            tmp_path,
            """
[flow]
type = "supervisor"

[[agents]]
name = "a"
prompt = "x"
""",
        )
        with pytest.raises(ValueError, match="supervisor_prompt"):
            load_flow(caminho)

    def test_toml_invalido(self, tmp_path):
        caminho = escrever_fluxo(tmp_path, "[flow")
        with pytest.raises(ValueError, match="Invalid TOML"):
            load_flow(caminho)

    def test_comando_de_servidor_invalido(self, tmp_path):
        caminho = escrever_fluxo(
            tmp_path,
            """
[flow]
type = "sequential"

[servers.x]
command = "python"

[[agents]]
name = "a"
prompt = "x"
""",
        )
        with pytest.raises(ValueError, match="command"):
            load_flow(caminho)


class TestCli:
    def test_validate_mostra_agentes(self, tmp_path, capsys):
        assert main(["validate", str(fluxo_sequencial(tmp_path))]) == 0
        saida = capsys.readouterr().out
        assert "flow: teste (sequential)" in saida
        assert "agent a: tools=stub.soma" in saida

    def test_run_de_ponta_a_ponta(self, tmp_path, capsys):
        script = tmp_path / "script.json"
        roteiro = [
            {
                "text": "somando",
                "tool_calls": [{"name": "stub.soma", "arguments": {"a": 1, "b": 2}}],
            },
            {"text": "total 3"},
            {"text": "fim"},
        ]
        script.write_text(json.dumps(roteiro), encoding="utf-8")
        trace = tmp_path / "trace.jsonl"
        caminho = fluxo_sequencial(tmp_path)
        codigo = main(["run", str(caminho), "--task", "some", "--trace", str(trace)])
        assert codigo == 0
        assert "fim" in capsys.readouterr().out
        linhas = trace.read_text(encoding="utf-8").strip().splitlines()
        assert any('"tool.result"' in linha for linha in linhas)

    def test_run_sem_roteiro(self, tmp_path, capsys):
        caminho = escrever_fluxo(
            tmp_path,
            """
[flow]
type = "sequential"

[[agents]]
name = "a"
prompt = "x"
""",
        )
        assert main(["run", str(caminho), "--task", "x"]) == 2
        assert "No model configured" in capsys.readouterr().err

    def test_run_sem_tarefa(self, tmp_path, capsys):
        caminho = fluxo_sequencial(tmp_path)
        (tmp_path / "script.json").write_text('[{"text": "ok"}]', encoding="utf-8")
        assert main(["run", str(caminho)]) == 2
        assert "--task" in capsys.readouterr().err

    def test_versao(self, capsys):
        assert main(["--version"]) == 0
        assert "mcp-mesh 0.1.0" in capsys.readouterr().out
