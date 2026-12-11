import sys
from pathlib import Path

import pytest

from flowloom.mesh import Mesh
from flowloom.transport import MCPError

STUB = str(Path(__file__).with_name("stub_server.py"))


def malha() -> Mesh:
    return Mesh({"stub": [sys.executable, STUB]})


class TestMesh:
    def test_qualifica_ferramentas_com_o_servidor(self):
        with malha() as mesh:
            nomes = [spec.name for spec in mesh.tools]
        assert nomes == ["stub.echo", "stub.soma", "stub.explode"]

    def test_select_por_nome_exato_e_prefixo(self):
        with malha() as mesh:
            assert [s.name for s in mesh.select(["stub.echo"])] == ["stub.echo"]
            assert len(mesh.select(["stub.*"])) == 3
            assert mesh.select([]) == ()

    def test_select_de_ferramenta_inexistente_lista_as_disponiveis(self):
        with malha() as mesh, pytest.raises(MCPError, match="Disponíveis"):
            mesh.select(["stub.naoexiste"])

    def test_call_roteia_para_o_servidor(self):
        with malha() as mesh:
            assert mesh.call("stub.soma", {"a": 40, "b": 2}) == "42"

    def test_call_com_nome_invalido(self):
        with malha() as mesh, pytest.raises(MCPError, match="inválida"):
            mesh.call("stub", {})
