import sys
from pathlib import Path

import pytest

from mcp_mesh.transport import MCPError, StdioSession

STUB = str(Path(__file__).with_name("stub_server.py"))


def sessao() -> StdioSession:
    return StdioSession([sys.executable, STUB], nome="stub")


class TestStdioSession:
    def test_handshake_e_info_do_servidor(self):
        with sessao() as cliente:
            assert cliente.server_info["name"] == "stub"

    def test_lista_ferramentas(self):
        with sessao() as cliente:
            nomes = [item["name"] for item in cliente.listar_ferramentas()]
        assert nomes == ["echo", "soma", "explode"]

    def test_chama_ferramenta(self):
        with sessao() as cliente:
            assert cliente.chamar_ferramenta("echo", {"text": "oi"}) == "oi"
            assert cliente.chamar_ferramenta("soma", {"a": 2, "b": 3}) == "5"

    def test_is_error_vira_excecao(self):
        with sessao() as cliente, pytest.raises(MCPError, match="falha proposital"):
            cliente.chamar_ferramenta("explode", {})

    def test_metodo_desconhecido_vira_excecao(self):
        with sessao() as cliente, pytest.raises(MCPError, match="desconhecido"):
            cliente.request("nao/existe")

    def test_servidor_que_morre_levanta_erro(self):
        cliente = StdioSession([sys.executable, "-c", "print('nada a ver'); raise SystemExit(1)"])
        with pytest.raises(MCPError):
            cliente.iniciar()

    def test_comando_vazio(self):
        with pytest.raises(ValueError):
            StdioSession([])
