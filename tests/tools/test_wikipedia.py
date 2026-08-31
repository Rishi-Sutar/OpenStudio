"""
Tests for WikipediaTool
"""
from unittest.mock import patch, MagicMock
from app.tools.research.wikipedia import WikipediaTool

@patch("requests.Session.get")
def test_wikipedia_tool_execute(mock_get):
    # Mock search API response
    search_resp = MagicMock()
    search_resp.status_code = 200
    search_resp.json.return_value = {
        "query": {
            "search": [
                {"title": "Black Hole", "snippet": "A region of spacetime..."}
            ]
        }
    }

    # Mock REST summary API response
    summary_resp = MagicMock()
    summary_resp.status_code = 200
    summary_resp.json.return_value = {
        "title": "Black Hole",
        "extract": "A black hole is a region of spacetime where gravity is so strong that nothing can escape.",
        "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Black_hole"}}
    }

    mock_get.side_effect = [search_resp, summary_resp]

    tool = WikipediaTool()
    res = tool.execute(query="black hole")

    assert res["query"] == "black hole"
    assert res["error"] is None
    assert len(res["sources"]) == 1
    assert res["sources"][0]["title"] == "Black Hole"
    assert "https://en.wikipedia.org/wiki/Black_hole" in res["sources"][0]["url"]
