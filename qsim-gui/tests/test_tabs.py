"""Regression tests for independent editor documents in the tabbed window."""

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from libqsim.application.guarded import UserChoice
from libqsim.application.operations import place_gate
from libqsim.application.session import EditorSession, SaveStatus, SimulationStatus
from libqsim.domain.models import GateType
from libqsim.examples import list_examples
from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QToolButton
from qsim_gui.dialogs import StubUserInterface
from qsim_gui.main_window import MainWindow
from qsim_gui.state import SessionAdapter


@pytest.fixture
def qapp() -> Generator[QApplication]:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app  # type: ignore[misc]


def adapter_at(window: MainWindow, index: int) -> SessionAdapter:
    page = window.tabs.widget(index)
    return window._contexts[page].adapter


def close_button(window: MainWindow, index: int) -> QToolButton:
    button = window.tabs.tabBar().tabButton(index, window.tabs.tabBar().ButtonPosition.RightSide)
    assert isinstance(button, QToolButton)
    return button


@pytest.mark.req(
    "FR-1.15", "FR-5.1", "FR-5.4", "FR-5.24", "FR-6.11", "LC-6", "LC-9", "LC-10", "LC-18"
)
def test_new_open_import_and_examples_append_without_replacing_sessions(
    qapp: QApplication, tmp_path: Path
) -> None:
    session = EditorSession()
    original = SessionAdapter(session)
    ui = StubUserInterface()
    window = MainWindow(adapter=original, ui=ui)
    original.apply(place_gate(original.circuit, GateType.H, 0, 0))
    original.run()

    assert window.commands.handle_new()
    assert window.tabs.count() == 2
    assert window.adapter is not original
    assert original.save_status is SaveStatus.DIRTY
    assert original.simulation_status is SimulationStatus.CURRENT
    assert original.circuit.placements[0].gate_type is GateType.H
    assert not ui.save_prompts

    # Opening the same canonical path twice focuses its existing tab.
    opened = EditorSession()
    opened.apply(place_gate(opened.circuit, GateType.X, 1, 2))
    path = tmp_path / "opened.qcs"
    opened.save_as(path)
    assert window.open_document(path)
    assert window.tabs.count() == 3
    opened_index = window.tabs.currentIndex()
    assert window.adapter.file_path == path
    assert window.open_document(path.parent / "." / path.name)
    assert window.tabs.count() == 3
    assert window.tabs.currentIndex() == opened_index

    qasm = tmp_path / "import.qasm"
    qasm.write_text('OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[2];\nx q[0];\n', encoding="utf-8")
    assert window.import_document(qasm)
    assert window.tabs.count() == 4
    imported = window.adapter
    assert imported.file_path is None and imported.baseline is None
    assert imported.save_status is SaveStatus.DIRTY
    assert imported.circuit.placements[0].gate_type is GateType.X
    assert window.commands.handle_load_example(list_examples()[0])
    assert window.tabs.count() == 5
    assert window.adapter is not imported
    assert not ui.save_prompts


@pytest.mark.req("FR-5.12", "LC-17")
def test_save_as_cannot_overwrite_another_open_document(qapp: QApplication, tmp_path: Path) -> None:
    ui = StubUserInterface()
    window = MainWindow(adapter=SessionAdapter(EditorSession()), ui=ui)
    target = tmp_path / "same.qcs"
    assert window.commands.handle_save_as(target)
    first = window.adapter
    window.new_document()
    window.adapter.apply(place_gate(window.adapter.circuit, GateType.H, 0, 0))

    assert not window.commands.handle_save_as(target)
    assert window.adapter.file_path is None
    assert first.file_path == target
    assert len(ui.errors) == 1


@pytest.mark.req("FR-3.8", "FR-5.11", "FR-5.14")
def test_tabs_isolate_history_simulation_selection_and_qasm_draft(qapp: QApplication) -> None:
    first = SessionAdapter(EditorSession())
    window = MainWindow(adapter=first, ui=StubUserInterface())
    first.apply(place_gate(first.circuit, GateType.H, 0, 0))
    assert first.run().ok
    first_context = window._contexts[window.tabs.widget(0)]
    first_gate = first.circuit.placements[0]
    first_context.canvas.selection_controller.set_selection({first_gate})
    first_context.qasm_panel.editor.setPlainText("draft for the first document")

    window.new_document()
    second = window.adapter
    second.apply(place_gate(second.circuit, GateType.X, 1, 3))
    assert second.run(step_mode=True).ok
    second_context = window._contexts[window.tabs.currentWidget()]
    second_context.canvas.selection_controller.set_selection({second.circuit.placements[0]})
    second_context.qasm_panel.editor.setPlainText("draft for the second document")

    window.tabs.setCurrentIndex(0)
    assert window.adapter is first
    assert first.circuit.placements == (first_gate,)
    assert first.can_undo and first.simulation_status is SimulationStatus.CURRENT
    assert first_context.canvas.selection_controller.selection == frozenset({first_gate})
    assert first_context.qasm_panel.editor.toPlainText() == "draft for the first document"

    window.tabs.setCurrentIndex(1)
    assert window.adapter is second
    assert second.circuit.placements[0].gate_type is GateType.X
    assert second.can_undo and second.simulation_status is SimulationStatus.CURRENT
    assert second_context.canvas.selection_controller.selection == frozenset(
        second.circuit.placements
    )
    assert second_context.qasm_panel.editor.toPlainText() == "draft for the second document"


@pytest.mark.req("FR-3.8", "FR-5.11", "FR-5.12")
def test_close_middle_tab_then_remaining_tabs_remain_mutable_and_refresh_status(
    qapp: QApplication, tmp_path: Path
) -> None:
    window = MainWindow(adapter=SessionAdapter(EditorSession()), ui=StubUserInterface())
    first = window.adapter
    first.apply(place_gate(first.circuit, GateType.H, 0, 0))
    window.new_document()
    middle_page = window.tabs.widget(1)
    window.new_document()
    last = window.adapter
    last.apply(place_gate(last.circuit, GateType.X, 1, 1))
    assert window.tabs.count() == 3

    # A clean middle tab closes without prompting and the later tab stays active.
    assert window.close_tab(1)
    assert window.tabs.count() == 2
    assert window.adapter is last
    assert middle_page not in window._contexts
    assert window.tabs.widget(0) in window._contexts
    assert window.tabs.widget(1) in window._contexts

    # Mutating a surviving tab updates only its own save and simulation indicators.
    assert first.save_status is SaveStatus.DIRTY
    assert last.save_status is SaveStatus.DIRTY
    assert window.close_tab(0) is False  # first is dirty; default choice is Save with no path
    # Explicitly keep the first tab by cancelling, then continue with the current last tab.
    window.ui.save_prompt_response = UserChoice.CANCEL
    assert window.close_tab(0) is False
    window.tabs.setCurrentIndex(1)
    last.run()
    last.apply(place_gate(last.circuit, GateType.Y, 0, 2))
    index = window.tabs.currentIndex()
    assert window.tabs.tabBar().tabData(index) is True
    assert close_button(window, index).text() == "●"
    assert last.simulation_status is SimulationStatus.STALE
    assert window.tabs.tabBar().tabTextColor(index).name() == "#f4c66a"

    # Saving clears the dirty marker without clearing the stale result marker.
    assert window.commands.handle_save_as(tmp_path / "last.qcs")
    assert last.save_status is SaveStatus.CLEAN
    assert window.tabs.tabBar().tabData(index) is False
    assert close_button(window, index).text() == "×"
    assert window.tabs.tabBar().tabTextColor(index).name() == "#f4c66a"

    # A fresh simulation makes that same tab white again.
    window.commands.action_run.trigger()
    assert last.simulation_status is SimulationStatus.CURRENT
    assert window.tabs.tabBar().tabTextColor(index).name() == "#ffffff"


@pytest.mark.req("FR-5.11", "LC-12", "LC-13", "LC-14", "LC-15")
def test_close_tab_cancel_dont_save_save_and_failed_save(
    qapp: QApplication, tmp_path: Path
) -> None:
    ui = StubUserInterface()
    window = MainWindow(adapter=SessionAdapter(EditorSession()), ui=ui)
    first = window.adapter
    first.apply(place_gate(first.circuit, GateType.H, 0, 0))

    ui.save_prompt_choices = [UserChoice.CANCEL]
    assert not window.close_tab(0)
    assert window.tabs.count() == 1 and window.adapter is first

    ui.save_prompt_choices = [UserChoice.SAVE]
    ui.save_file_result = None
    assert not window.close_tab(0)
    assert window.tabs.count() == 1 and first.save_status is SaveStatus.DIRTY

    ui.save_prompt_choices = [UserChoice.SAVE]
    ui.save_file_result = tmp_path
    assert not window.close_tab(0)
    assert window.tabs.count() == 1 and first.save_status is SaveStatus.DIRTY

    ui.save_prompt_choices = [UserChoice.SAVE]
    ui.save_file_result = tmp_path / "closed.qcs"
    assert window.close_tab(0)
    # Closing the final document creates a fresh blank editor tab.
    assert window.tabs.count() == 1
    assert window.adapter is not first
    assert first.save_status is SaveStatus.CLEAN

    second = window.adapter
    second.apply(place_gate(second.circuit, GateType.X, 0, 0))
    ui.save_prompt_choices = [UserChoice.DONT_SAVE]
    assert window.close_tab(0)
    assert window.tabs.count() == 1 and window.adapter is not second


@pytest.mark.req("FR-5.11", "LC-12", "LC-13", "LC-14", "LC-15")
def test_exit_cancel_or_save_failure_keeps_every_open_tab(
    qapp: QApplication, tmp_path: Path
) -> None:
    ui = StubUserInterface()
    window = MainWindow(adapter=SessionAdapter(EditorSession()), ui=ui)
    first = window.adapter
    first.apply(place_gate(first.circuit, GateType.H, 0, 0))
    window.new_document()
    second = window.adapter
    second.apply(place_gate(second.circuit, GateType.X, 0, 0))

    ui.save_prompt_choices = [UserChoice.DONT_SAVE, UserChoice.CANCEL]
    cancel = QCloseEvent()
    window.closeEvent(cancel)
    assert not cancel.isAccepted()
    assert window.tabs.count() == 2
    assert first.save_status is SaveStatus.DIRTY and second.save_status is SaveStatus.DIRTY

    ui.save_prompt_choices = [UserChoice.SAVE]
    ui.save_file_result = None
    failed_save = QCloseEvent()
    window.closeEvent(failed_save)
    assert not failed_save.isAccepted()
    assert window.tabs.count() == 2
    assert first.save_status is SaveStatus.DIRTY and second.save_status is SaveStatus.DIRTY


@pytest.mark.req("FR-1.47", "FR-1.48", "FR-5.1", "FR-5.2")
def test_shortcuts_and_clipboard_are_shared_across_tabs(qapp: QApplication) -> None:
    window = MainWindow(adapter=SessionAdapter(EditorSession()), ui=StubUserInterface())
    first = window.adapter
    first.apply(place_gate(first.circuit, GateType.H, 0, 1))
    first_context = window._contexts[window.tabs.currentWidget()]
    gate = first.circuit.placements[0]
    first_context.canvas.selection_controller.set_selection({gate})
    assert (
        window.commands.action_copy.shortcut().matches(QKeySequence("Ctrl+C"))
        == QKeySequence.SequenceMatch.ExactMatch
    )
    window.show()
    qapp.processEvents()
    first_context.canvas.setFocus()
    QTest.keyClick(first_context.canvas, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    assert window.commands.clipboard is not None

    QTest.keyClick(first_context.canvas, Qt.Key.Key_N, Qt.KeyboardModifier.ControlModifier)
    qapp.processEvents()
    assert window.tabs.count() == 2
    second = window.adapter
    second_context = window._contexts[window.tabs.currentWidget()]
    second_context.canvas.selection_controller.click_empty((1, 4))
    assert (
        window.commands.action_paste.shortcut().matches(QKeySequence("Ctrl+V"))
        == QKeySequence.SequenceMatch.ExactMatch
    )
    second_context.canvas.setFocus()
    QTest.keyClick(second_context.canvas, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
    assert len(second.circuit.placements) == 1
    pasted = second.circuit.placements[0]
    assert pasted.gate_type is GateType.H and pasted.targets == (1,) and pasted.column == 4
    assert first.circuit.placements == (gate,)
