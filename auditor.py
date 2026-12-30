"""Targeted accessibility checks at a 375 CSS pixel viewport."""
from difflib import unified_diff
from ipaddress import ip_address
import re
import socket
from time import perf_counter
from urllib.parse import urlsplit

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

from core.runner import ROOT, open_checkout

DEMO = ROOT / "demo_app/index.html"


def public_url(url):
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None:
        return False
    try:
        addresses = socket.getaddrinfo(parts.hostname, parts.port or 443, type=socket.SOCK_STREAM)
        return bool(addresses) and all(ip_address(a[4][0]).is_global for a in addresses)
    except (ValueError, OSError):
        return False


def luminance(rgb):
    channels = [n / 255 for n in rgb]
    linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in channels]
    return sum(v * w for v, w in zip(linear, (.2126, .7152, .0722)))


MEASURE = """
() => {
 const width = document.documentElement.clientWidth;
 const overflow = document.documentElement.scrollWidth - width;
 const rows = [];
 for (const el of document.body.querySelectorAll('*')) {
   const r = el.getBoundingClientRect(), s = getComputedStyle(el);
   if (!r.width || !r.height || s.visibility !== 'visible') continue;
   const field = el.matches('input:not([type=hidden],[type=submit],[type=button],[type=reset],[type=image]),select,textarea');
   const button = el.matches('button,[role=button],input[type=submit],input[type=button]');
   const wide = overflow > 1 && (r.right > width+1 || r.left < -1) && r.width > 0;
   if (!(field || button || wide)) continue;
   const named = el.getAttribute('aria-label')?.trim() ||
     el.getAttribute('aria-labelledby')?.split(/\\s+/).some(id => document.getElementById(id)?.textContent.trim()) ||
     Array.from(el.labels || []).some(l => l.textContent.trim());
   let bg = s.backgroundColor;
   for (let p=el.parentElement; bg==='rgba(0, 0, 0, 0)' && p; p=p.parentElement)
     bg = getComputedStyle(p).backgroundColor;
   if (bg==='rgba(0, 0, 0, 0)') bg='rgb(255, 255, 255)';
   const large = parseFloat(s.fontSize) >= (Number(s.fontWeight)>=700 ? 18.67 : 24);
   rows.push({html:el.cloneNode(false).outerHTML, missing:field&&!named,
     button:button && !el.disabled && !!(el.innerText || el.value || '').trim() && s.backgroundImage==='none',
     fg:s.color,bg,limit:large?3:4.5,wide,overflow,width});
 }
 return rows;
}
"""


def inspect_page(page):
    defects, before, after = [], [], []
    page.evaluate("document.fonts.ready")
    for row in page.evaluate(MEASURE):
        tag = BeautifulSoup(row["html"], "html.parser").find()
        for attr in list(tag.attrs):
            if attr.startswith("on") or attr in {"value", "src", "href", "nonce"}:
                del tag[attr]
        original = str(tag).split("</", 1)[0]
        target = tag.name + ("#" + tag["id"] if tag.get("id") else "")
        issues = []
        styles = []
        if row["missing"]:
            name = tag.get("name") or tag.get("id") or tag.get("placeholder") or tag.get("type") or "Field"
            tag["aria-label"] = re.sub("[-_]+", " ", name).strip().capitalize()
            issues.append(("label", "1.3.1", "Missing associated label or ARIA name"))
        if row["button"] and all(row[k].startswith("rgb(") for k in ("fg", "bg")):
            dark, light = sorted(luminance(map(int, re.findall(r"\d+", row[k]))) for k in ("fg", "bg"))
            ratio = (light + .05) / (dark + .05)
            if ratio < row["limit"]:
                issues.append(("contrast", "1.4.3", f"Button contrast {ratio:.2f}:1 below {row['limit']}:1"))
                styles.append("background:#205940 !important;color:#fff !important")
        if row["wide"]:
            issues.append(("overflow", "1.4.10", f"Page exceeds {row['width']}px by {row['overflow']}px"))
            styles.append("box-sizing:border-box;min-width:0;max-width:100%;overflow-wrap:anywhere")
        if styles:
            tag["style"] = ";".join([tag.get("style", ""), *styles]).lstrip(";")
        if issues:
            before.append(original + "\n")
            after.append(str(tag).split("</", 1)[0] + "\n")
            defects.extend(dict(kind=k, wcag=w, element=target, detail=d) for k, w, d in issues)
    return defects, before, after


def patch_demo(source, defects):
    kinds = {d["kind"] for d in defects}
    if "label" in kinds:
        source = source.replace('<label for="customer-email">Email address</label><input',
                                '<label>Email address<input').replace('autocomplete="email">', 'autocomplete="email"></label>')
    if "contrast" in kinds:
        source = source.replace("background:#e2e8f0;color:#94a3b8", "background:#205940;color:#fff")
    if "overflow" in kinds:
        source = source.replace("min-width:420px", "min-width:0;max-width:100%;overflow-wrap:anywhere")
    return source


def audit_page(app_version="v2", url=None):
    started = perf_counter()
    if url is not None and not public_url(url):
        raise ValueError("Enter a public HTTP or HTTPS URL without credentials.")
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 375, "height": 812},
                                      service_workers="block", accept_downloads=False)
        page = context.new_page()
        if url is not None:
            context.route("**/*", lambda route: route.continue_() if public_url(route.request.url)
                          and route.request.method in ("GET", "HEAD") else route.abort())
            context.route_web_socket("**/*", lambda ws: ws.close())
            response = page.goto(url, wait_until="load", timeout=20000)
            if not response or not response.ok:
                raise ValueError("Target did not return a successful page.")
        else:
            open_checkout(page, app_version)
        defects, before, after = inspect_page(page)
        filename = "rendered-elements.html"
        verification = "Suggested markup only. Review field names and verify against the live site's source."
        verified = None
        if url is None:
            filename = "demo_app/index.html"
            source = DEMO.read_text(encoding="utf-8")
            patched = patch_demo(source, defects)
            before, after = source.splitlines(True), patched.splitlines(True)
            # Use a fresh document so the fixture stays broken for repeatable demos.
            check = context.new_page()
            check.set_content(patched)
            if app_version == "v2":
                check.get_by_role("switch").click()
            remaining = inspect_page(check)[0]
            check.get_by_label("Email address").fill("qa@example.com", timeout=3000)
            check.get_by_role("button").click(timeout=3000)
            verified = not remaining and check.get_by_text("Order Confirmed!").is_visible()
            verification = f"Chromium · {len(remaining)} findings after patch · checkout " + (
                "confirmed" if check.get_by_text("Order Confirmed!").is_visible() else "failed")
        browser.close()
    diff = "".join(unified_diff(before, after, "a/" + filename, "b/" + filename))
    return dict(defects=defects, diff=diff, verified=verified, verification=verification,
                execution_time=perf_counter() - started, target=url or app_version)
