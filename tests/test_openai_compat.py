import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from mcp_mesh.flow import load_flow
from mcp_mesh.mesh import ToolSpec
from mcp_mesh.model import Message, ModelError, ToolCall
from mcp_mesh.openai_compat import BASE_URL_DEEPSEEK, OpenAICompatModel


class Handler(BaseHTTPRequestHandler):
    responses: list[tuple[int, dict]] = []
    requests: list[dict] = []

    def do_POST(self) -> None:  # noqa: N802 (http.server API)
        tamanho = int(self.headers.get("Content-Length", 0))
        Handler.requests.append(json.loads(self.rfile.read(tamanho)))
        status, corpo = Handler.responses.pop(0)
        dados = json.dumps(corpo).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def log_message(self, *args) -> None:  # noqa: ANN002
        return


@pytest.fixture()
def servidor():
    Handler.responses = []
    Handler.requests = []
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()
    thread.join(timeout=5)


def spec() -> ToolSpec:
    return ToolSpec(
        name="catalogo.buscar",
        server="catalogo",
        tool="buscar",
        description="Busca itens.",
        schema={"type": "object", "properties": {"termo": {"type": "string"}}},
    )


class TestOpenAICompatModel:
    def test_tool_call_volta_com_nome_original(self, servidor):
        Handler.responses.append(
            (
                200,
                {
                    "choices": [
                        {
                            "message": {
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "call_1",
                                        "type": "function",
                                        "function": {
                                            "name": "catalogo__buscar",
                                            "arguments": '{"termo": "m6"}',
                                        },
                                    }
                                ],
                            }
                        }
                    ],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
                },
            )
        )
        modelo = OpenAICompatModel(base_url=servidor, api_key="chave")
        resposta = modelo.reply([Message("user", "oi")], [spec()])

        assert resposta.tool_calls == (ToolCall("catalogo.buscar", {"termo": "m6"}, "call_1"),)
        assert resposta.usage is not None
        assert resposta.usage.total_tokens == 15

        corpo = Handler.requests[0]
        assert corpo["model"] == "deepseek-chat"
        assert corpo["tools"][0]["function"]["name"] == "catalogo__buscar"
        assert corpo["tool_choice"] == "auto"

    def test_texto_sem_ferramentas(self, servidor):
        Handler.responses.append((200, {"choices": [{"message": {"content": "pronto"}}]}))
        modelo = OpenAICompatModel(base_url=servidor, api_key="chave")
        resposta = modelo.reply([Message("user", "oi")], [])
        assert resposta.text == "pronto"
        assert resposta.tool_calls == ()
        assert "tools" not in Handler.requests[0]

    def test_conversa_com_tool_calls_e_resultado(self, servidor):
        Handler.responses.append((200, {"choices": [{"message": {"content": "ok"}}]}))
        modelo = OpenAICompatModel(base_url=servidor, api_key="chave")
        chamada = ToolCall("catalogo.buscar", {"termo": "m6"}, "call_1")
        modelo.reply(
            [
                Message("system", "seja breve"),
                Message("user", "procure"),
                Message("assistant", "", tool_calls=(chamada,)),
                Message("tool", "achou", tool_call_id="call_1"),
            ],
            [],
        )
        mensagens = Handler.requests[0]["messages"]
        assert mensagens[2]["tool_calls"][0]["function"]["name"] == "catalogo__buscar"
        assert mensagens[2]["content"] is None
        assert mensagens[3] == {"role": "tool", "tool_call_id": "call_1", "content": "achou"}

    def test_erro_http_vira_model_error(self, servidor):
        Handler.responses.append((500, {"error": "sem saldo"}))
        modelo = OpenAICompatModel(base_url=servidor, api_key="chave")
        with pytest.raises(ModelError, match="HTTP 500"):
            modelo.reply([Message("user", "oi")], [])

    def test_resposta_sem_choices(self, servidor):
        Handler.responses.append((200, {"id": "x"}))
        modelo = OpenAICompatModel(base_url=servidor, api_key="chave")
        with pytest.raises(ModelError, match="choices"):
            modelo.reply([Message("user", "oi")], [])

    def test_argumentos_invalidos(self, servidor):
        Handler.responses.append(
            (
                200,
                {
                    "choices": [
                        {
                            "message": {
                                "tool_calls": [
                                    {
                                        "id": "c",
                                        "function": {"name": "x", "arguments": "{nao"},
                                    }
                                ]
                            }
                        }
                    ]
                },
            )
        )
        modelo = OpenAICompatModel(base_url=servidor, api_key="chave")
        with pytest.raises(ModelError, match="Invalid tool arguments"):
            modelo.reply([Message("user", "oi")], [])

    def test_chave_ausente(self, monkeypatch):
        monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
        with pytest.raises(ModelError, match="DEEPSEEK_API_KEY"):
            OpenAICompatModel()

    def test_chave_vem_do_ambiente(self, monkeypatch):
        monkeypatch.setenv("MEU_TOKEN", "abc")
        modelo = OpenAICompatModel(api_key_env="MEU_TOKEN")
        assert modelo.api_key == "abc"
        assert modelo.base_url == BASE_URL_DEEPSEEK.rstrip("/")


class TestFlowModelConfig:
    def test_default_e_deepseek(self, tmp_path):
        fluxo = tmp_path / "flow.toml"
        fluxo.write_text(
            '[flow]\ntype = "sequential"\n\n[[agents]]\nname = "a"\nprompt = "x"\n',
            encoding="utf-8",
        )
        config = load_flow(fluxo).model
        assert config.kind == "scripted"
        assert config.model == "deepseek-chat"
        assert config.base_url.startswith("https://api.deepseek.com")

    def test_modelo_openai_compat_no_toml(self, tmp_path):
        fluxo = tmp_path / "flow.toml"
        fluxo.write_text(
            '[flow]\ntype = "sequential"\n\n[model]\ntype = "openai-compatible"\n'
            'base_url = "https://exemplo.test/v1"\nmodel = "outro"\n'
            'api_key_env = "CHAVE_X"\ntemperature = 0.5\n\n'
            '[[agents]]\nname = "a"\nprompt = "x"\n',
            encoding="utf-8",
        )
        config = load_flow(fluxo).model
        assert config.kind == "openai-compatible"
        assert config.base_url == "https://exemplo.test/v1"
        assert config.model == "outro"
        assert config.api_key_env == "CHAVE_X"
        assert config.temperature == 0.5

    def test_tipo_de_modelo_invalido(self, tmp_path):
        fluxo = tmp_path / "flow.toml"
        fluxo.write_text(
            '[flow]\ntype = "sequential"\n\n[model]\ntype = "magia"\n\n'
            '[[agents]]\nname = "a"\nprompt = "x"\n',
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="model"):
            load_flow(fluxo)
