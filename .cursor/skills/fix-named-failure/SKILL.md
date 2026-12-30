---
name: fix-named-failure
description: Turns an unclear error in runbook-copilot into a named, human-readable failure, with tests and documentation. Use when a runbook-copilot error is generic, cryptic, or unnamed, or when asked to add a named failure such as RUNBOOK_ENCODING.
disable-model-invocation: true
---

# Fix a named failure in runbook-copilot

Follow `.cursor/rules/named-readable-failures.mdc`: don't raise a generic exception or silently suppress an error, and preserve existing exception types that callers already catch.

## 1. Reproduce the error

Trigger the unclear error locally, without API keys, and note the exception type, its message, and the line that raises it. Use a temporary directory for any bad input files.

## 2. Choose the class and name

- Reuse the module's named error class: `RetrieveError` in `retrieve.py`, `IncidentValidationError` in `incident_triage.py`, `AgentError` in `agent.py` and `app.py`.
- Reuse an existing failure name from the module docstring or the "Named failures" section of `README.md` when one fits. Otherwise add a specific `UPPER_SNAKE_CASE` name.
- Find every caller that catches the original exception. If replacing it would break one, keep that type. For example, `incident_triage.py` raises `IncidentValidationError` (a `ValueError` with `.name = "INCIDENT_INVALID"` but no name prefix in the message), and `agent.triage_incident()` wraps it as `AgentError("INCIDENT_INVALID", ...)` so the name appears once.

## 3. Raise the named failure

Catch only the specific exception and chain it. Write a plain-English message that says what failed and what the user can do. The class adds the `NAME: ` prefix. This is the pattern from `load_runbooks()` in `retrieve.py`:

```python
try:
    docs.append((f.name, f.read_text(encoding="utf-8")))
except UnicodeDecodeError as e:
    raise RetrieveError("RUNBOOK_ENCODING", f"{f.name} is not valid UTF-8. Save the file as UTF-8.") from e
```

Keep secrets out of the message. Don't skip or alter bad input, and leave unrelated behavior alone.

Check that the failure reaches the user. The command-line entry points in `retrieve.py`, `agent.py`, and `graph_agent.py` print these errors, and `app.py` shows them through `error_view()`. `agent.approval_gate()` and `app.related_sections()` hide `RetrieveError` on purpose. If showing the failure would require changing a file outside the agreed scope, ask first.

## 4. Add tests

Follow the `test_*_is_a_named_failure` tests in `test_retrieve.py`, using the style of the target module's test file. Check the error class, the name, and the key parts of the message:

```python
@pytest.mark.parametrize("filename", ["broken.txt", "broken.md"])
def test_invalid_utf8_runbook_is_a_named_failure(tmp_path, filename):
    (tmp_path / "a_valid.txt").write_text("# Disk full\nSymptom: no space left.", encoding="utf-8")
    (tmp_path / filename).write_bytes(b"\xff\xfe")
    with pytest.raises(retrieve.RetrieveError) as e:
        retrieve.load_runbooks(tmp_path)
    assert e.value.name == "RUNBOOK_ENCODING"
    assert filename in str(e.value)
    assert "Save the file as UTF-8" in str(e.value)
```

Keep existing tests that cover valid input.

## 5. Update documentation

For a new name, add it in both places:

- The "Named failures" list in the module docstring, with a short description: `RUNBOOK_ENCODING - a runbook file is not valid UTF-8`
- The module's bullet under "Named failures" in `README.md`: ``- `retrieve.py`: NO_RUNBOOKS, RUNBOOK_ENCODING, EMPTY_QUERY, BAD_SETTINGS``
- For incident validation failures, also document `incident_triage.py`: INCIDENT_INVALID

## 6. Run the tests without API keys

```bash
env -u XAI_API_KEY python -m pytest -q
```

If the project uses a `.venv`, put `.venv/bin` on `PATH` first. Also unset any other API key variables the code reads. Fix failures before finishing, then repeat the reproduction to confirm the named failure appears.

## 7. Report

List the changed files, show an example of the new message, and include the test output. Don't push, open a pull request, merge, or deploy unless the user asks.
