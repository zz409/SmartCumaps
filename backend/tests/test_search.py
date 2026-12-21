from __future__ import annotations

from app.search import parse_bing_rss, parse_so_search

SAMPLE_RSS = """<?xml version="1.0" encoding="utf-8" ?>
<rss version="2.0"><channel>
  <title>必应：测试</title>
  <item>
    <title>杭州师范大学 &amp; 新闻</title>
    <link>https://example.com/news</link>
    <description>&lt;b&gt;校园&lt;/b&gt; 最新消息</description>
    <pubDate>Sat, 20 Dec 2026 10:00:00 GMT</pubDate>
  </item>
  <item>
    <title>第二条</title>
    <link>https://example.com/second</link>
    <description>Second result</description>
  </item>
  <item>
    <title>第三条</title>
    <link>https://example.com/third</link>
    <description>Third result</description>
  </item>
</channel></rss>
"""


def test_parse_bing_rss_extracts_and_limits_results() -> None:
    results = parse_bing_rss(SAMPLE_RSS, limit=2)
    assert len(results) == 2
    assert results[0]["title"] == "杭州师范大学 & 新闻"
    assert results[0]["url"] == "https://example.com/news"
    assert results[0]["snippet"] == "校园 最新消息"
    assert results[1]["url"] == "https://example.com/second"


def test_parse_bing_rss_handles_invalid_xml() -> None:
    assert parse_bing_rss("<not-xml") == []


SAMPLE_SO_HTML = """
<ul class="result">
<li class="res-list">
  <h3 class="res-title"><a data-mdurl="https://www.hznu.edu.cn/xww/" href="https://www.so.com/link?m=abc">
    <em>杭州师范大学新闻网</em>
  </a></h3>
  <p class="res-desc"><span data-result-summary>校园最新消息</span></p>
</li>
<li class="res-list">
  <h3 class="res-title"><a data-mdurl="https://www.so.com/link?m=skip" href="#">其他结果</a></h3>
</li>
<li class="res-list">
  <h3 class="res-title"><a data-mdurl="https://example.com/second" href="#">第二条</a></h3>
</li>
</ul>
"""


def test_parse_so_search_uses_destination_urls() -> None:
    results = parse_so_search(SAMPLE_SO_HTML, limit=2)
    assert len(results) == 2
    assert results[0]["title"] == "杭州师范大学新闻网"
    assert results[0]["url"] == "https://www.hznu.edu.cn/xww/"
    assert results[0]["snippet"] == "校园最新消息"
    # Redirect links that stay on so.com are skipped, while the next real result is kept.
    assert results[1]["title"] == "第二条"
    assert results[1]["url"] == "https://example.com/second"
