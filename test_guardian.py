import pytest
from playwright.sync_api import sync_playwright

from core.auditor import DEMO, audit_page, inspect_page
from core.report import score, summary


def test_demo_audit():
    original = DEMO.read_bytes()
    v1 = audit_page("v1")
    assert v1["verified"] and not v1["defects"] and not v1["diff"]
    v2 = audit_page("v2")
    if b"min-width:420px" in original:
        assert {item["kind"] for item in v2["defects"]} == {"label", "contrast", "overflow"}
        assert "+++ b/demo_app/index.html" in v2["diff"]
    else:
        assert not v2["defects"] and not v2["diff"]
    assert v2["verified"]
    assert original == DEMO.read_bytes()


def test_custom_markup():
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 375, "height": 812})
        page.set_content("""
            <span id="name">Full name</span><input aria-labelledby="name">
            <input type="hidden"><input name="city" value="private">
            <button style="color:#ccc;background:white;width:500px">Submit</button>
        """)
        defects, before, after = inspect_page(page)
        assert sorted(d["kind"] for d in defects) == ["contrast", "label", "overflow"]
        assert "private" not in "".join(before + after)
        assert 'aria-label="City"' in "".join(after)
        browser.close()


@pytest.mark.parametrize("url", ["file:///tmp/page", "http://127.0.0.1", "http://[::1]"])
def test_private_targets_rejected(url):
    with pytest.raises(ValueError):
        audit_page(url=url)


def test_combined_report():
    old = 'page.click("#old")'
    new = 'page.get_by_role("button").click()'
    assert score(old) == 0 and score(new) == 100
    test = dict(status="PASSED", mode="offline", attempts=1, execution_time=1,
                before=old, after=new, events=["PASSED"], diff="qa patch", runs=[("v2", "1 passed")])
    audit = dict(defects=[], execution_time=2, verification="confirmed", diff="ui patch")
    report = summary("v2", test, audit)
    assert all(item in report for item in ("qa patch", "ui patch", "1 passed", "confirmed"))
