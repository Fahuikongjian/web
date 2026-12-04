"""Integrity checks for the source archive behind 百药图."""

from __future__ import annotations

import json
import re
from urllib.parse import urlsplit

import pytest

from tests.conftest import PROJECT_ROOT
from tests.test_shiyin import _strings


SNAPSHOT_LABELS = {"enter": "切至原始药方", "exit": "返回现行抄本"}
SOURCE = "审方人-辛"
FINISH = "【百药总录完】"
CLOSING_TITLE = "顾青芷留笺 · 百药归正之后"
SLIPS = ("QZ", "PZ", "YW", "YG", "BB")
ACT_FILES = tuple(f"baiyao-act-{volume}.json" for volume in range(1, 6))
ROOM_FILE = "baiyao-reading-room.json"
FINALE_FILE = "baiyao-finale-dossier.json"
HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U0002ebef\U00030000-\U000323af]")


@pytest.fixture(scope="module")
def dossiers():
    data_dir = PROJECT_ROOT / "static" / "mystery" / "data"
    result = {
        path.name: json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(data_dir.glob("baiyao-*.json"))
    }
    assert set(result) == {*ACT_FILES, ROOM_FILE, FINALE_FILE}
    return result


def _slip_receipt(volume):
    return f"本卷本草验签：{SLIPS[volume - 1]}。"


def test_baiyao_data_integrity_and_solvability_gate(dossiers):
    for name, data in dossiers.items():
        records = data["records"]
        corpus = "\n".join(_strings(records))
        dossier_text = "\n".join(_strings(data))
        assert all(icon not in dossier_text for icon in ("⚠", "⏱")), name
        if name != FINALE_FILE:
            assert all(spoiler not in dossier_text for spoiler in ("星环手记", "OVERWRITE")), name
        for record in records:
            if "media" in record:
                src = record["media"]["src"]
                assert (PROJECT_ROOT / urlsplit(src).path.lstrip("/")).is_file(), (name, record["id"], src)
        works = [*data.get("checks", [])]
        if "conclusion" in data:
            works.append(data["conclusion"])
        for work in works:
            assert work["fields"] and work["receipt"], (name, work["id"])
            for field in work["fields"]:
                assert field["accept"] and field["accept"][0].strip(), (work["id"], field["label"])
                assert field["accept"][0] in corpus, (name, work["id"], field["label"])

    for volume, name in enumerate(ACT_FILES, 1):
        act = dossiers[name]
        assert act["caseId"] == f"CASE-BY-{volume:02}"
        assert act["storageKey"] == f"baiyao_save_v1_ch{volume:02}"
        assert act["seriesKey"] == "baiyao"
        assert act["snapshotButtonLabels"] == SNAPSHOT_LABELS
        assert len(act["records"]) == 32
        assert len(act["checks"]) == 10
        assert len(HAN.findall("\n".join(_strings(act["records"])))) >= 17_000, name
        assert any(SOURCE in (record.get("source") or "") for record in act["records"]), name
        assert any(record.get("media") for record in act["records"]), name
        assert act["conclusion"]["receipt"][-1] == _slip_receipt(volume)

    room = dossiers[ROOM_FILE]
    assert room["caseId"] == "CASE-BY-00"
    assert room["storageKey"] == "baiyao_save_v1_finale"
    assert room["robots"] == "noindex"
    assert tuple(field["accept"][0] for field in room["entry"]["fields"]) == SLIPS

    finale = dossiers[FINALE_FILE]
    assert set(finale) == {"sites", "records", "checks", "conclusion"}
    assert len(finale["records"]) == 20
    assert len(finale["checks"]) == 6
    assert len(HAN.findall("\n".join(_strings(finale["records"])))) >= 8_500
    assert FINISH in "\n".join(finale["conclusion"]["receipt"])
    closing = next(record for record in finale["records"] if record["id"] == "closing-herb-note")
    assert closing["title"] == CLOSING_TITLE
    assert closing["requiresGate"] == "filed:receipt"
