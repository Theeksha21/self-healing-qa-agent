from unittest.mock import patch

import pytest

from core import orchestrator
from core.healer import heal_test
from core.runner import ROOT

SOURCE = (ROOT / "core/checkout_v1.txt").read_text()
DOM = """<form><label>Email address<input type="email" placeholder="you@example.com"></label>
<button>Pay Now</button></form>"""


def test_offline_repair():
    code = heal_test(SOURCE, "TimeoutError", DOM)
    assert 'get_by_label("Email address").fill("shopper@example.com")' in code
    assert 'get_by_role("button").click()' in code
    assert 'expect(page.get_by_text("Order Confirmed!", exact=True)).to_be_visible()' in code


def test_reject_untrusted_model_code():
    with patch("openai.OpenAI") as client:
        create = client.return_value.__enter__.return_value.chat.completions.create
        create.return_value.choices[0].message.content = '{"email":"exit()", "purchase":"exit()"}'
        with pytest.raises(ValueError, match="unsupported locator"):
            heal_test(SOURCE, "TimeoutError", DOM, "mock")


def test_rollback_after_three_failed_repairs(tmp_path, monkeypatch):
    path = tmp_path / "test_checkout.py"
    path.write_text(SOURCE)

    def fail(path, version):
        return dict(status="FAILED", test_code=path.read_text(),
                    error_log="TimeoutError", dom_snapshot=DOM)

    monkeypatch.setattr(orchestrator, "run_test_and_capture", fail)
    report = orchestrator.run_and_heal(path)
    assert report["attempts"] == 3
    assert report["status"] == "FAILED"
    assert path.read_text() == path.with_suffix(".py.bak").read_text() == SOURCE
