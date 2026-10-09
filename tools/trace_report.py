#!/usr/bin/env python3
"""Requirements Traceability Report Generator.

Parses docs/requirements.md for FR, NFR, and LC requirements and correlates them
with @pytest.mark.req markers collected across all project test suites without
executing tests.

Generates docs/traceability-report.md and prints summary to stdout.
"""

from __future__ import annotations

import io
import re
import sys
from collections import defaultdict
from pathlib import Path

import pytest


class ReqMarkerCollector:
    """Pytest plugin collecting @pytest.mark.req markers during collection."""

    def __init__(self) -> None:
        self.req_to_tests: dict[str, list[str]] = defaultdict(list)
        self.collected_test_count = 0

    def pytest_collection_modifyitems(
        self, session: pytest.Session, config: pytest.Config, items: list[pytest.Item]
    ) -> None:
        self.collected_test_count = len(items)
        for item in items:
            for mark in item.iter_markers("req"):
                for arg in mark.args:
                    if isinstance(arg, str):
                        self.req_to_tests[arg].append(item.nodeid)


def parse_requirements(requirements_path: Path) -> dict[str, dict[str, str]]:
    """Parse FR, NFR, and LC definitions from requirements.md."""
    text = requirements_path.read_text(encoding="utf-8")
    requirements: dict[str, dict[str, str]] = {}

    # Parse each table entry as a block so wrapped descriptions and entries
    # without an assigned priority remain visible in the report.
    definitions_text = text.split("## 14. Data requirements", 1)[0].split("## 19. Traceability", 1)[
        0
    ]
    requirement_pattern = re.compile(
        r"^[ \t]{0,8}(FR-\d+\.\d+|NFR-\d+\.\d+)[ \t]{2,}", re.MULTILINE
    )
    requirement_id_pattern = re.compile(r"^[ \t]{0,8}((?:FR|NFR)-\S+)[ \t]{2,}", re.MULTILINE)
    matches = list(requirement_pattern.finditer(definitions_text))
    for index, match in enumerate(matches):
        req_id = match.group(1)
        if req_id in requirements:
            continue
        block_end = (
            matches[index + 1].start() if index + 1 < len(matches) else len(definitions_text)
        )
        block = definitions_text[match.end() : block_end].split("---", 1)[0]
        priority_match = re.search(r"\b(High|Medium|Low)\s*(?=\n|$)", block)
        priority = priority_match.group(1) if priority_match else "Unassigned"
        description_text = (
            block[: priority_match.start()] + block[priority_match.end() :]
            if priority_match
            else block
        )
        desc = re.sub(r"\s+", " ", description_text.strip())
        requirements[req_id] = {
            "id": req_id,
            "description": desc,
            "priority": priority,
            "type": "FR" if req_id.startswith("FR-") else "NFR",
        }

    # 2. Parse LC rules: **LC-n.** Description
    lc_pattern = re.compile(r"\*\*LC-(\d+)\.\*\*\s*(.*?)(?=\n\n|\n\*\*LC-|\Z)", re.DOTALL)
    for match in lc_pattern.finditer(text):
        lc_num = match.group(1).strip()
        req_id = f"LC-{lc_num}"
        if req_id in requirements:
            continue
        raw_desc = match.group(2).strip()
        desc = re.sub(r"\s+", " ", raw_desc)
        requirements[req_id] = {
            "id": req_id,
            "description": desc,
            "priority": "High",
            "type": "LC",
        }

    defined_ids = set(requirement_id_pattern.findall(definitions_text)) | {
        f"LC-{number}" for number in re.findall(r"\*\*LC-([^\.\s]+)\.\*\*", text)
    }
    omitted_ids = defined_ids - requirements.keys()
    if omitted_ids:
        raise ValueError(
            f"Could not parse requirement definitions: {', '.join(sorted(omitted_ids))}"
        )

    return requirements


def collect_test_markers(test_dirs: list[str]) -> tuple[dict[str, list[str]], int]:
    """Collect @pytest.mark.req markers using pytest collection hook."""
    collector = ReqMarkerCollector()
    # Suppress pytest stdout during collection
    old_stdout = sys.stdout
    old_stderr = sys.stderr
    sys.stdout = io.StringIO()
    sys.stderr = io.StringIO()
    try:
        result = pytest.main(["--collect-only", "-q", *test_dirs], plugins=[collector])
    finally:
        sys.stdout = old_stdout
        sys.stderr = old_stderr

    if result != pytest.ExitCode.OK:
        raise RuntimeError(f"Pytest collection failed with exit code {result}")
    return dict(collector.req_to_tests), collector.collected_test_count


def generate_report(
    requirements: dict[str, dict[str, str]],
    req_to_tests: dict[str, list[str]],
    test_count: int,
    output_path: Path,
) -> None:
    """Generate Markdown traceability report."""
    total_reqs = len(requirements)
    high_reqs = [r for r, d in requirements.items() if d["priority"] == "High"]
    med_reqs = [r for r, d in requirements.items() if d["priority"] == "Medium"]
    unassigned_reqs = [r for r, d in requirements.items() if d["priority"] == "Unassigned"]

    high_covered = [r for r in high_reqs if r in req_to_tests and len(req_to_tests[r]) > 0]
    med_covered = [r for r in med_reqs if r in req_to_tests and len(req_to_tests[r]) > 0]
    all_covered = [r for r in requirements if r in req_to_tests and len(req_to_tests[r]) > 0]

    high_missing = [r for r in high_reqs if r not in req_to_tests or not req_to_tests[r]]
    med_missing = [r for r in med_reqs if r not in req_to_tests or not req_to_tests[r]]

    lines: list[str] = [
        "# Requirements Traceability Report",
        "",
        "## 1. Executive Summary",
        "",
        f"- **Total Requirements Defined**: {total_reqs}",
        f"  - **High Priority (FR, NFR, LC)**: {len(high_reqs)}",
        f"  - **Medium Priority**: {len(med_reqs)}",
        f"  - **Priority Unassigned**: {len(unassigned_reqs)}",
        f"- **Total Tests Collected**: {test_count}",
        f"- **Requirements with automated test links**: {len(all_covered)} / {total_reqs} ({len(all_covered) / total_reqs * 100:.1f}%)",
        f"- **High-Priority Requirements with automated test links**: {len(high_covered)} / {len(high_reqs)} ({len(high_covered) / len(high_reqs) * 100:.1f}%)",
        f"- **Medium-Priority Requirements with automated test links**: {len(med_covered)} / {len(med_reqs)} ({len(med_covered) / len(med_reqs) * 100:.1f}%)",
        "",
        "## 2. Automated Test-Link Gaps",
        "",
        "### High-Priority Requirements with NO Automated Test Link",
        "",
    ]

    if high_missing:
        lines.append(
            f"**WARNING: {len(high_missing)} high-priority requirements have no automated test link:**"
        )
        lines.append("")
        for req_id in sorted(high_missing):
            req_info = requirements[req_id]
            lines.append(f"- **{req_id}**: {req_info['description']}")
        lines.append("")
    else:
        lines.append(
            "**None.** Every high-priority requirement has at least one marked automated test. "
            "A marker is a traceability link, not evidence that the requirement passes."
        )
        lines.append("")

    lines.append("### Medium-Priority Requirements with NO Automated Test Link")
    lines.append("")
    if med_missing:
        for req_id in sorted(med_missing):
            req_info = requirements[req_id]
            lines.append(f"- **{req_id}**: {req_info['description']}")
        lines.append("")
    else:
        lines.append(
            "**None.** Every medium-priority requirement has at least one marked automated test. "
            "A marker is a traceability link, not evidence that the requirement passes."
        )
        lines.append("")

    lines.extend(
        [
            "### Requirements without an assigned priority",
            "",
        ]
    )
    if unassigned_reqs:
        lines.append(
            "Priority is not assigned in `docs/requirements.md`; no priority has been inferred:"
        )
        lines.extend(
            f"- **{req_id}**: {requirements[req_id]['description']}"
            for req_id in sorted(unassigned_reqs)
        )
    else:
        lines.append("**None.**")
    lines.extend(
        [
            "",
            "### Manual acceptance procedures (not automated coverage)",
            "",
            (
                "The requirements traceability table identifies manual verification. "
                "These checklist entries are procedures, not evidence that they have been run:"
            ),
            "",
            "| Requirement IDs | Manual procedure |",
            "|---|---|",
            "| FR-4.17–FR-4.23, NFR-2.8 | `docs/acceptance-checklist.md`, Rotatable Bloch Views and Window Management |",
            "",
        ]
    )

    lines.extend(
        [
            "## 3. Full Traceability Matrix",
            "",
            "| Requirement ID | Priority | Description | Automated Test Count | Automated Test Links |",
            "|---|---|---|---|---|",
        ]
    )

    def sort_key(item: str) -> tuple[int, int, str]:
        # Sort by type (FR, NFR, LC), then numerical parts
        prefix, _, rest = item.partition("-")
        prio_order = {"FR": 1, "NFR": 2, "LC": 3}.get(prefix, 4)
        if "." in rest:
            maj, min_ = rest.split(".", 1)
            return (prio_order, int(maj), min_)
        if rest.isdigit():
            return (prio_order, int(rest), "")
        return (prio_order, 999, rest)

    for req_id in sorted(requirements.keys(), key=sort_key):
        req_info = requirements[req_id]
        prio = req_info["priority"]
        desc = req_info["description"]
        # Escape pipe symbols in descriptions
        clean_desc = desc.replace("|", "\\|")
        if len(clean_desc) > 80:
            clean_desc = clean_desc[:77] + "..."

        tests = req_to_tests.get(req_id, [])
        test_cnt = len(tests)
        if test_cnt == 0:
            test_str = "*None*"
        elif test_cnt <= 3:
            # Short list
            test_str = "<br>".join(f"`{t}`" for t in tests)
        else:
            test_str = f"{test_cnt} tests (e.g. `{tests[0]}`<br>`{tests[1]}`<br>`{tests[2]}` ...)"

        lines.append(f"| **{req_id}** | {prio} | {clean_desc} | {test_cnt} | {test_str} |")

    lines.append("")
    output_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    req_file = repo_root / "docs" / "requirements.md"
    output_file = repo_root / "docs" / "traceability-report.md"

    if not req_file.exists():
        print(f"Error: Requirements file not found: {req_file}", file=sys.stderr)
        return 1

    try:
        requirements = parse_requirements(req_file)
        test_dirs = ["libqsim/tests", "qsim-gui/tests", "tests/acceptance"]
        req_to_tests, test_count = collect_test_markers(test_dirs)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Error generating traceability report: {error}", file=sys.stderr)
        return 1

    generate_report(requirements, req_to_tests, test_count, output_file)

    high_reqs = [r for r, d in requirements.items() if d["priority"] == "High"]
    high_missing = [r for r in high_reqs if r not in req_to_tests or not req_to_tests[r]]

    print("==================================================")
    print("TRACEABILITY REPORT SUMMARY")
    print("==================================================")
    print(f"Total Requirements Parsed: {len(requirements)}")
    print(f"Total Tests Collected:     {test_count}")
    print(f"High-Priority Requirements: {len(high_reqs)}")
    print(f"High-Priority Missing Test Links: {len(high_missing)}")
    if high_missing:
        print(f"High-Priority Gaps: {high_missing}")
    else:
        print("High-Priority Test Links: COMPLETE")
    print(f"Traceability Report Written: {output_file}")
    print("==================================================")

    return 0 if not high_missing else 2


if __name__ == "__main__":
    sys.exit(main())
