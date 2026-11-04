"""Explicit controlled-gate placement and interoperability regression checks."""

import numpy as np
import pytest
from libqsim.application.operations import move_gates, place_controlled_gate, place_gate
from libqsim.application.session import EditorSession
from libqsim.domain.gates import GateType
from libqsim.domain.models import Circuit
from libqsim.persistence.qcs import dumps, loads
from libqsim.qasm.exporter import export_text
from libqsim.qasm.importer import import_text
from libqsim.simulation.engine import simulate


@pytest.mark.req("FR-2.8", "FR-5.3", "FR-6.6", "FR-6.9")
@pytest.mark.parametrize(
    "gate,controls,target", [(GateType.CNOT, (3,), 0), (GateType.Toffoli, (0, 4), 2)]
)
def test_explicit_gate_roundtrips_and_simulates(
    gate: GateType, controls: tuple[int, ...], target: int
) -> None:
    circuit = Circuit(5)
    for column, control in enumerate(controls):
        circuit = place_gate(circuit, GateType.X, control, column).circuit
    result = place_controlled_gate(circuit, gate, controls, target, len(controls))
    assert result.status == "applied"
    circuit = result.circuit
    assert loads(dumps(circuit)) == circuit
    assert import_text(export_text(circuit)) == circuit
    expected = (1 << target) + sum(1 << control for control in controls)
    probabilities = simulate(circuit).probabilities
    assert probabilities[expected] == pytest.approx(1)
    assert np.count_nonzero(probabilities > 1e-9) == 1


@pytest.mark.req("FR-1.9", "FR-1.13", "FR-2.8")
def test_explicit_gate_is_one_undoable_mutation_and_moves_atomically() -> None:
    session = EditorSession()
    # Establish a larger clean circuit without editor history.
    from libqsim.application.operations import resize

    session.apply(resize(session.circuit, 5))
    initial = session.circuit
    result = place_controlled_gate(initial, GateType.Toffoli, (0, 3), 1, 2)
    session.apply(result)
    assert session.undo()
    assert session.circuit == initial
    assert session.redo()
    moved = move_gates(session.circuit, result.touched, 1, 1)
    assert moved.status == "applied"
    placement = moved.touched[0]
    assert placement.controls == (1, 4)
    assert placement.targets == (2,)
    assert placement.column == 3


@pytest.mark.req("FR-2.8", "FR-2.4")
@pytest.mark.parametrize("controls,target", [((0,), 0), ((0, 1), 3), ((5,), 1)])
def test_invalid_explicit_gate_preserves_circuit(controls: tuple[int, ...], target: int) -> None:
    circuit = Circuit(5)
    result = place_controlled_gate(circuit, GateType.CNOT, controls, target, 0)
    assert result.status == "rejected"
    assert result.circuit is circuit
