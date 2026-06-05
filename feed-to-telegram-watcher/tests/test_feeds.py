from feed_to_telegram.feeds import (
    build_rsshub_urls,
    clean_text,
    dedupe_key,
    normalize_handle,
    parse_feed,
)


def test_normalize_handle():
    assert normalize_handle("@sama") == "sama"


def test_build_rsshub_urls():
    urls = build_rsshub_urls(
        ["https://rsshub.app", "https://example.com/"],
        "sama",
        "excludeReplies=1",
    )
    assert urls == [
        "https://rsshub.app/twitter/user/sama/excludeReplies=1",
        "https://example.com/twitter/user/sama/excludeReplies=1",
    ]


def test_clean_text():
    assert clean_text("<p>Hello&nbsp;world</p>") == "Hello world"


def test_parse_rss_feed():
    xml = """
    <rss version="2.0">
      <channel>
        <title>Test</title>
        <item>
          <title>Hello</title>
          <link>https://example.com/1</link>
          <guid>item-1</guid>
          <description><![CDATA[<p>Body</p>]]></description>
          <pubDate>Wed, 03 Jun 2026 10:00:00 GMT</pubDate>
        </item>
      </channel>
    </rss>
    """
    items = parse_feed(xml)
    assert len(items) == 1
    assert items[0].external_id == "item-1"
    assert items[0].content == "Body"


def test_dedupe_key_stable():
    assert dedupe_key(1, "a", "b") == dedupe_key(1, "a", "b")
    assert dedupe_key(1, "a", "b") != dedupe_key(2, "a", "b")

