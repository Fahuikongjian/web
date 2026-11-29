"""百药图 data and browser coverage. Run explicitly with pytest baiyao_suite.py."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

# Support both the workspace draft and its eventual location under tests/.
ROOT = next(path for path in Path(__file__).resolve().parents if (path / "backend" / "renderer.py").is_file())
sys.path.insert(0, str(ROOT))

from tests.test_e2e_browser import (
    _assert_clean_page,
    _assert_no_horizontal_overflow,
    _attach_error_collectors,
)
from tests.test_shiyin import (
    _navigate,
    _review_base,
    _source,
    _strings,
    _submit,
    browser,
    open_page,
    site_url,
    subpath_url,
)

GALLERY = "/mystery/baiyao/"
ROOM = GALLERY + "reading-room/"
VAULT = "https://zonglu.baiyao.lh/"
SEARCH = "https://search.baiyao.lh/"
SNAPSHOT_LABELS = {"enter": "切至原始药方", "exit": "返回现行抄本"}
SOURCE = "审方人-辛"
FINISH = "【百药总录完】"
CLOSING_TITLE = "顾青芷留笺 · 百药归正之后"
SLIPS = ("QZ", "PZ", "YW", "YG", "BB")
ACT_FILES = tuple(f"baiyao-act-{volume}.json" for volume in range(1, 6))
ROOM_FILE = "baiyao-reading-room.json"
FINALE_FILE = "baiyao-finale-dossier.json"
MEDIA_URLS = (
    "https://yaozhi.qingzhiping.lh/herb-morphology",
    "https://paozhi.baicaoxi.lh/copper-mortar-evidence",
    "https://guanyao.yaowanggu.lh/ledger-tamper-photo",
    "https://yaofang.xianyi.lh/cabinet-drawer-evidence",
    "https://biaoben.biaoben.lh/2026-specimen-photo",
)
HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\U00020000-\U0002ebef\U00030000-\U000323af]")


@pytest.fixture(scope="module")
def dossiers():
    data_dir = ROOT / "static" / "mystery" / "data"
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
                assert (ROOT / urlsplit(src).path.lstrip("/")).is_file(), (name, record["id"], src)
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


def _theme(page):
    return page.evaluate(
        """() => {
            const card = document.querySelector(
                '.hub-card--featured, .darun-card--act, .sj-card--act, .sy-card--act, .by-card--act'
            );
            return {
                body: getComputedStyle(document.body).backgroundColor,
                border: getComputedStyle(card).borderColor,
            };
        }"""
    )


def _open_reading_room(page, base):
    continuation = page.locator("#continuation")
    link = continuation.locator('a[href$="/mystery/baiyao/reading-room/"]')
    expect(link).to_be_hidden()
    continuation.get_by_text("未完待续", exact=True).click()
    expect(link).to_be_visible()
    link.click()
    expect(page).to_have_url(base + ROOM)


def test_baiyao_two_level_gallery_and_theme(open_page, site_url):
    for width, height in ((1440, 900), (390, 844)):
        viewport = f"{width}x{height}"
        page = open_page(width, height)
        errors = _attach_error_collectors(page)
        page.goto(site_url + "/mystery/", wait_until="load")
        expect(page.locator("[data-reel-card]")).to_have_count(7)
        expect(page.locator(".hub-topbar-status")).to_contain_text("05 已开卷")
        _assert_no_horizontal_overflow(page, page.url, viewport)
        hub_theme = _theme(page)
        page.get_by_role("link", name="百药图", exact=False).click()
        expect(page).to_have_url(site_url + GALLERY)
        expect(page.locator('[data-mystery-level="baiyao"]')).to_have_count(1)
        expect(page.locator("[data-reel-card]")).to_have_count(6)
        expect(page.locator("[data-reel-card] a[href*='/act-']")).to_have_count(5)
        images = '[data-reel-card] img[src$=".webp"]'
        expect(page.locator(images)).to_have_count(6)
        page.wait_for_function(
            """selector => {
                const images = [...document.querySelectorAll(selector)];
                return images.length === 6 && images.every(img => img.complete && img.naturalWidth > 0);
            }""",
            arg=images,
        )
        large_svgs = page.locator("[data-reel-card] svg").evaluate_all(
            """svgs => svgs.filter(svg => {
                const {width, height} = svg.getBoundingClientRect();
                return width >= 100 && height >= 100;
            }).length"""
        )
        assert large_svgs == 0, viewport
        _assert_no_horizontal_overflow(page, page.url, viewport)

        reel = page.locator("[data-horizontal-reel]")
        box = reel.bounding_box()
        assert box is not None
        before = reel.evaluate("el => el.scrollLeft")
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        page.mouse.wheel(0, 520)
        page.wait_for_function(
            "before => document.querySelector('[data-horizontal-reel]').scrollLeft > before",
            arg=before,
        )
        theme = _theme(page)
        assert theme["body"] != hub_theme["body"], viewport
        _open_reading_room(page, site_url)
        for series in ("darun", "suojiang", "shiyin"):
            page.goto(site_url + f"/mystery/{series}/", wait_until="load")
            other = _theme(page)
            assert theme["body"] != other["body"], (viewport, series)
            assert theme["border"] != other["border"], (viewport, series)
        _assert_clean_page(errors, f"baiyao gallery {viewport}")


def _link(page, target):
    return page.locator(f'a[data-mystery-link="{target}"]')


def _assert_media(page, target):
    _navigate(page, target)
    image = page.locator(".arch-evidence-photo img")
    expect(image).to_be_visible()
    assert image.evaluate("async img => { await img.decode(); return img.complete && img.naturalWidth > 0; }"), target


def _search(page, query):
    _navigate(page, SEARCH)
    field = page.get_by_role("searchbox", name="检索关键词")
    field.fill(query)
    field.press("Enter")


def _investigate_act_one(page, data):
    _navigate(page, "https://yaopu.qingzhiping.lh/prescription-copy")
    snapshot = page.locator("[data-snapshot]")
    document = page.locator(".archive-document")
    expect(snapshot).to_have_text(SNAPSHOT_LABELS["enter"])
    snapshot.click()
    expect(snapshot).to_have_attribute("aria-pressed", "true")
    expect(document).to_contain_text("元参三钱")
    page.reload(wait_until="load")
    expect(snapshot).to_have_text(SNAPSHOT_LABELS["exit"])
    expect(snapshot).to_have_attribute("aria-pressed", "true")
    expect(document).to_contain_text("元参三钱")
    snapshot.click()
    expect(snapshot).to_have_text(SNAPSHOT_LABELS["enter"])

    _navigate(page, "https://jiance.qingzhiping.lh/bc10-field-note")
    viewer = _source(page)
    expect(viewer.locator("pre")).to_contain_text(SOURCE)
    viewer.get_by_role("button", name="关闭").click()

    hidden = "https://yaopu.qingzhiping.lh/handwritten-margin"
    keyword = "避讳误抄"
    _search(page, keyword)
    tabs = page.locator(".site-search-tab")
    expect(tabs).to_have_count(1)
    expect(_link(page, hidden)).to_have_count(0)
    _search(page, f"site:{urlsplit(hidden).hostname} {keyword}")
    expect(tabs).to_have_count(1)
    expect(_link(page, hidden)).to_be_visible()
    _link(page, hidden).click()
    expect(document).to_contain_text(keyword)

    sealed = "https://yaopu.qingzhiping.lh/bc10-sealed-bag"
    egg = next(egg for egg in data["search"]["easterEggs"] if "BC10JC0514" in egg["triggers"])
    _search(page, "BC10JC0514")
    expect(tabs).to_have_count(1)
    expect(page.get_by_text(egg["bannerTitle"], exact=True)).to_be_visible()
    _link(page, sealed).first.click()
    record = next(record for record in data["records"] if record["id"] == "bc10-sealed-bag")
    expect(document.get_by_role("heading", name=record["title"], exact=True)).to_be_visible()


def _file_reviews(page, data, *, follow_links=False):
    review_base = _review_base(data)
    works = [*data["checks"], data["conclusion"]]
    for index, work in enumerate(works):
        target = review_base + work["id"]
        if index and follow_links:
            page.locator(".archive-document").locator(f'a[data-mystery-link="{target}"]').click()
        else:
            _navigate(page, target)
        if index == 0:
            _submit(page, work, wrong=True)
            expect(page.locator(".archive-receipt")).to_have_count(0)
        _submit(page, work)


def _walk_act(page, base, volume, data, *, desktop=False):
    page.goto(base + GALLERY + f"act-{volume}/", wait_until="load")
    expect(page.get_by_role("heading", name=data["sites"][0]["heading"], exact=True)).to_be_visible()
    expect(page.locator("body")).to_have_attribute("data-series", "baiyao")
    _assert_media(page, MEDIA_URLS[volume - 1])
    _assert_no_horizontal_overflow(page, page.url, f"baiyao act {volume} media")
    if desktop:
        _investigate_act_one(page, data)
    _file_reviews(page, data, follow_links=desktop)
    page.reload(wait_until="load")
    expect(page.locator(".archive-receipt")).to_contain_text(_slip_receipt(volume))
    _assert_no_horizontal_overflow(page, page.url, f"baiyao act {volume} receipt")


def test_baiyao_act_1_desktop_full_walkthrough(open_page, site_url, dossiers):
    page = open_page(1440, 900)
    errors = _attach_error_collectors(page)
    _walk_act(page, site_url, 1, dossiers[ACT_FILES[0]], desktop=True)
    _assert_clean_page(errors, "baiyao act 1 desktop")


@pytest.mark.parametrize("volume", range(1, 6))
def test_baiyao_acts_mobile_subpath_completion(open_page, subpath_url, volume, dossiers):
    page = open_page(390, 844)
    errors = _attach_error_collectors(page)
    page.goto(subpath_url + GALLERY, wait_until="load")
    act = dossiers[ACT_FILES[volume - 1]]
    key = act["storageKey"]
    other_keys = [dossiers[name]["storageKey"] for name in (*ACT_FILES, ROOM_FILE) if name != ACT_FILES[volume - 1]]
    page.evaluate(
        """keys => keys.forEach(key => localStorage.setItem(key, JSON.stringify({sentinel: key})))""",
        [*other_keys, "darun_save_v1_ch01"],
    )
    before = page.evaluate("Object.fromEntries(Object.entries(localStorage))")
    assert key not in before
    _walk_act(page, subpath_url, volume, act)
    assert page.url.startswith(subpath_url + GALLERY)
    after = page.evaluate("Object.fromEntries(Object.entries(localStorage))")
    assert json.loads(after.pop(key)), key
    assert after == before
    _assert_clean_page(errors, f"baiyao act {volume} mobile subpath")


def test_baiyao_reading_room_and_finale_subpath(open_page, subpath_url, dossiers):
    page = open_page(1440, 900)
    errors = _attach_error_collectors(page)
    dossier_url = subpath_url + "/static/mystery/data/" + FINALE_FILE
    requests = []
    page.on("request", lambda request: requests.append(request.url) if request.url.endswith("/" + FINALE_FILE) else None)

    page.goto(subpath_url + GALLERY, wait_until="load")
    _open_reading_room(page, subpath_url)
    expect(page.locator("meta[name=robots]")).to_have_attribute("content", "noindex")
    room = dossiers[ROOM_FILE]
    _navigate(page, VAULT)
    expect(page.get_by_role("heading", name="该网址没有存入本卷")).to_be_visible()
    expect(_link(page, VAULT)).to_have_count(0)
    _navigate(page, room["homeUrl"])
    _submit(page, room["entry"], wrong=True)
    expect(page.locator(".archive-receipt")).to_have_count(0)
    assert requests == []
    with page.expect_response(dossier_url) as loaded:
        _submit(page, room["entry"])
    assert loaded.value.ok
    assert requests == [dossier_url]
    finale = dossiers[FINALE_FILE]
    assert loaded.value.json() == finale
    _link(page, VAULT).click()
    expect(page.get_by_role("heading", name=finale["sites"][0]["heading"], exact=True)).to_be_visible()

    closing = VAULT + "closing-herb-note"
    _navigate(page, closing)
    expect(page.get_by_role("heading", name="此页未归档")).to_be_visible()
    _assert_media(page, VAULT + "sealed-vault-visual")
    _navigate(page, "https://jiaokan.baiyao.lh/by100-mirror")
    document = page.locator(".archive-document")
    snapshot = page.locator("[data-snapshot]")
    expect(snapshot).to_have_text(SNAPSHOT_LABELS["enter"])
    for clue in ("星环手记", "BY-100-OVERWRITE"):
        expect(document).not_to_contain_text(clue)
    snapshot.click()
    expect(snapshot).to_have_text(SNAPSHOT_LABELS["exit"])
    for clue in ("星环手记", "BY-100-OVERWRITE"):
        expect(document).to_contain_text(clue)

    _file_reviews(page, finale)
    page.reload(wait_until="load")
    expect(page.locator(".archive-receipt")).to_contain_text(FINISH)
    _link(page, closing).click()
    expect(page.get_by_role("heading", name=CLOSING_TITLE, exact=True)).to_be_visible()
    _assert_no_horizontal_overflow(page, page.url, "baiyao finale closing")
    _assert_clean_page(errors, "baiyao reading room and finale subpath")
