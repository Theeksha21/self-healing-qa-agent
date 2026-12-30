from difflib import unified_diff
from pathlib import Path
from threading import Lock
from time import perf_counter

from core.healer import heal_test
from core.runner import ROOT, run_test_and_capture

TEST = ROOT / "tests/test_checkout.py"
_LOCK = Lock()


def reset_test():
    with _LOCK:
        TEST.write_bytes((ROOT / "core/checkout_v1.txt").read_bytes())


def run_and_heal(test_path=TEST, app_version="v2", api_key=None, on_status=None):
    with _LOCK:
        started = perf_counter()
        path = Path(test_path).resolve()
        original = path.read_text(encoding="utf-8")
        events, logs = [], []
        runs = []
        attempts = 0
        verified = modified = False

        def emit(status):
            events.append(status)
            if on_status:
                on_status(events.copy())

        try:
            emit("RUNNING")
            result = run_test_and_capture(path, app_version)
            runs.append((app_version, result.get("output", result["error_log"])))
            while result["status"] == "FAILED":
                logs.append(result["error_log"])
                emit("FAILED")
                if attempts == 3 or not result["dom_snapshot"]:
                    break
                attempts += 1
                emit("HEALING")
                candidate = heal_test(result["test_code"], logs[-1], result["dom_snapshot"], api_key)
                if candidate == result["test_code"]:
                    logs.append("No new locator changes available.")
                    emit("FAILED")
                    break
                if not modified:
                    path.with_suffix(".py.bak").write_bytes(path.read_bytes())
                    modified = True
                path.write_text(candidate, encoding="utf-8")
                emit("VERIFYING")
                result = run_test_and_capture(path, "v2")
                runs.append(("v2", result.get("output", result["error_log"])))
                if app_version == "v1" and result["status"] == "PASSED":
                    result = run_test_and_capture(path, "v1")
                    runs.append(("v1", result.get("output", result["error_log"])))
            verified = result["status"] == "PASSED"
            if verified:
                emit("PASSED")
        except Exception as exc:
            if api_key:
                logs.append(f"{type(exc).__name__}: repair interrupted. Check API access or retry offline.")
            else:
                logs.append(f"{type(exc).__name__}: {exc}")
            emit("FAILED")
        finally:
            if modified and not verified:
                path.write_bytes(path.with_suffix(".py.bak").read_bytes())

        after = path.read_text(encoding="utf-8")
        name = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else path.name
        diff = "".join(unified_diff(original.splitlines(True), after.splitlines(True),
                                    fromfile="a/" + name, tofile="b/" + name))
        return dict(runs=runs, status=events[-1], events=events, attempts=attempts,
                    execution_time=perf_counter() - started, error_log="\n\n".join(logs),
                    before=original, after=after, diff=diff, version=app_version)
