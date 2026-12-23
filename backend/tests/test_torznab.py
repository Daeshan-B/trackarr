import xml.etree.ElementTree as ET

import pytest

from app.services import torznab as tb

RSS_SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:newznab="http://www.newznab.com/DTD/2010/feeds/attributes/">
  <channel>
    <item>
      <title>Radiohead - Karma Police (1997) [FLAC]</title>
      <guid>https://example.com/browse/1</guid>
      <link>https://example.com/download/1</link>
      <pubDate>Wed, 01 Jan 2020 00:00:00 +0000</pubDate>
      <newznab:attr name="seeders" value="42"/>
      <newznab:attr name="peers" value="50"/>
      <newznab:attr name="size" value="123456789"/>
      <newznab:attr name="infohash" value="ABCDEF1234"/>
    </item>
  </channel>
</rss>
"""

ATOM_SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"
      xmlns:newznab="http://www.newznab.com/DTD/2010/feeds/attributes/">
  <entry>
    <title>Radiohead - Karma Police [MP3 320]</title>
    <id>https://example.com/browse/2</id>
    <link rel="enclosure" href="https://example.com/download/2"/>
    <published>2021-02-03T04:05:06Z</published>
    <newznab:attr name="seeders" value="7"/>
    <newznab:attr name="leechers" value="3"/>
    <newznab:attr name="size" value="1000"/>
  </entry>
</feed>
"""

SIZE_ELEMENT_SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:newznab="http://www.newznab.com/DTD/2010/feeds/attributes/">
  <channel>
    <item>
      <title>Radiohead - Creep [FLAC]</title>
      <guid>https://example.com/browse/3</guid>
      <size>166304153</size>
      <enclosure url="https://example.com/download/3" length="999" type="application/x-bittorrent"/>
      <newznab:attr name="seeders" value="5"/>
    </item>
  </channel>
</rss>
"""

ENCLOSURE_LENGTH_SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <item>
      <title>Radiohead - Creep [MP3]</title>
      <guid>https://example.com/browse/4</guid>
      <enclosure
        url="https://example.com/download/4"
        length="5555"
        type="application/x-bittorrent"
      />
    </item>
  </channel>
</rss>
"""

CAPS_SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<caps>
  <server title="TestIndexer"/>
  <searching>
    <search available="yes" supportedParams="q,cat"/>
    <music-search available="yes" supportedParams="q,cat"/>
  </searching>
  <categories>
    <category id="3000" name="Audio">
      <subcat id="3010" name="Audio/MP3"/>
      <subcat id="3040" name="Audio/Lossless"/>
    </category>
  </categories>
  <limits max="100" default="25"/>
</caps>
"""


def _entry(xml: str, name: str) -> ET.Element:
    root = ET.fromstring(xml)
    return next(el for el in root.iter() if el.tag.rsplit("}", 1)[-1] == name)


def test_parse_rss_item() -> None:
    parsed = tb.parse_entry(_entry(RSS_SAMPLE, "item"))
    assert parsed["title"] == "Radiohead - Karma Police (1997) [FLAC]"
    assert parsed["guid"] == "https://example.com/browse/1"
    assert parsed["download_url"] == "https://example.com/download/1"
    assert parsed["seeders"] == 42
    assert parsed["leechers"] == 8  # peers - seeders
    assert parsed["size"] == 123456789
    assert parsed["info_hash"] == "abcdef1234"
    assert parsed["quality"] == "FLAC"
    assert parsed["published_at"] is not None


def test_parse_atom_entry() -> None:
    parsed = tb.parse_entry(_entry(ATOM_SAMPLE, "entry"))
    assert parsed["title"] == "Radiohead - Karma Police [MP3 320]"
    assert parsed["download_url"] == "https://example.com/download/2"
    assert parsed["seeders"] == 7
    assert parsed["leechers"] == 3
    assert parsed["quality"] == "MP3-320"
    assert parsed["info_hash"] is None


def test_parse_size_element_and_enclosure_length() -> None:
    """Prowlarr emits size as a <size> element, not a newznab attribute."""
    from_element = tb.parse_entry(_entry(SIZE_ELEMENT_SAMPLE, "item"))
    assert from_element["size"] == 166304153
    assert from_element["seeders"] == 5

    from_enclosure = tb.parse_entry(_entry(ENCLOSURE_LENGTH_SAMPLE, "item"))
    assert from_enclosure["size"] == 5555


def test_parse_quality() -> None:
    assert tb.parse_quality("Artist - Song [FLAC 24-bit 96kHz]") == "FLAC 24bit"
    assert tb.parse_quality("Artist - Song (2020) [MP3 320]") == "MP3-320"
    assert tb.parse_quality("Artist - Song [MP3 V0]") == "MP3-VBR-V0"
    assert tb.parse_quality("Artist - Song") is None


def test_caps_parsing(monkeypatch) -> None:
    client = tb.TorznabClient("http://indexer.example/api")
    monkeypatch.setattr(client, "_get_xml", lambda params: ET.fromstring(CAPS_SAMPLE))

    caps = client.caps()
    assert caps["server"] == "TestIndexer"
    assert caps["limits"] == {"max": 100, "default": 25}
    assert caps["categories"][0]["id"] == 3000
    assert caps["search"]["search"]["available"] == "yes"
    assert caps["search"]["music-search"]["supported_params"] == ["q", "cat"]


def test_search_uses_query_categories_and_limit(monkeypatch) -> None:
    client = tb.TorznabClient("http://indexer.example/api", api_key="secret")
    seen: dict = {}

    def fake_get(params):
        seen.update(params)
        return ET.fromstring(ATOM_SAMPLE)

    monkeypatch.setattr(client, "_get_xml", fake_get)
    results = client.search("Radiohead Karma Police", categories=[3000, 3040], limit=50)

    assert seen["t"] == "search"
    assert seen["q"] == "Radiohead Karma Police"
    assert seen["cat"] == "3000,3040"
    assert seen["limit"] == 50
    assert len(results) == 1


def test_get_xml_reports_html_body(monkeypatch) -> None:
    client = tb.TorznabClient("http://indexer.example/api")

    html = (
        '<!DOCTYPE html><html><head><meta charset="utf-8"></head>'
        '<body>Login</body></html>'
    )

    class FakeResponse:
        status_code = 200
        content = html.encode()
        text = html

    monkeypatch.setattr(client._client, "get", lambda url, params=None: FakeResponse())
    with pytest.raises(tb.TorznabError) as exc:
        client._get_xml({"t": "caps"})
    assert "invalid XML" in str(exc.value)
    assert "DOCTYPE" in str(exc.value)


def test_get_xml_reports_error_status_with_detail(monkeypatch) -> None:
    client = tb.TorznabClient("http://indexer.example/api")
    body = b'<?xml version="1.0"?><error code="429" description="Indexer is disabled" />'

    class FakeResponse:
        status_code = 429
        content = body
        text = body.decode()

    monkeypatch.setattr(client._client, "get", lambda url, params=None: FakeResponse())
    with pytest.raises(tb.TorznabError) as exc:
        client._get_xml({"t": "caps"})
    assert "429" in str(exc.value)
    assert "Indexer is disabled" in str(exc.value)


def test_get_xml_reports_error_root(monkeypatch) -> None:
    client = tb.TorznabClient("http://indexer.example/api")
    body = b'<?xml version="1.0"?><error code="401" description="Invalid API key" />'

    class FakeResponse:
        status_code = 200
        content = body
        text = body.decode()

    monkeypatch.setattr(client._client, "get", lambda url, params=None: FakeResponse())
    with pytest.raises(tb.TorznabError) as exc:
        client._get_xml({"t": "caps"})
    assert "Invalid API key" in str(exc.value)


def test_get_xml_injects_api_key(monkeypatch) -> None:
    client = tb.TorznabClient("http://indexer.example/api", api_key="secret")
    captured: dict = {}

    class FakeResponse:
        status_code = 200
        content = ATOM_SAMPLE.encode()

    def fake_get(url, params=None):
        captured.update(params or {})
        return FakeResponse()

    monkeypatch.setattr(client._client, "get", fake_get)
    client._get_xml({"t": "caps"})
    assert captured["apikey"] == "secret"
