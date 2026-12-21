"""Keyless web search via Bing RSS for the campus assistant.

This is intentionally a small wrapper: it fetches a few results and returns titles,
URLs and snippets. The model is instructed to cite the URLs it uses.
"""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from typing import Any

import httpx

_BING_ENDPOINTS = (
    "https://www.bing.com/search",
    "https://cn.bing.com/search",
)
_SO_ENDPOINT = "https://www.so.com/s"
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}
_TAG_RE = re.compile(r"<[^>]+>")


def _clean_text(value: str) -> str:
    text = html.unescape(value or "")
    text = _TAG_RE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_bing_rss(xml_text: str, limit: int = 5) -> list[dict[str, str]]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    results: list[dict[str, str]] = []
    for item in root.findall(".//item"):
        title = _clean_text(item.findtext("title") or "")
        url = (item.findtext("link") or "").strip()
        snippet = _clean_text(item.findtext("description") or "")
        published = _clean_text(item.findtext("pubDate") or "")
        if not title or not url:
            continue
        results.append(
            {
                "title": title,
                "url": url,
                "snippet": snippet,
                "publishedAt": published,
            }
        )
        if len(results) >= limit:
            break
    return results


def _has_cjk(value: str) -> bool:
    return any("\u4e00" <= char <= "\u9fff" for char in value)


def parse_so_search(html_text: str, limit: int = 5) -> list[dict[str, str]]:
    results: list[dict[str, str]] = []
    for match in re.finditer(
        r'<h3[^>]*class="[^"]*res-title[^"]*"[^>]*>(.*?)</h3>',
        html_text,
        re.S,
    ):
        block = match.group(1)
        link_match = re.search(r'data-mdurl=["\']([^"\']+)["\']', block)
        if not link_match:
            continue
        url = html.unescape(link_match.group(1)).strip()
        if not url or "so.com/" in url:
            continue
        title = _clean_text(block)
        if not title:
            continue
        remainder = html_text[match.end(): match.end() + 4000]
        desc_match = re.search(
            r'<p[^>]*class="[^"]*res-desc[^"]*"[^>]*>(.*?)</p>',
            remainder,
            re.S,
        )
        snippet = _clean_text(desc_match.group(1)) if desc_match else ""
        results.append(
            {
                "title": title,
                "url": url,
                "snippet": snippet,
                "publishedAt": "",
            }
        )
        if len(results) >= limit:
            break
    return results


def search_web(query: str, limit: int = 3) -> dict[str, Any]:
    query = (query or "").strip()
    if not query:
        return {"error": "请提供搜索关键词"}
    if len(query) > 200:
        query = query[:200]
    try:
        limit = max(1, min(int(limit or 3), 5))
    except (TypeError, ValueError):
        limit = 3

    errors: list[str] = []
    saw_response = False
    providers = ["360", "Bing"] if _has_cjk(query) else ["Bing", "360"]
    with httpx.Client(
        timeout=httpx.Timeout(8.0, connect=4.0),
        follow_redirects=True,
        headers=_HEADERS,
    ) as client:
        for provider in providers:
            try:
                if provider == "360":
                    response = client.get(_SO_ENDPOINT, params={"q": query})
                    if response.status_code >= 400:
                        errors.append(f"360 HTTP {response.status_code}")
                        continue
                    results = parse_so_search(response.text, limit)
                else:
                    results = []
                    for endpoint in _BING_ENDPOINTS:
                        response = client.get(
                            endpoint,
                            params={"q": query, "format": "rss", "count": str(limit)},
                        )
                        if response.status_code >= 400:
                            errors.append(f"Bing HTTP {response.status_code}")
                            continue
                        results = parse_bing_rss(response.text, limit)
                        if results:
                            break
                saw_response = True
                if results:
                    return {
                        "query": query,
                        "provider": "360搜索" if provider == "360" else "Bing",
                        "count": len(results),
                        "results": results,
                    }
                errors.append(f"{provider} empty")
            except httpx.HTTPError as exc:
                errors.append(f"{provider} {type(exc).__name__}")
            except Exception:  # never let a search provider crash a chat turn
                errors.append(f"{provider} error")
    if saw_response:
        return {
            "query": query,
            "provider": "360搜索/Bing",
            "count": 0,
            "results": [],
            "message": "没有找到相关搜索结果",
        }
    return {
        "query": query,
        "provider": "360搜索/Bing",
        "count": 0,
        "results": [],
        "error": "联网搜索暂时不可用，请稍后再试",
        "detail": ",".join(errors[:3]),
    }
