"""
Tool Registry Module
"""
import logging
from typing import Dict, List, Optional
from app.tools.base import BaseTool

logger = logging.getLogger(__name__)

class ToolRegistry:
    """Central registry managing tool registration and lookup by name or capability."""
    def __init__(self):
        self._tools: Dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        if tool.name in self._tools:
            logger.warning(f"Overwriting existing tool registration for '{tool.name}'")
        self._tools[tool.name] = tool
        logger.info(f"Registered tool '{tool.name}' with capabilities: {tool.capabilities}")

    def get(self, name: str) -> Optional[BaseTool]:
        return self._tools.get(name)

    def get_by_capability(self, capability: str) -> List[BaseTool]:
        matching = [t for t in self._tools.values() if capability in t.capabilities]
        logger.debug(f"Found {len(matching)} tools for capability '{capability}'")
        return matching

    def list_all(self) -> List[BaseTool]:
        return list(self._tools.values())

# Global registry instance
tool_registry = ToolRegistry()
