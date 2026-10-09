# libqsim

Core quantum simulation library and headless editor application layer for OpenQSim.

## Public API Overview

- **Domain Model**:
  - `Circuit(num_qubits, placements)`: Immutable circuit model.
  - `GatePlacement(gate_type, targets, controls, column)`: Immutable gate placement.
  - `GateType`: Supported gate types (`H`, `X`, `Y`, `Z`, `S`, `T`, `CNOT`, `Toffoli`, `Measurement`).
  - `validate(circuit)`: Validates circuits against domain rules.

- **Application Session**:
  - `EditorSession`: Manages circuit lifecycle, undo/redo history, save status, and simulation.
  - `SaveStatus` (`CLEAN`, `DIRTY`), `SimulationStatus` (`NONE`, `CURRENT`, `STALE`).
  - `place_gate`, `move_gates`, `delete_gates`, `clear`, `copy_gates`, `paste`, `change_target`, `resize`.
  - `run_guarded`: Executes lifecycle actions with clean/dirty prompt guards.

- **Simulation**:
  - `simulate(circuit)`: Exact noiseless statevector simulation via Qiskit Aer.
  - `SimulationResult`: Holds statevector, probabilities, and reduced Bloch vectors.
  - `simulate_trace(circuit)` / `simulate_with_trace(circuit)`: Produce an
    initial-state snapshot and one display snapshot after each occupied column.
    These functions are available from `libqsim.simulation`, not the top-level
    `libqsim` namespace.

- **Persistence (QCS)**:
  - `dumps(circuit)` / `loads(text)`: Canonical `.qcs` JSON serializer and strict parser.
  - `write(path, circuit)` / `read(path)`: Atomic file read and write operations.

- **Interoperability (OpenQASM 2.0)**:
  - `import_text(text)`: Imports supported OpenQASM 2.0 subset into a Circuit.
  - `export_text(circuit)`: Exports a Circuit to canonical OpenQASM 2.0.

## Session Trace Contract

`EditorSession.run(step_mode=False)` validates and simulates synchronously. On
success, `simulation_result` contains the final full result and
`simulation_trace` contains an immutable tuple of `SimulationSnapshot` display
records (`SimulationSnapshot` is defined in `libqsim.simulation.results`). Each
snapshot has `num_qubits`, `column` (`None` for the initial state),
`probabilities`, `bloch_vectors`, and `basis_labels`. The arrays are read-only.
The trace contains one initial record followed by one record for each occupied
circuit column; empty columns add no records.

With `step_mode=True`, the session selects the initial record and sets
`step_navigation_active`; otherwise it selects the final record. Read
`selected_step` and `selected_snapshot`, then call `select_step(index)` to
browse retained records. It returns `False` for an invalid or already-selected
index and does not simulate. Browsing leaves Simulation status unchanged.
Circuit edits and undo/redo mark retained results stale while preserving the
trace and selected step. A successful Run replaces the trace; a failed run
preserves all retained simulation state. Simulation results and traces are
in-memory only and are never written to `.qcs` files.

## Quick Example

```python
import libqsim

session = libqsim.EditorSession()
session.apply(libqsim.place_gate(session.circuit, libqsim.GateType.H, 0, 0))
session.apply(libqsim.place_gate(session.circuit, libqsim.GateType.CNOT, 0, 1))

outcome = session.run()
if outcome.ok and session.simulation_result is not None:
    print("Probabilities:", session.simulation_result.probabilities)
    print("Bloch vectors:", session.simulation_result.bloch_vectors)
```
