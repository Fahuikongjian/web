"""Integrity checks for the source archive behind 大闰录."""

import json
from urllib.parse import urlsplit

from tests.conftest import PROJECT_ROOT


DATA_DIR = PROJECT_ROOT / "static" / "mystery" / "data"
SEARCH = "https://search.qiandu.lh/"


def _data(name):
    return json.loads((DATA_DIR / f"{name}.json").read_text(encoding="utf-8"))


def test_archive_route_and_story_data_integrity():
    chapters = [_data(f"act-{number}") for number in range(1, 6)]
    legacy = _data("case_manifest")
    assert len({chapter["caseId"] for chapter in chapters}) == 5
    assert len({chapter["storageKey"] for chapter in chapters}) == 5
    assert chapters[0]["storageKey"] == legacy["storageKey"]
    for number, chapter in enumerate(chapters, start=1):
        old_sites = legacy["sites"] if number == 1 else []
        domains = {site["domain"] for site in chapter["sites"] + old_sites} | {urlsplit(SEARCH).hostname}
        routes = {(item["site"], item["id"]) for item in chapter["records"]}
        assert len(routes) == len(chapter["records"]) >= 42
        assert len({work["id"] for work in chapter["checks"]}) == len(chapter["checks"]) >= 11
        for record in chapter["records"]:
            assert record["site"] in domains
            assert record["paragraphs"]
        for work in [*chapter["checks"], chapter["conclusion"]]:
            assert work["leads"] and work["receipt"] and len(work["fields"]) >= 3
            assert all(field["accept"] for field in work["fields"])
        payload = json.dumps(chapter, ensure_ascii=False)
        assert "vault-61" not in payload
        assert "星环手记" not in payload
        assert "太闰" not in payload
    entry = _data("reading-room")
    assert not entry["records"]
    assert "太闰" not in json.dumps(entry, ensure_ascii=False)
    assert "星环手记" not in json.dumps(entry, ensure_ascii=False)
    for chapter, field in zip(chapters, entry["entry"]["fields"], strict=True):
        assert f"本卷转存撕条：{field['accept'][0]}。" in chapter["conclusion"]["receipt"][-1]
    thread = next(item for item in _data("site_forum")["threads"] if item["id"] == "605")
    entry = next(item for item in _data("site_search")["entries"] if item["id"] == "sr-forum-605")
    assert entry["title"].startswith(thread["title"])
    assert entry["date"] == thread["createdAt"].split()[0]
