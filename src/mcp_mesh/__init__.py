"""Declarative, deterministic multi-agent orchestration over MCP."""

from .agents import Agent, FlowError, run_sequential, run_supervisor
from .flow import Flow, load_flow
from .mesh import Mesh, ToolSpec
from .model import Message, Model, Reply, ScriptedModel, ToolCall
from .trace import Trace
from .transport import MCPError, StdioSession

__version__ = "0.1.0"

__all__ = [
    "Agent",
    "Flow",
    "FlowError",
    "MCPError",
    "Mesh",
    "Message",
    "Model",
    "Reply",
    "ScriptedModel",
    "StdioSession",
    "ToolCall",
    "ToolSpec",
    "Trace",
    "load_flow",
    "run_sequential",
    "run_supervisor",
    "__version__",
]
