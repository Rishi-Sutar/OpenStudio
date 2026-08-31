"""
Tests for ToolRegistry
"""
from app.tools.base import BaseTool
from app.tools.registry import ToolRegistry, tool_registry
from app.tools.research.wikipedia import WikipediaTool

class DummyTool(BaseTool):
    name: str = "dummy_tool"
    description: str = "Dummy tool for testing"
    capabilities: list = ["test_cap"]

    def execute(self, **kwargs):
        return {"result": "dummy"}

def test_registry_registration():
    reg = ToolRegistry()
    tool = DummyTool()
    reg.register(tool)

    assert reg.get("dummy_tool") == tool
    assert reg.get_by_capability("test_cap") == [tool]
    assert reg.get_by_capability("non_existent") == []

def test_global_registry_contains_wikipedia():
    tools = tool_registry.get_by_capability("research")
    tool_names = [t.name for t in tools]
    assert "wikipedia_tool" in tool_names
