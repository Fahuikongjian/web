"""Integrity checks for the source archive behind 锁江志."""

from __future__ import annotations

import json

from tests.conftest import PROJECT_ROOT


DATA_DIR = PROJECT_ROOT / "static" / "mystery" / "data"
ALLOWED_STYLES = {
    "directory",
    "hydro",
    "public",
    "library",
    "maritime",
    "community",
    "office",
    "registry",
}
EXPECTED_SLIPS = ("SY", "DJ", "GZ", "HD", "TN")


def _load_json_strict(name: str) -> dict:
    path = DATA_DIR / f"{name}.json"
    raw = path.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), f"{path.name} must not have a UTF-8 BOM"
    return json.loads(raw.decode("utf-8"))


def _extract_view_strings(view: dict) -> list[str]:
    parts: list[str] = []
    for key in ("title", "date", "source"):
        val = view.get(key)
        if isinstance(val, str):
            parts.append(val)
    for list_key in ("paragraphs", "notes"):
        items = view.get(list_key)
        if isinstance(items, list):
            parts.extend(str(item) for item in items)
    table = view.get("table")
    if isinstance(table, dict):
        parts.extend(str(col) for col in table.get("columns", []))
        for row in table.get("rows", []):
            for cell in row:
                if isinstance(cell, dict):
                    parts.append(str(cell.get("label", "")))
                else:
                    parts.append(str(cell))
    return parts


def _unlocked_records_corpus(data: dict) -> str:
    chunks: list[str] = []
    for record in data.get("records", []):
        if record.get("requiresGate"):
            continue
        chunks.extend(_extract_view_strings(record))
        snapshot = record.get("snapshot")
        if isinstance(snapshot, dict):
            chunks.extend(_extract_view_strings(snapshot))
    return "\n".join(chunks)


def _iter_urls(data: dict) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for site in data.get("sites", []):
        for item in site.get("nav", []):
            found.append((f"site:{site['domain']}.nav", item["url"]))
        for item in site.get("links", []):
            found.append((f"site:{site['domain']}.links", item["url"]))
    for record in data.get("records", []):
        label = f"record:{record['site']}/{record['id']}"
        for item in record.get("links", []):
            found.append((f"{label}.links", item["url"]))
        snapshot = record.get("snapshot")
        if isinstance(snapshot, dict):
            for item in snapshot.get("links", []):
                found.append((f"{label}.snapshot.links", item["url"]))
    for check in data.get("checks", []):
        for item in check.get("leads", []):
            found.append((f"check:{check['id']}.leads", item["url"]))
        for item in check.get("links", []):
            found.append((f"check:{check['id']}.links", item["url"]))
    conclusion = data.get("conclusion")
    if isinstance(conclusion, dict):
        for item in conclusion.get("leads", []):
            found.append(("conclusion.leads", item["url"]))
        for item in conclusion.get("links", []):
            found.append(("conclusion.links", item["url"]))
    entry = data.get("entry")
    if isinstance(entry, dict):
        for item in entry.get("leads", []):
            found.append(("entry.leads", item["url"]))
        for item in entry.get("links", []):
            found.append(("entry.links", item["url"]))
    return found


def _valid_urls_for_dossier(data: dict, *, extra_roots: set[str] | None = None) -> set[str]:
    valid: set[str] = set(extra_roots or set())
    for site in data.get("sites", []):
        valid.add(f"https://{site['domain']}/")
    search = data.get("search")
    if isinstance(search, dict) and search.get("domain"):
        valid.add(f"https://{search['domain']}/")
    for record in data.get("records", []):
        valid.add(f"https://{record['site']}/{record['id']}")
    review_sites = [site for site in data.get("sites", []) if site.get("kind") == "review"]
    if review_sites:
        review_domain = review_sites[0]["domain"]
        for check in data.get("checks", []):
            valid.add(f"https://{review_domain}/{check['id']}")
        conclusion = data.get("conclusion")
        if isinstance(conclusion, dict):
            valid.add(f"https://{review_domain}/{conclusion['id']}")
    return valid


def test_suojiang_data_integrity_and_solvability_gate() -> None:
    darun_files = [*(f"act-{n}" for n in range(1, 6)), "reading-room", "case_manifest"]
    darun_data = [_load_json_strict(name) for name in darun_files]
    darun_case_ids = {d["caseId"] for d in darun_data if "caseId" in d}
    darun_storage_keys = {d["storageKey"] for d in darun_data if "storageKey" in d}

    acts = [_load_json_strict(f"suojiang-act-{n}") for n in range(1, 6)]
    reading_room = _load_json_strict("suojiang-reading-room")
    finale = _load_json_strict("suojiang-finale-dossier")

    sj_case_ids = [*(act["caseId"] for act in acts), reading_room["caseId"]]
    sj_storage_keys = [*(act["storageKey"] for act in acts), reading_room["storageKey"]]
    assert len(set(sj_case_ids)) == 6
    assert len(set(sj_storage_keys)) == 6
    assert set(sj_case_ids).isdisjoint(darun_case_ids)
    assert set(sj_storage_keys).isdisjoint(darun_storage_keys)

    # Reading room validation
    assert reading_room["seriesKey"] == "suojiang"
    assert reading_room["archiveBrand"] == "锁江水文档案"
    assert reading_room["snapshotButtonLabels"] == {"enter": "切至极枯水位", "exit": "返回现行水位"}
    assert reading_room["records"] == []
    assert reading_room["dossierUrl"] == "/static/mystery/data/suojiang-finale-dossier.json"
    assert len(reading_room["sites"]) == 1
    assert reading_room["sites"][0]["kind"] == "entry"
    assert reading_room["sites"][0]["style"] == "directory"
    assert reading_room["entry"]["id"] == "collate-water"
    assert [field["accept"][0] for field in reading_room["entry"]["fields"]] == list(EXPECTED_SLIPS)
    finale_roots = {f"https://{site['domain']}/" for site in finale["sites"]}
    rr_valid_urls = _valid_urls_for_dossier(reading_room, extra_roots=finale_roots)
    for loc, url in _iter_urls(reading_room):
        assert url in rr_valid_urls, f"Dead URL in suojiang-reading-room.json ({loc}): {url}"

    # Acts 1-5 validation
    for index, (act, expected_slip) in enumerate(zip(acts, EXPECTED_SLIPS, strict=True), start=1):
        label = f"suojiang-act-{index}.json"
        assert act["caseId"] == f"CASE-SJ-0{index}"
        assert act["storageKey"] == f"suojiang_save_v1_ch0{index}"
        assert act["seriesKey"] == "suojiang"
        assert act["archiveBrand"] == "锁江水文档案"
        assert act["snapshotButtonLabels"] == {"enter": "切至极枯水位", "exit": "返回现行水位"}
        assert act["search"]["domain"] == "search.suojiang.lh"

        sites = act["sites"]
        assert len(sites) == 6, f"{label} expected 6 sites"
        assert sites[0]["style"] == "directory"
        assert sites[5]["style"] == "office" and sites[5].get("kind") == "review"
        assert {link["url"] for link in sites[0]["links"]} == {
            f"https://{site['domain']}/" for site in sites[1:]
        }
        for site in sites:
            assert site["style"] in ALLOWED_STYLES

        site_domains = {site["domain"] for site in sites}
        records = act["records"]
        route_pairs = {(record["site"], record["id"]) for record in records}
        assert len(records) >= 32, f"{label} expected >=32 records, got {len(records)}"
        assert len(route_pairs) == len(records), f"{label} has duplicate (site, id)"
        for record in records:
            assert record["site"] in site_domains, f"{label} invalid record site {record['site']}"
            assert record.get("paragraphs"), f"{label} empty paragraphs on {record['id']}"

        snapshots = [r for r in records if isinstance(r.get("snapshot"), dict)]
        assert len(snapshots) >= 2, f"{label} expected >=2 snapshot records"
        assert all(
            str(r["snapshot"].get("bannerText", "")).startswith("极枯水位 -2.4m 快照｜")
            for r in snapshots
        ), f"{label} missing custom snapshot bannerText"

        sources = [r for r in records if isinstance(r.get("source"), str) and "<!--" in r["source"]]
        assert len(sources) >= 2, f"{label} expected >=2 source comment records"
        assert any("守水人-壬" in r["source"] for r in sources)

        hidden = [r for r in records if r.get("listed") is False and r.get("index") == "site"]
        assert len(hidden) >= 2, f"{label} expected >=2 unlisted index:'site' records"

        checks = act["checks"]
        assert len(checks) == 10, f"{label} expected 10 checks"
        assert len({c["id"] for c in checks}) == 10
        conclusion = act["conclusion"]
        assert conclusion["id"] == "receipt"
        assert len(conclusion["fields"]) >= 4

        valid_urls = _valid_urls_for_dossier(act)
        for loc, url in _iter_urls(act):
            assert url in valid_urls, f"Dead URL in {label} ({loc}): {url}"

        corpus = _unlocked_records_corpus(act)
        for work in [*checks, conclusion]:
            assert len(work["fields"]) >= 3
            assert work["leads"] and work["receipt"]
            for field in work["fields"]:
                assert field["accept"], f"{label} empty accept on {work['id']}:{field['label']}"
                ans = field["accept"][0]
                assert ans in corpus, (
                    f"Solvability failure in {label} ({work['id']}:{field['label']}): "
                    f"accept[0]={ans!r} not verbatim in unlocked records"
                )

        assert conclusion["receipt"][-1].endswith(f"本卷水文回执签号：{expected_slip}。"), (
            f"{label} receipt[-1] mismatch: {conclusion['receipt'][-1]!r}"
        )
        raw_payload = json.dumps(act, ensure_ascii=False)
        assert "search.qiandu.lh" not in raw_payload
        assert "太闰" not in raw_payload

    # Finale dossier validation
    assert len(finale["sites"]) == 4
    for site in finale["sites"]:
        assert site["style"] in ALLOWED_STYLES
    assert finale["sites"][-1].get("kind") == "review"
    finale_domains = {site["domain"] for site in finale["sites"]}
    finale_records = finale["records"]
    finale_pairs = {(r["site"], r["id"]) for r in finale_records}
    assert len(finale_records) >= 20
    assert len(finale_pairs) == len(finale_records)
    for record in finale_records:
        assert record["site"] in finale_domains
        assert record.get("paragraphs")

    finale_snaps = [r for r in finale_records if isinstance(r.get("snapshot"), dict)]
    assert len(finale_snaps) >= 2
    assert all(
        str(r["snapshot"].get("bannerText", "")).startswith("极枯水位 -2.4m 快照｜")
        for r in finale_snaps
    )
    finale_sources = [r for r in finale_records if isinstance(r.get("source"), str) and "<!--" in r["source"]]
    assert len(finale_sources) >= 2

    closing_rec = next(
        r for r in finale_records if r["site"] == "yaoce.suojiang.lh" and r["id"] == "closing-slip"
    )
    assert closing_rec.get("requiresGate") == "filed:receipt"
    assert any(
        link["url"] == "https://yaoce.suojiang.lh/closing-slip"
        and link.get("requiresGate") == "filed:receipt"
        for link in finale["conclusion"]["links"]
    )

    assert len(finale["checks"]) == 6
    assert finale["conclusion"]["id"] == "receipt"
    finale_valid_urls = _valid_urls_for_dossier(finale)
    for loc, url in _iter_urls(finale):
        assert url in finale_valid_urls, f"Dead URL in suojiang-finale-dossier.json ({loc}): {url}"

    finale_corpus = _unlocked_records_corpus(finale)
    for work in [*finale["checks"], finale["conclusion"]]:
        assert len(work["fields"]) >= 3
        assert work["leads"] and work["receipt"]
        for field in work["fields"]:
            assert field["accept"]
            ans = field["accept"][0]
            assert ans in finale_corpus, (
                f"Solvability failure in suojiang-finale-dossier.json "
                f"({work['id']}:{field['label']}): accept[0]={ans!r} not verbatim in unlocked records"
            )
