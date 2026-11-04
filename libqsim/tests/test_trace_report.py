"""Regression tests for requirements traceability collection."""

import importlib.util
from pathlib import Path

import pytest

TRACE_REPORT_PATH = Path(__file__).resolve().parents[2] / "tools" / "trace_report.py"
TRACE_REPORT_SPEC = importlib.util.spec_from_file_location("trace_report", TRACE_REPORT_PATH)
assert TRACE_REPORT_SPEC is not None and TRACE_REPORT_SPEC.loader is not None
trace_report = importlib.util.module_from_spec(TRACE_REPORT_SPEC)
TRACE_REPORT_SPEC.loader.exec_module(trace_report)


def test_parse_requirements_keeps_unassigned_priorities(tmp_path: Path) -> None:
    requirements_file = tmp_path / "requirements.md"
    requirements_file.write_text(
        """# Requirements

## Definitions

  FR-7.6                  A requirement whose priority is awaiting a decision.

  FR-7.7                  A prioritized requirement. High

**LC-1.** A lifecycle requirement.

## 19. Traceability
  FR-7.6 is listed here too, but this is not a definition.
""",
        encoding="utf-8",
    )

    requirements = trace_report.parse_requirements(requirements_file)

    assert requirements["FR-7.6"]["priority"] == "Unassigned"
    assert "awaiting a decision" in requirements["FR-7.6"]["description"]
    assert requirements["FR-7.7"]["priority"] == "High"
    assert requirements["LC-1"]["type"] == "LC"


def test_parse_project_requirements_keeps_first_definition() -> None:
    requirements_path = Path(__file__).resolve().parents[2] / "docs" / "requirements.md"

    requirements = trace_report.parse_requirements(requirements_path)

    assert requirements["FR-1.55"]["priority"] == "High"
    assert requirements["FR-1.56"]["priority"] == "Medium"
    assert requirements["FR-7.6"]["priority"] == "Unassigned"


def test_parse_requirements_rejects_unrecognized_definition_id(tmp_path: Path) -> None:
    requirements_file = tmp_path / "requirements.md"
    requirements_file.write_text(
        "  FR-invalid    A malformed requirement ID. High\n", encoding="utf-8"
    )

    with pytest.raises(ValueError, match="FR-invalid"):
        trace_report.parse_requirements(requirements_file)


def test_collect_test_markers_fails_on_collection_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_collection(*args: object, **kwargs: object) -> pytest.ExitCode:
        return pytest.ExitCode.INTERRUPTED

    monkeypatch.setattr(trace_report.pytest, "main", fail_collection)

    with pytest.raises(RuntimeError, match="Pytest collection failed"):
        trace_report.collect_test_markers(["tests"])
