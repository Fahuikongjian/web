"""Integrity checks for the source archive behind 十音簿."""

from __future__ import annotations

import json

import pytest

from tests.conftest import PROJECT_ROOT


DATA_DIR = PROJECT_ROOT / "static" / "mystery" / "data"
SNAPSHOT = "切至原始母带"
RESTORE = "返回数字转录版"
SHIYIN_SOURCE = "审音人-癸"
SLIPS = ("GG", "SH", "JU", "ZH", "YU")
FINISH = "【十音总录完】"
CLOSING_TITLE = "陆闻笙留笺 · 归律之后"


@pytest.fixture(scope="module")
def dossiers() -> dict[str, dict]:
    result = {}
    for path in sorted(DATA_DIR.glob("shiyin-*.json")):
        data = json.loads(path.read_bytes().decode("utf-8"))
        result[path.name] = data
    assert len(result) == 7
    return result


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for child in value.values():
            yield from _strings(child)
    elif isinstance(value, list):
        for child in value:
            yield from _strings(child)


def test_shiyin_data_integrity_and_solvability_gate(dossiers):
    finale = dossiers["shiyin-finale-dossier.json"]
    chapters = [data for name, data in dossiers.items() if name != "shiyin-finale-dossier.json"]
    for key in ("caseId", "storageKey"):
        values = [data[key] for data in chapters]
        assert all(values) and len(set(values)) == 6
    assert set(finale.keys()) == {"sites", "records", "checks", "conclusion"}
    for data in chapters:
        assert data["seriesKey"] == "shiyin"
        assert data["snapshotButtonLabels"]["enter"] == SNAPSHOT
        assert data["snapshotButtonLabels"]["exit"] == RESTORE
        corpus = "\n".join(_strings(data))
        assert "星环手记" not in corpus and "vault-61" not in corpus
    for data in dossiers.values():
        records_corpus = "\n".join(_strings(data["records"]))
        works = [*data.get("checks", [])]
        if data.get("conclusion"):
            works.append(data["conclusion"])
        for work in works:
            assert work["leads"] and work["receipt"] and len(work["fields"]) >= 3
            for field in work["fields"]:
                assert field["accept"] and field["accept"][0] in records_corpus, (work["id"], field["label"])
    for volume in range(1, 6):
        data = dossiers[f"shiyin-act-{volume}.json"]
        assert data["storageKey"] == f"shiyin_save_v1_ch{volume:02}"
        assert len(data["records"]) >= 32
        assert len(data["checks"]) == 10
        assert any(record.get("index") == "site" for record in data["records"])
        assert any(record.get("snapshot") for record in data["records"])
        assert any(SHIYIN_SOURCE in (record.get("source") or "") for record in data["records"])
        assert f"本卷工尺音签：{SLIPS[volume - 1]}。" in data["conclusion"]["receipt"][-1]
    assert len(finale["records"]) >= 20
    assert len(finale["checks"]) == 6
    assert any(record.get("snapshot") for record in finale["records"])
    assert any(SHIYIN_SOURCE in (record.get("source") or "") for record in finale["records"])
    assert FINISH in "\n".join(_strings(finale["conclusion"]))
    closing = next(record for record in finale["records"] if record["title"] == CLOSING_TITLE)
    assert closing["requiresGate"] == "filed:receipt"
