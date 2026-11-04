"""Tests for the v1.1 embedded OpenQASM editor integration."""

import os
from collections.abc import Generator

import pytest
from libqsim.application.operations import place_gate
from libqsim.application.session import EditorSession
from libqsim.domain.models import GateType
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QApplication
from qsim_gui.state import SessionAdapter
from qsim_gui.theme import Theme, apply_theme
from qsim_gui.widgets.qasm_panel import QasmPanel


@pytest.fixture
def qapp() -> Generator[QApplication]:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app  # type: ignore[misc]


@pytest.mark.req("FR-7.8")
def test_qasm_panel_shows_export_and_tracks_circuit_changes(qapp: QApplication) -> None:
    adapter = SessionAdapter(EditorSession())
    panel = QasmPanel(adapter, lambda _source: True)
    assert panel.editor.toPlainText().startswith('OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[2];')

    result = place_gate(adapter.circuit, GateType.H, qubit=1, column=0)
    adapter.apply(result)
    assert "h q[1];" in panel.editor.toPlainText()
    assert panel.apply_button.isEnabled()


@pytest.mark.req("FR-7.8", "FR-6.11")
def test_qasm_panel_reports_invalid_syntax_and_unsupported_subset(qapp: QApplication) -> None:
    apply_theme(qapp, Theme.DARK)
    panel = QasmPanel(SessionAdapter(EditorSession()), lambda _source: True)

    panel.editor.setPlainText('OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[2]\nh q[0];\n')
    assert "Syntax error" in panel.status.text()
    assert not panel.apply_button.isEnabled()
    assert "QPushButton#apply_qasm_button:disabled" in qapp.styleSheet()

    panel.editor.setPlainText('OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[2];\nsdg q[0];\n')
    assert "unsupported or invalid" in panel.status.text()
    assert not panel.apply_button.isEnabled()


@pytest.mark.req("FR-7.8", "FR-6.1", "FR-6.2", "FR-6.14")
def test_qasm_panel_matches_importer_whitespace_and_case_rules(qapp: QApplication) -> None:
    panel = QasmPanel(SessionAdapter(EditorSession()), lambda _source: True)
    whitespace_program = 'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q [ 2 ];\nh q [ 0 ];\n'
    panel.editor.setPlainText(whitespace_program)
    assert panel.apply_button.isEnabled()

    panel.editor.setPlainText(whitespace_program.replace("h q", "H q"))
    assert not panel.apply_button.isEnabled()
    assert "valid" not in panel.status.text().lower()


@pytest.mark.req("FR-7.8")
def test_qasm_panel_applies_valid_program_only_on_button_click(qapp: QApplication) -> None:
    applied: list[str] = []
    panel = QasmPanel(
        SessionAdapter(EditorSession()), lambda source: applied.append(source) or True
    )
    source = 'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[1];\nx q[0];\n'
    panel.editor.setPlainText(source)

    assert panel.apply_button.isEnabled()
    assert applied == []
    panel.apply_button.click()
    assert applied == [source]


@pytest.mark.req("FR-7.8")
def test_qasm_panel_highlights_qasm_tokens(qapp: QApplication) -> None:
    panel = QasmPanel(SessionAdapter(EditorSession()), lambda _source: True)
    panel.editor.setPlainText('OPENQASM 2.0;\ninclude "qelib1.inc"; // header\nh q[0];')

    block = panel.editor.document().firstBlock()
    formats = block.layout().formats()
    highlighted = {
        block.text()[item.start : item.start + item.length]: item.format.foreground().color().name()
        for item in formats
    }
    assert highlighted["OPENQASM"] == "#c792ea"
    include_block = block.next()
    include_formats = include_block.layout().formats()
    assert any(
        include_block.text()[item.start : item.start + item.length] == '"qelib1.inc"'
        and item.format.foreground().color().name() == "#c3e88d"
        for item in include_formats
    )
    assert any(
        include_block.text()[item.start : item.start + item.length] == "// header"
        and item.format.foreground().color().name() == "#697098"
        for item in include_formats
    )

    gate_block = include_block.next()
    gate_formats = gate_block.layout().formats()
    assert any(
        gate_block.text()[item.start : item.start + item.length] == "h"
        and item.format.foreground().color().name() == "#82aaff"
        for item in gate_formats
    )


@pytest.mark.req("FR-7.8")
@pytest.mark.parametrize("action", ["run", "save", "save_as", "snapshot"])
def test_status_only_session_updates_preserve_qasm_draft_and_editor_history(
    qapp: QApplication, tmp_path, action: str
) -> None:
    adapter = SessionAdapter(EditorSession())
    adapter.apply(place_gate(adapter.circuit, GateType.H, qubit=0, column=0))
    adapter.apply(place_gate(adapter.circuit, GateType.X, qubit=1, column=1))
    panel = QasmPanel(adapter, lambda _source: True)
    panel.editor.insertPlainText("// unapplied draft\n")
    draft = panel.editor.toPlainText()
    cursor = QTextCursor(panel.editor.textCursor())
    cursor.setPosition(8)
    panel.editor.setTextCursor(cursor)
    cursor_position = panel.editor.textCursor().position()

    if action == "run":
        adapter.run()
    elif action == "save":
        path = tmp_path / f"{action}.qcs"
        assert adapter.session.save_as(path).ok
        outcome = adapter.session.save()
        assert outcome.ok
    elif action == "save_as":
        path = tmp_path / f"{action}.qcs"
        outcome = adapter.session.save_as(path)
        assert outcome.ok
    else:
        adapter.run(step_mode=True)
        assert adapter.select_step(len(adapter.simulation_trace) - 1)
        assert adapter.select_step(0)

    assert panel.editor.toPlainText() == draft
    assert panel.editor.textCursor().position() == cursor_position
    panel.editor.undo()
    assert "// unapplied draft" not in panel.editor.toPlainText()


@pytest.mark.req("FR-7.8")
def test_qasm_draft_survives_same_circuit_notification_and_resets_on_circuit_change(
    qapp: QApplication,
) -> None:
    adapter = SessionAdapter(EditorSession())
    panel = QasmPanel(adapter, lambda _source: True)
    panel.editor.insertPlainText("// draft\n")
    draft = panel.editor.toPlainText()

    adapter.session.mark_saved()
    assert panel.editor.toPlainText() == draft

    adapter.apply(place_gate(adapter.circuit, GateType.H, qubit=1, column=0))
    assert "// draft" not in panel.editor.toPlainText()
    assert "h q[1];" in panel.editor.toPlainText()
