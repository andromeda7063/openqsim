"""Control-first placement through the real palette and canvas mouse events."""

import pytest
from libqsim.application.operations import resize
from libqsim.application.session import EditorSession
from libqsim.domain.models import GateType
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from qsim_gui.dialogs import StubUserInterface
from qsim_gui.state import SessionAdapter
from qsim_gui.widgets.circuit_canvas import CircuitCanvas
from qsim_gui.widgets.gate_palette import GatePalette


@pytest.fixture
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.mark.parametrize("gate,wires", [(GateType.CNOT, (4, 0)), (GateType.Toffoli, (4, 0, 2))])
def test_palette_control_first_placement(qapp, gate, wires):
    session = EditorSession()
    session.apply(resize(session.circuit, 5))
    initial = session.circuit
    adapter = SessionAdapter(session)
    canvas = CircuitCanvas(adapter, ui=StubUserInterface())
    palette = GatePalette()
    palette.gate_selected.connect(canvas.begin_gate_placement)
    button = next(button for button in palette._buttons if button.gate_type == gate)
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    for index, wire in enumerate(wires):
        x, y = canvas.grid_geometry.cell_center(wire, 1)
        QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=QPoint(int(x), int(y)))
        if index < len(wires) - 1:
            assert session.circuit == initial
    placement = session.circuit.placements[0]
    assert placement.controls == tuple(sorted(wires[:-1]))
    assert placement.targets == (wires[-1],)
    assert session.undo()
    assert session.circuit == initial
    assert session.redo()
    canvas.close()
    palette.close()


def test_cancel_partial_gate_has_no_mutation(qapp):
    session = EditorSession()
    canvas = CircuitCanvas(SessionAdapter(session), ui=StubUserInterface())
    canvas.begin_gate_placement(GateType.CNOT)
    x, y = canvas.grid_geometry.cell_center(0, 0)
    QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=QPoint(int(x), int(y)))
    QTest.keyClick(canvas, Qt.Key.Key_Escape)
    assert session.circuit.placements == ()
    assert not session.can_undo
    canvas.close()


def test_invalid_picks_can_be_corrected_without_history(qapp):
    session = EditorSession()
    ui = StubUserInterface()
    canvas = CircuitCanvas(SessionAdapter(session), ui=ui)
    canvas.begin_gate_placement(GateType.CNOT)

    def click(wire, column):
        x, y = canvas.grid_geometry.cell_center(wire, column)
        QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=QPoint(int(x), int(y)))

    click(0, 0)
    click(0, 0)  # Cannot reuse a control as the target.
    click(1, 1)  # Gate operands must share a column.
    assert not session.can_undo
    assert session.circuit.placements == ()
    click(1, 0)
    assert len(session.circuit.placements) == 1
    assert session.undo()
    assert not session.can_undo
    canvas.close()


def test_failed_measurement_validation_keeps_pending_gate(qapp):
    from libqsim.application.operations import place_gate

    session = EditorSession()
    session.apply(place_gate(session.circuit, GateType.Measurement, 1, 0))
    initial = session.circuit
    canvas = CircuitCanvas(SessionAdapter(session), ui=StubUserInterface())
    canvas.begin_gate_placement(GateType.CNOT)
    for wire in (0, 1):
        x, y = canvas.grid_geometry.cell_center(wire, 1)
        QTest.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=QPoint(int(x), int(y)))
    assert session.circuit == initial
    assert canvas._pending_gate == GateType.CNOT
    QTest.keyClick(canvas, Qt.Key.Key_Escape)
    assert session.undo()
    assert not session.can_undo
    canvas.close()
