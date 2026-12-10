"""Fluxo declarativo em TOML: servidores MCP, agentes e a forma de orquestração."""

from __future__ import annotations

import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from .agents import Agent, FlowError, run_sequential, run_supervisor
from .mesh import Mesh
from .model import Model
from .openai_compat import BASE_URL_DEEPSEEK, MODEL_DEEPSEEK
from .trace import Trace

TIPOS = ("sequential", "supervisor")
TIPOS_MODELO = ("scripted", "openai-compatible")


@dataclass(frozen=True, slots=True)
class ModelConfig:
    """Model settings declared in ``[model]``."""

    kind: str = "scripted"
    model: str = MODEL_DEEPSEEK
    base_url: str = BASE_URL_DEEPSEEK
    api_key_env: str = "DEEPSEEK_API_KEY"
    temperature: float = 0.0


@dataclass(frozen=True, slots=True)
class Flow:
    """Configuração completa de um fluxo de agentes."""

    name: str
    kind: str
    servers: Mapping[str, tuple[str, ...]]
    agents: tuple[Agent, ...]
    supervisor_prompt: str = ""
    max_rounds: int = 8
    script: str | None = None
    model: ModelConfig = ModelConfig()
    source: str | None = None

    def agent(self, nome: str) -> Agent:
        for agente in self.agents:
            if agente.name == nome:
                return agente
        raise FlowError(f"Unknown agent {nome!r}.")

    def run(self, task: str, model: Model, trace: Trace) -> str:
        with Mesh(self.servers) as mesh:
            trace.event("flow.start", flow=self.name, kind=self.kind, task=task, source=self.source)
            if self.kind == "supervisor":
                saida = run_supervisor(
                    self.agents,
                    self.supervisor_prompt,
                    task,
                    mesh,
                    model,
                    trace,
                    max_rounds=self.max_rounds,
                )
            else:
                saida = run_sequential(self.agents, task, mesh, model, trace)
            trace.event("flow.done", output=saida)
            return saida


def _texto(dados: Mapping[str, Any], chave: str, onde: str) -> str:
    valor = dados.get(chave)
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError(f"{onde}: '{chave}' must be a non-empty string.")
    return valor.strip()


def _inteiro(dados: Mapping[str, Any], chave: str, padrao: int) -> int:
    valor = dados.get(chave, padrao)
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 1:
        raise ValueError(f"'{chave}' must be a positive integer.")
    return valor


def _servidores(dados: Any) -> Mapping[str, tuple[str, ...]]:
    if dados is None:
        return MappingProxyType({})
    if not isinstance(dados, Mapping):
        raise ValueError("'servers' must be a table of server name -> command.")
    servidores: dict[str, tuple[str, ...]] = {}
    for nome, configuracao in dados.items():
        if not isinstance(configuracao, Mapping):
            raise ValueError(f"servers.{nome} must be a table.")
        comando = configuracao.get("command")
        if (
            not isinstance(comando, Sequence)
            or isinstance(comando, str)
            or not comando
            or not all(isinstance(parte, str) for parte in comando)
        ):
            raise ValueError(f"servers.{nome}.command must be a list of strings.")
        servidores[str(nome)] = tuple(comando)
    return MappingProxyType(servidores)


def _agentes(dados: Any) -> tuple[Agent, ...]:
    if not isinstance(dados, list) or not dados:
        raise ValueError("'agents' must be a non-empty array of tables.")
    agentes: list[Agent] = []
    vistos: set[str] = set()
    for indice, item in enumerate(dados, start=1):
        if not isinstance(item, Mapping):
            raise ValueError(f"agents[{indice}] must be a table.")
        nome = _texto(item, "name", f"agents[{indice}]")
        if nome in vistos:
            raise ValueError(f"Duplicate agent name {nome!r}.")
        vistos.add(nome)
        ferramentas = item.get("tools") or []
        if not isinstance(ferramentas, list) or not all(
            isinstance(item, str) for item in ferramentas
        ):
            raise ValueError(f"agents[{indice}].tools must be a list of strings.")
        agentes.append(
            Agent(
                name=nome,
                prompt=_texto(item, "prompt", f"agents[{indice}]"),
                tools=tuple(ferramentas),
                max_steps=_inteiro(item, "max_steps", 4),
            )
        )
    return tuple(agentes)


def load_flow(caminho: str | Path) -> Flow:
    """Lê e valida ``fluxo.toml``."""
    arquivo = Path(caminho)
    try:
        dados = tomllib.loads(arquivo.read_text(encoding="utf-8-sig"))
    except tomllib.TOMLDecodeError as erro:
        raise ValueError(f"Invalid TOML in {arquivo.name}: {erro}") from erro

    config = dados.get("flow")
    if not isinstance(config, Mapping):
        raise ValueError(f"{arquivo.name}: missing [flow] table.")
    kind = _texto(config, "type", "[flow]").casefold()
    if kind not in TIPOS:
        raise ValueError(f"[flow].type must be one of: {', '.join(TIPOS)}.")

    agents = _agentes(dados.get("agents"))
    supervisor_prompt = ""
    if kind == "supervisor":
        supervisor_prompt = _texto(config, "supervisor_prompt", "[flow]")

    script = config.get("script")
    if script is not None and not isinstance(script, str):
        raise ValueError("[flow].script must be a path.")

    if script and not Path(script).is_absolute():
        script = str(arquivo.parent / script)

    return Flow(
        name=_texto(config, "name", "[flow]") if config.get("name") else arquivo.stem,
        kind=kind,
        servers=_servidores(dados.get("servers")),
        agents=agents,
        supervisor_prompt=supervisor_prompt,
        max_rounds=_inteiro(config, "max_rounds", 8),
        script=script,
        model=_modelo(dados.get("model")),
        source=str(arquivo),
    )


def _modelo(dados: Any) -> ModelConfig:
    if dados is None:
        return ModelConfig()
    if not isinstance(dados, Mapping):
        raise ValueError("'model' must be a table.")
    tipo = str(dados.get("type") or "scripted").strip().casefold()
    if tipo not in TIPOS_MODELO:
        raise ValueError(f"[model].type must be one of: {', '.join(TIPOS_MODELO)}.")
    temperatura = dados.get("temperature", 0.0)
    if isinstance(temperatura, bool) or not isinstance(temperatura, (int, float)):
        raise ValueError("[model].temperature must be a number.")
    return ModelConfig(
        kind=tipo,
        model=str(dados.get("model") or MODEL_DEEPSEEK),
        base_url=str(dados.get("base_url") or BASE_URL_DEEPSEEK).rstrip("/"),
        api_key_env=str(dados.get("api_key_env") or "DEEPSEEK_API_KEY"),
        temperature=float(temperatura),
    )
