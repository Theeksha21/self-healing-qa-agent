import os
from pathlib import Path
import subprocess
import sys

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def open_checkout(page, app_version="v1"):
    if app_version not in ("v1", "v2"):
        raise ValueError("Expected v1 or v2")
    page.goto((ROOT / "demo_app/index.html").as_uri())
    page.set_default_timeout(2500)
    if app_version == "v2":
        page.get_by_role("switch").click()


def capture_dom(app_version):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            page = browser.new_page()
            open_checkout(page, app_version)
            soup = BeautifulSoup(page.content(), "html.parser")
        finally:
            browser.close()
    for node in soup.select("script, style, svg, head"):
        node.decompose()
    for node in soup.find_all(True):
        if node.name not in {"form", "input", "button", "label", "a"}:
            node.unwrap()
        else:
            node.attrs = {k: v for k, v in node.attrs.items()
                          if k in {"id", "name", "type", "role", "for", "placeholder", "aria-label", "href"}}
    return "\n".join(str(tag) for tag in soup.find_all(recursive=False))


def run_test_and_capture(test_path, app_version="v1"):
    if app_version not in ("v1", "v2"):
        raise ValueError("Expected v1 or v2")
    path = Path(test_path).resolve()
    code = path.read_text(encoding="utf-8")
    env = dict(os.environ, QA_APP_VERSION=app_version, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    env.pop("OPENAI_API_KEY", None)
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--tb=long", "--color=no", str(path)],
        cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, timeout=60,
    )
    result = dict(status="PASSED" if not proc.returncode else "FAILED",
                  error_log=proc.stdout if proc.returncode else "", test_code=code,
                  dom_snapshot="", output=proc.stdout)
    if proc.returncode:
        try:
            result["dom_snapshot"] = capture_dom(app_version)
        except Exception as exc:
            result["error_log"] += f"\nSnapshot unavailable: {exc}"
    return result
