from difflib import SequenceMatcher
from html import escape

import streamlit as st

from core.auditor import audit_page
from core.orchestrator import TEST, reset_test, run_and_heal
from core.report import score, summary

st.set_page_config(page_title="QA & UI Regression Guardian", page_icon="🛡️", layout="wide")


def show_status(events):
    colors = {"FAILED": "red", "HEALING": "orange", "PASSED": "green"}
    timeline.markdown(" → ".join(f":{colors.get(s, 'blue')}-badge[{s}]" for s in events))


def compare(r):
    before, after = r["before"].splitlines(), r["after"].splitlines()
    ops = SequenceMatcher(None, before, after).get_opcodes()
    for side, col in enumerate(st.columns(2)):
        col.markdown("**After**" if side else "**Before**")
        rows = []
        for op, i, j, k, l in ops:
            lines = after[k:l] if side else before[i:j]
            color = ("#19b36a35" if side else "#ef535035") if op != "equal" else "transparent"
            for line in lines + [""] * (max(j-i, l-k) - len(lines)):
                rows.append(f'<div style="background:{color};min-width:100%">{escape(line) or " "}</div>')
        col.markdown('<pre style="overflow:auto;font-size:13px;line-height:1.6"><div style="width:max-content;min-width:100%">'
                     + "".join(rows) + "</div></pre>", unsafe_allow_html=True)


with st.sidebar:
    st.header("Guardian settings")
    custom = st.selectbox("Target Mode", ["Built-in Demo App (v1 vs v2)", "Custom Live URL Audit"]) == "Custom Live URL Audit"
    if custom:
        url = st.text_input("Public page URL", placeholder="https://example.com").strip()
        target = url
        st.caption("Use a trusted public page you have permission to audit. No credentials or private URLs.")
    else:
        url = None
        target = "v2" if st.toggle("Demo App Version (v1 vs v2)", value=True) else "v1"
        key = st.text_input("OpenAI API Key", type="password").strip()
        mode = "OpenAI · gpt-4o-mini" if key else "Local Heuristic Healer"
        st.info(mode)
        st.caption("Sends test, failure details and DOM to OpenAI." if key else "Offline mode · no API key needed")
        if st.button("Reset Test to Broken v1"):
            reset_test()
            st.session_state.pop("test", None)
            st.success("Original v1 selectors restored.")

state = st.session_state
if state.get("selected") != (custom, target):
    state.selected = (custom, target)
    state.pop("test", None)
    state.pop("audit", None)

st.caption("PLAYWRIGHT   /   PYTEST   /   WCAG")
st.title("Autonomous QA & UI Regression Guardian")
st.write("Public page · 375px viewport" if custom else f"Checkout {target} · Test repair and mobile accessibility checks")
qa, ui, pr = st.tabs(["Autonomous Test Healer", "UI & Accessibility Bug Patcher", "Ready-to-Merge GitHub PR Report"])

with qa:
    if custom:
        st.info("Open the UI & Accessibility Bug Patcher to audit this URL. The checkout test targets the built-in demo.")
    else:
        run = st.button("Run & Auto-Heal Tests", type="primary")
        timeline = st.empty()
        if run:
            state.test = run_and_heal(app_version=target, api_key=key, on_status=show_status)
            state.test["mode"] = mode
        if "test" in state:
            r = state.test
            show_status(r["events"])
            a, b, c = st.columns(3)
            a.metric("Locator resilience", f"{score(r['before'])} → {score(r['after'])} / 100")
            b.metric("Repair attempts", r["attempts"])
            c.metric("Elapsed", f"{r['execution_time']:.2f} s")
            st.caption("Average per action · direct selector 0 · placeholder 75 · label or role 100")
            with st.expander("Error log", expanded=r["status"] == "FAILED"):
                st.code(r["error_log"] or "No failures.", language="text")
            st.subheader("Before vs. After")
            compare(r)
        else:
            st.code(TEST.read_text(), language="python")

with ui:
    st.caption("Checks form labels, button contrast and horizontal overflow at 375px.")
    if st.button("Run UI & Accessibility Audit", type="primary", disabled=not target):
        state.pop("audit", None)
        with st.spinner("Measuring the rendered page in Chromium…"):
            try:
                state.audit = audit_page(url=url) if custom else audit_page(target)
            except Exception as exc:
                st.error(f"Audit failed · {exc}")
    if "audit" in state:
        result = state.audit
        st.subheader(f"{len(result['defects'])} findings · {result['execution_time']:.2f} s")
        if result["defects"]:
            st.dataframe(result["defects"], hide_index=True)
        st.subheader("Developer HTML/CSS Fix Diff")
        if result["verified"] is None:
            st.warning(result["verification"])
        elif result["verified"]:
            st.success(result["verification"])
        else:
            st.error(result["verification"])
        if result["diff"]:
            st.code(result["diff"], language="diff")
            st.download_button("Download UI patch", result["diff"], "ui-fix.diff")
        else:
            st.info("No patch generated.")

with pr:
    if "test" in state or "audit" in state:
        content = summary(target, state.get("test"), state.get("audit"))
        st.download_button("Export PR Fix Summary", content, "PR_SUMMARY.md", "text/markdown", type="primary")
        st.code(content, language="markdown")
    else:
        st.info("Run a test or audit to generate the report. Run both on the demo to include both patches.")
