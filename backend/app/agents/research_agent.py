import asyncio
import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import quote_plus

import httpx

from app.ai.brain import brain
from app.ai.providers import LLMMessage


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str
    source: str


@dataclass
class ResearchResult:
    query: str
    summary: str
    sources: list[SearchResult]
    key_points: list[str]
    recommendation: str | None = None
    timestamp: str = ""


class ResearchAgent:
    def __init__(self):
        self.search_engines = {
            "duckduckgo": "https://html.duckduckgo.com/html/",
            "google": "https://www.google.com/search",
        }

    async def search_web(
        self,
        query: str,
        max_results: int = 5,
        source: str = "duckduckgo",
    ) -> list[SearchResult]:
        try:
            if source == "duckduckgo":
                return await self._search_duckduckgo(query, max_results)
            else:
                return await self._search_generic(query, max_results)
        except Exception as e:
            return [SearchResult(
                title="Search Error",
                url="",
                snippet=f"Search failed: {e}",
                source=source,
            )]

    async def _search_duckduckgo(self, query: str, max_results: int) -> list[SearchResult]:
        url = "https://html.duckduckgo.com/html/"
        params = {"q": query, "kl": "us-en"}

        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(url, data=params, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            })

        from bs4 import BeautifulSoup
        soup = BeautifulSoup(response.text, "html.parser")

        results = []
        for result in soup.select(".result__snippet")[:max_results]:
            link = result.find_previous("a", class_="result__snippet")
            title_elem = result.find_previous("a", class_="result__url")
            
            title = title_elem.get_text(strip=True) if title_elem else "No title"
            snippet = result.get_text(strip=True)
            url = link.get("href", "") if link else ""
            
            results.append(SearchResult(
                title=title,
                url=url,
                snippet=snippet,
                source="duckduckgo",
            ))

        return results[:max_results]

    async def _search_generic(self, query: str, max_results: int) -> list[SearchResult]:
        return [SearchResult(
            title="Generic search not implemented",
            url="",
            snippet="Use DuckDuckGo or add SerpAPI/Brave API key for production",
            source="generic",
        )]

    async def research(
        self,
        query: str,
        max_sources: int = 5,
        depth: str = "standard",  # quick, standard, deep
    ) -> ResearchResult:
        sources = await self.search_web(query, max_results=max_sources)

        if not sources or not sources[0].snippet:
            return ResearchResult(
                query=query,
                summary="No results found.",
                sources=[],
                key_points=[],
                timestamp=datetime.utcnow().isoformat(),
            )

        source_text = "\n\n".join([
            f"Source: {s.title}\nURL: {s.url}\nContent: {s.snippet}"
            for s in sources
        ])

        depth_instructions = {
            "quick": "Provide a brief 2-3 sentence summary.",
            "standard": "Provide a comprehensive summary with key points and a recommendation.",
            "deep": "Provide detailed analysis with pros/cons, comparisons, and actionable recommendations.",
        }

        prompt = f"""Research this topic and provide a structured response:

Query: {query}

Sources found:
{source_text}

Instructions: {depth_instructions.get(depth, depth_instructions["standard"])}

Return JSON:
{{
  "summary": "Comprehensive summary",
  "key_points": ["point 1", "point 2", ...],
  "recommendation": "Actionable recommendation or null"
}}"""

        messages = [
            LLMMessage(role="system", content="You are a research analyst. Synthesize information from multiple sources into clear, actionable insights. Return only valid JSON."),
            LLMMessage(role="user", content=prompt),
        ]

        try:
            response = await brain.chat(messages=messages, temperature=0.3)
            data = json.loads(response.content)

            return ResearchResult(
                query=query,
                summary=data.get("summary", ""),
                sources=sources,
                key_points=data.get("key_points", []),
                recommendation=data.get("recommendation"),
                timestamp=datetime.utcnow().isoformat(),
            )
        except Exception as e:
            return ResearchResult(
                query=query,
                summary=f"Research failed: {e}",
                sources=sources,
                key_points=[],
                timestamp=datetime.utcnow().isoformat(),
            )

    async def compare_technologies(
        self,
        tech_a: str,
        tech_b: str,
        context: str = "general web development",
    ) -> ResearchResult:
        query = f"Compare {tech_a} vs {tech_b} for {context} - pros cons performance community"
        return await self.research(query, max_sources=8, depth="deep")

    async def find_best_practices(
        self,
        topic: str,
        language: str = "any",
    ) -> ResearchResult:
        query = f"Best practices {topic} {language} programming 2024 2025"
        return await self.research(query, max_sources=6, depth="standard")

    async def get_latest_version(self, package: str) -> dict[str, Any]:
        sources = await self.search_web(f"{package} latest version release notes", max_results=3)
        
        prompt = f"""Extract the latest version info for {package} from these sources:

{chr(10).join([f'{s.title}: {s.snippet}' for s in sources])}

Return JSON:
{{"package": "{package}", "latest_version": "x.y.z", "release_date": "YYYY-MM-DD", "key_changes": ["..."], "url": "..."}}"""

        messages = [
            LLMMessage(role="system", content="You extract version info from search results. Return only valid JSON."),
            LLMMessage(role="user", content=prompt),
        ]

        try:
            response = await brain.chat(messages=messages, temperature=0.1)
            return json.loads(response.content)
        except Exception:
            return {"package": package, "latest_version": "unknown", "error": "Could not determine"}