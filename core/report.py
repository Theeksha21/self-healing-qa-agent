import ast


def score(code):
    values = []
    for node in ast.walk(ast.parse(code)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("fill", "click"):
            locator = node.func.value
            method = locator.func.attr if isinstance(locator, ast.Call) and isinstance(locator.func, ast.Attribute) else ""
            values.append({"get_by_role": 100, "get_by_label": 100, "get_by_placeholder": 75}.get(method, 0))
    return round(sum(values) / len(values)) if values else 0


def summary(target, test, audit):
    sections = ["# QA and UI regression report", f"Target · {target}"]
    if test:
        sections += ["## QA test patch",
                     f"{test['status']} · {test['mode']} · {test['attempts']} repair attempts · "
                     f"{test['execution_time']:.2f} s · resilience {score(test['before'])} → {score(test['after'])}/100",
                     " → ".join(test["events"]), "```diff\n" + (test["diff"] or "No changes") + "\n```"]
        for version, log in test["runs"]:
            sections.append(f"### pytest {version}\n\n```text\n{log}\n```")
        if test["status"] != "PASSED":
            sections.append(test["error_log"])
    else:
        sections.append("Checkout tests were not run for this target.")
    if audit:
        sections += ["## Developer HTML/CSS fix patch",
                     f"375px · {len(audit['defects'])} findings · {audit['execution_time']:.2f} s",
                     audit["verification"]]
        for d in audit["defects"]:
            sections.append(f"- WCAG {d['wcag']} · {d['element']} · {d['detail']}")
        sections.append("```diff\n" + (audit["diff"] or "No changes") + "\n```")
    else:
        sections.append("UI audit pending.")
    return "\n\n".join(sections) + "\n"
