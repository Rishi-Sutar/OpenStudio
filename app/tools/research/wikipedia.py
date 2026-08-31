"""
Wikipedia Research Tool Implementation (Pure HTTP via requests)
"""
import urllib.parse
from datetime import datetime, timezone
from typing import Dict, Any, List
import requests

from app.tools.base import BaseTool
from app.models.research import ResearchSource

class WikipediaTool(BaseTool):
    name: str = "wikipedia_tool"
    description: str = "Fetches factual articles and summary data from Wikipedia using low-latency REST endpoints."
    capabilities: List[str] = ["research", "wikipedia"]

    def execute(self, query: str, max_results: int = 3, **kwargs: Any) -> Dict[str, Any]:
        """
        Execute Wikipedia search and summary retrieval.
        Returns a dictionary containing raw summaries and validated ResearchSource objects.
        """
        headers = {
            "User-Agent": "OpenStudioAI/1.0 (https://github.com/OpenStudio; openstudio@example.com)"
        }

        sources: List[ResearchSource] = []
        snippets: List[str] = []
        retrieved_at = datetime.now(timezone.utc).isoformat()

        session = requests.Session()
        session.headers.update(headers)

        try:
            # 1. Perform search query on Wikipedia REST/Action API
            search_url = (
                f"https://en.wikipedia.org/w/api.php?"
                f"action=query&list=search&srsearch={urllib.parse.quote(query)}"
                f"&utf8=&format=json&srlimit={max_results}"
            )
            resp = session.get(search_url, timeout=5)
            resp.raise_for_status()
            search_data = resp.json()

            search_results = search_data.get("query", {}).get("search", [])

            for item in search_results:
                title = item.get("title", "")
                if not title:
                    continue

                # 2. Fetch page summary for each result from REST API
                encoded_title = urllib.parse.quote(title.replace(" ", "_"))
                summary_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{encoded_title}"

                try:
                    sum_resp = session.get(summary_url, timeout=4)
                    if sum_resp.status_code == 200:
                        sum_data = sum_resp.json()
                        extract = sum_data.get("extract", "")
                        page_url = sum_data.get("content_urls", {}).get("desktop", {}).get("page", f"https://en.wikipedia.org/wiki/{encoded_title}")
                        
                        if extract:
                            clean_extract = extract[:600] + "..." if len(extract) > 600 else extract
                            snippets.append(f"Title: {title}\nSummary: {clean_extract}")
                            sources.append(
                                ResearchSource(
                                    title=title,
                                    url=page_url,
                                    source_type="wikipedia",
                                    publisher="Wikipedia",
                                    retrieved_at=retrieved_at,
                                    relevance=f"Matches search query '{query}'"
                                )
                            )
                            continue
                except Exception:
                    pass

                # Fallback snippet if REST summary endpoint fails
                snippet_text = item.get("snippet", "").replace('<span class="searchmatch">', '').replace('</span>', '')
                page_url = f"https://en.wikipedia.org/wiki/{encoded_title}"
                snippets.append(f"Title: {title}\nSnippet: {snippet_text}")
                sources.append(
                    ResearchSource(
                        title=title,
                        url=page_url,
                        source_type="wikipedia",
                        publisher="Wikipedia",
                        retrieved_at=retrieved_at,
                        relevance=f"Search snippet for '{query}'"
                    )
                )

        except Exception as e:
            # Return graceful error output in tool response structure
            return {
                "query": query,
                "sources": [],
                "snippets": [f"Wikipedia search failed for '{query}': {str(e)}"],
                "error": str(e)
            }

        return {
            "query": query,
            "sources": [s.model_dump() for s in sources],
            "snippets": snippets,
            "error": None
        }
