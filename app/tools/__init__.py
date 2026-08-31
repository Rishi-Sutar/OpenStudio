"""
Tools Package & Auto-Registration
"""
from app.tools.base import BaseTool
from app.tools.registry import ToolRegistry, tool_registry
from app.tools.research.wikipedia import WikipediaTool

# Auto-register default tools
tool_registry.register(WikipediaTool())

__all__ = ["BaseTool", "ToolRegistry", "tool_registry", "WikipediaTool"]
