#Live Demo Video
[Watch the Demo Walkthrough on YouTube](https://youtu.be/iSedbjl1sBY)

# Autonomous QA & UI Regression Guardian

Run a real checkout failure, repair the Playwright test and generate a separate
frontend patch for accessibility and mobile regressions.

## Setup

Use Python 3.11 or 3.12. From the extracted project directory on macOS or Linux run

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
playwright install chromium
pytest
streamlit run app.py
```

On Windows PowerShell use `py -m venv .venv` and `.\.venv\Scripts\Activate.ps1`
for the first two commands. On Linux hosts missing browser libraries, run
`playwright install --with-deps chromium` with permission to install system packages.
Initial installation needs internet access. Once installed, blank-key repairs run locally.

## Demo walkthrough

1. Open the Streamlit URL (usually http://localhost:8501). Choose **Built-in Demo App (v1 vs v2)**,
   leave v2 on and keep the key blank for offline mode. **Reset Test to Broken v1**
   overwrites the checkout test with the original v1 selectors.
2. Under **Autonomous Test Healer**, click **Run & Auto-Heal Tests**. The v2 ID
   change triggers a timeout. The healer replaces the two actions with a placeholder
   and button role, preserves the assertion, and reruns pytest. The verified test
   stays on disk. A second run should pass without edits.
3. Under **UI & Accessibility Bug Patcher**, run the audit. The v2 email loses its
   label association, the purchase button has 2.08:1 contrast and a 420px minimum
   width causes horizontal scrolling. Inspect the source diff and download it.
   Chromium renders a patched copy in memory, repeats the checks and completes
   checkout. The demo file on disk stays unchanged for repeatable runs.
4. Under **Ready-to-Merge GitHub PR Report**, select **Export PR Fix Summary** to
   download `PR_SUMMARY.md` with both patches, timings, attempts and pytest logs.
   Export before switching targets or rerunning to retain the original diff.
   Review the changes before merging. The app does not publish a PR.
5. To apply the downloaded UI patch from the project root, run
   `git apply --check ui-fix.diff` followed by `git apply ui-fix.diff`.
   Keep the healed test when you apply it. Reset only restores the test.

Open `demo_app/index.html` directly to try the switch. Pytest opens an independent
page. To run just the checkout on v2 in a POSIX shell use
`QA_APP_VERSION=v2 pytest tests/test_checkout.py`. On PowerShell set
`$env:QA_APP_VERSION="v2"` before pytest and use `Remove-Item Env:QA_APP_VERSION` afterward.

## Architecture

```mermaid
flowchart TD
    A[Streamlit target selector] --> D[Demo v1 or v2]
    A --> U[Custom public URL]
    D --> T[pytest and Playwright]
    T -->|Failure| H[Traceback and interactive DOM]
    H --> L[Local rules or OpenAI locator selection]
    L --> P[Back up test and write QA patch]
    P --> V[Verify on v2]
    V -->|Retry within three attempts| H
    V -->|Exhausted| R[Restore backup]
    R --> S[PR_SUMMARY.md]
    V -->|Pass| S
    T -->|Pass| S
    D --> B[Chromium at 375px and BeautifulSoup]
    U --> B
    B --> F[Label, contrast and overflow findings]
    F -->|Demo| C[Source diff and in-memory checkout verification]
    F -->|Live URL| E[Suggested rendered markup diff]
    C --> S
    E --> S
```

## Scope and privacy

- The test healer targets this checkout's one email and one button. Blank-key mode
  runs local rules. A key sends test code, traceback excerpts and interactive markup
  to OpenAI gpt-4o-mini. Only DOM-derived locator choices are accepted. The backup
  is `tests/test_checkout.py.bak`. Dashboard sessions share the file. Use trusted
  tests and a local dashboard.
- Locator resilience is a heuristic average over fill and click actions. Direct
  selectors score 0, placeholders 75 and roles or labels 100. It does not predict
  pass probability.
- **Custom Live URL Audit** accepts a trusted public HTTP(S) page. Enter its URL
  and use the second tab. The browser loads the page, including its scripts.
  Request filtering can affect rendering. Only use sites you may inspect. Run
  in an isolated environment with restricted network access for untrusted content.
  No checkout test or remote edits occur. The diff shows suggested opening tags
  from rendered elements. Adapt it to the actual templates and stylesheets,
  confirm generated labels and retest. Review URLs and logs before sharing.
- Checks cover visible form controls, simple solid RGB button contrast (4.5:1,
  or 3:1 for large text) and possible overflow at 375 CSS pixels. WCAG references
  guide review. This is a quick screen, not a conformance assessment. Complex
  backgrounds, opacity, nested frames, shadow DOM and delayed content may be missed.
  The 375px check does not establish reflow at 320px.
