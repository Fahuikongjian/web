"""Browser coverage for 《镇宅经》 and its five-signature finale."""

import json
from urllib.parse import urlsplit

from playwright.sync_api import expect

from tests.test_e2e_browser import (
    PROJECT_ROOT,
    _assert_clean_page,
    _assert_no_horizontal_overflow,
    _attach_error_collectors,
)
from tests.test_shiyin import (
    _navigate,
    _review_base,
    _source,
    _submit,
    browser,
    open_page,
    subpath_url,
)


CATALOGUE = "/mystery/zhenzhai/"


def _load(name):
    path = PROJECT_ROOT / "static" / "mystery" / "data" / f"zhenzhai-{name}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _record_url(record):
    return f"https://{record['site']}/{record['id']}"


def _visit_evidence(page, data):
    photographed = next(record for record in data["records"] if "media" in record)
    _navigate(page, _record_url(photographed))
    image = page.locator(".arch-evidence-photo img")
    expect(image).to_be_visible()
    assert image.evaluate("async img => { await img.decode(); return img.naturalWidth > 0; }")
    snapshot = next(record for record in data["records"] if "snapshot" in record)
    _navigate(page, _record_url(snapshot))
    toggle = page.locator("[data-snapshot]")
    expect(toggle).to_have_text("调阅纸本影印")
    toggle.click()
    expect(toggle).to_have_text("返回公开转录")
    expect(page.locator(".archive-document")).to_contain_text(snapshot["snapshot"]["paragraphs"][0])
    page.reload(wait_until="load")
    expect(toggle).to_have_attribute("aria-pressed", "true")


def _visit_indexed_attachment(page, data):
    note = next(record for record in data["records"] if "source" in record)
    hidden = next(record for record in data["records"] if record.get("index") == "site")
    term = note["source"].split(f"site:{hidden['site']} ", 1)[1].rstrip("。")
    _navigate(page, _record_url(note))
    viewer = _source(page)
    expect(viewer.locator("pre")).to_contain_text(term)
    viewer.get_by_role("button", name="关闭").click()

    _navigate(page, f"https://{data['search']['domain']}/")
    field = page.get_by_role("searchbox", name="检索关键词")
    result = page.locator(f"a[data-mystery-link='{_record_url(hidden)}']")
    field.fill(term)
    field.press("Enter")
    expect(result).to_have_count(0)
    field.fill(f"site:{hidden['site']} {term}")
    field.press("Enter")
    expect(result).to_be_visible()
    result.click()
    expect(page.get_by_role("heading", name=hidden["title"], exact=True)).to_be_visible()


def _file_reviews(page, data):
    review = _review_base(data)
    _navigate(page, review + data["conclusion"]["id"])
    expect(page.locator("[data-review-form]")).to_have_count(0)
    for index, work in enumerate([*data["checks"], data["conclusion"]]):
        target = review + work["id"]
        page.locator(f".archive-document a[data-mystery-link='{target}']").click()
        if index == 0:
            _submit(page, work, wrong=True)
        _submit(page, work)


def test_zhenzhai_mobile_hub_to_finale(open_page, subpath_url):
    page = open_page(390, 844)
    errors = _attach_error_collectors(page)
    mounted_catalogue = urlsplit(subpath_url).path + CATALOGUE
    page.goto(subpath_url + "/mystery/", wait_until="load")
    page.get_by_role("link", name="进入镇宅经", exact=False).click()
    expect(page).to_have_url(subpath_url + CATALOGUE)
    expect(page.get_by_role("heading", name="镇宅经", exact=True)).to_be_visible()
    expect(page.locator(".zz-register a")).to_have_count(5)
    _assert_no_horizontal_overflow(page, page.url, "《镇宅经》目录")
    page.locator(".zz-register a").first.click()

    signatures = []
    for volume in range(1, 6):
        expect(page).to_have_url(subpath_url + CATALOGUE + f"act-{volume}/")
        data = _load(f"act-{volume}")
        expect(page.get_by_role("heading", name=data["sites"][0]["heading"], exact=True)).to_be_visible()
        _visit_evidence(page, data)
        _visit_indexed_attachment(page, data)
        _file_reviews(page, data)
        receipt = page.locator(".archive-receipt")
        expect(receipt).to_contain_text("本卷匠签")
        signatures.append(receipt.locator("p").last.inner_text().split("：")[-1].rstrip("。"))
        page.get_by_role("link", name="结案附记", exact=False).click()
        _assert_no_horizontal_overflow(page, page.url, f"《镇宅经》第 {volume} 幕")
        next_path = f"act-{volume + 1}/" if volume < 5 else "reading-room/"
        page.locator(f".archive-document a[href='{mounted_catalogue}{next_path}']").click()

    room = _load("reading-room")
    dossier = _load("finale-dossier")
    finale_link = room["entry"]["links"][0]
    expect(page).to_have_url(subpath_url + CATALOGUE + "reading-room/")
    expect(page.locator("meta[name='robots']")).to_have_attribute("content", "noindex")
    _navigate(page, finale_link["url"])
    expect(page.get_by_role("heading", name="该网址没有存入本卷")).to_be_visible()
    _navigate(page, room["homeUrl"])
    _submit(page, room["entry"], wrong=True)
    form = page.locator("[data-review-form]")
    for field, signature in zip(room["entry"]["fields"], signatures, strict=True):
        form.get_by_label(field["label"], exact=True).fill(signature)
    with page.expect_response(subpath_url + room["dossierUrl"]) as loaded:
        form.get_by_role("button").click()
    assert loaded.value.ok
    page.get_by_role("link", name=finale_link["label"]).click()
    expect(page.get_by_role("heading", name=dossier["sites"][0]["heading"], exact=True)).to_be_visible()
    _visit_evidence(page, dossier)
    _file_reviews(page, dossier)
    page.reload(wait_until="load")
    expect(page.locator(".archive-receipt")).to_contain_text("第六格维持空白")
    page.get_by_role("link", name="陆雨声最后一页").click()
    page.get_by_role("link", name="返回《镇宅经》目录").click()
    expect(page).to_have_url(subpath_url + CATALOGUE)
    _assert_clean_page(errors, "《镇宅经》全卷")
