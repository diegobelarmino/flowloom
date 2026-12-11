"""Declarative, deterministic multi-agent orchestration over MCP."""

from .agents import Agent, FlowError, run_sequential, run_supervisor
from .flow import Flow, ModelConfig, load_flow
from .mesh import Mesh, ToolSpec
from .model import (
    Message,
    Model,
    ModelError,
    ReplayModel,
    Reply,
    ScriptedModel,
    ToolCall,
    Usage,
    reply_from_dict,
    reply_to_dict,
)
from .openai_compat import OpenAICompatModel
from .report import AgentUsage, Report, build_report
from .trace import Trace, compare_events, load_events
from .transport import MCPError, StdioSession

__version__ = "0.1.0"

__all__ = [
    "Agent",
    "AgentUsage",
    "Flow",
    "FlowError",
    "MCPError",
    "Mesh",
    "Message",
    "Model",
    "ModelConfig",
    "ModelError",
    "OpenAICompatModel",
    "Reply",
    "ReplayModel",
    "Report",
    "ScriptedModel",
    "StdioSession",
    "ToolCall",
    "ToolSpec",
    "Trace",
    "Usage",
    "build_report",
    "compare_events",
    "load_events",
    "load_flow",
    "reply_from_dict",
    "reply_to_dict",
    "run_sequential",
    "run_supervisor",
    "__version__",
]
