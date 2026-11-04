# Changelog

## v1.2

Includes all v1.1 changes below.

- Added independent circuit editor tabs with per-tab circuits, selection,
  QASM drafts, undo/redo history, simulation results, and snapshots. The shared
  clipboard supports copying gates between tabs.
- New, Open, file Import, and Examples open new tabs while preserving existing
  sessions. Opening an already-open QCS path focuses its tab.
- Dirty tabs use bold labels and a dot; stale-result tabs use yellow labels.
  Tab close and Exit offer Save, Don't Save, and Cancel for dirty sessions.
- Closing the last tab creates a clean empty two-qubit tab. Save As rejects
  paths owned by another open tab.
- Updated release requirements and supporting guides for tabs and nonadjacent
  controlled gates. Package and About versions are `1.2.0`; QCS schema version
  remains `"1.0"`.
- Stabilized GUI tests by collecting cyclic Qt objects on the test thread,
  avoiding collection on an Aer worker while the GUI thread waits for simulation.

## v1.1

Changes relative to v1.0.

### Circuit workspace

- Reworked the main window with a compact vertical gate palette, a centered
  circuit canvas, an OpenQASM 2.0 editor beside it, and Bloch and histogram
  results below it.
- Added syntax highlighting for supported OpenQASM headers, declarations,
  gates, strings, numbers, and comments in the editor.
- Added Dark and Dark Purple themes and an Edit → Preferences window. The
  selected theme is restored on launch.
- Replaced the main toolbar's text buttons with bundled Lucide icons, retaining
  action names in menus and accessible names and tooltips on the controls.
- Expanded the canvas to keep all 50 editor columns reachable as gates are
  placed, and added scrolling that follows active drag gestures and edited
  selections.
- Added palette drag ghosts, gate role previews, and candidate validity
  feedback; drops in the canvas margin are rejected.
- Preserved selection while revealing pasted gates and added coverage for
  canvas state transitions, edge scrolling, and viewport geometry.

### Circuits and simulation

- Added control-first click placement of CNOT and Toffoli on any distinct
  operand qubits, including nonadjacent wires, with live role previews and
  Escape to cancel. Intermediate crossed wires remain available to other gates.

- Added five built-in, editable example circuits. In v1.1, loading an example
  starts an unsaved session and follows the dirty-session confirmation flow;
  v1.2 opens a separate tab.
- Added simulation snapshots for the initial state and after each occupied
  circuit column, with probabilities and Bloch vectors for each snapshot.
- Separated **Run** from **Step Run**: Run displays the final result; Step Run
  starts at the initial state and shows Previous and Next snapshot controls.
- Redesigned Bloch results as independently rotatable wireframe spheres with
  numeric vector coordinates. One Reset View control restores all sphere
  orientations, and PNG export captures the displayed angles and snapshot.

### Documentation and checks

- Updated requirements, architecture, quick-start guidance, and acceptance
  checks for the v1.1 features. Preserved the v1.0 requirements at
  `docs/archive/requirements-v1.0.md`.
- Added and updated core and GUI tests for examples, trace navigation, QASM
  highlighting, preferences, and Bloch interaction.
