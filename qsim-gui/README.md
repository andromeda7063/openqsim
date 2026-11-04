# qsim-gui

PySide6 desktop interface for OpenQSim. The GUI provides circuit editing,
selection and clipboard commands, session controls, an editable OpenQASM panel,
and visualisation of simulation results. Circuit rules and lifecycle state are
owned by the headless `libqsim` package; this package adapts them to Qt.

Each open circuit has its own editor tab, including its save state, simulation
result, and undo/redo history. Dirty tabs are bold with a dot, stale-result tabs
are yellow, and closing a dirty tab offers Save, Don't Save, or Cancel.

## Launch

From the repository root with the project environment installed:

```fish
uv sync
uv run python -m qsim_gui.app
```

## Main interface

- The left palette places H, X, Y, Z, S, T, CNOT, Toffoli, and Measurement.
- The canvas uses discrete qubit/column cells. It can reveal up to 50 columns;
  hold a drag or marquee at a viewport edge to scroll or reveal more content.
- The OpenQASM 2.0 panel shows the circuit as editable text. Syntax and
  supported-subset checks update while editing; **Apply to Circuit** is
  available only for valid supported programs and applies to the selected tab.
- Run displays the final simulation snapshot. Step Run displays the initial
  snapshot and enables Previous / Next navigation through the initial state and
  states after occupied columns.
- Bloch spheres and the computational-basis histogram show the selected
  snapshot. Results remain in memory and are not included in `.qcs` files.
- Built-in examples are available from the Examples menu. Dark and Dark Purple
  appearance themes are selectable in Edit > Preferences; Dark Purple is the
  default.

## Development checks

Run GUI tests headlessly from the repository root:

```fish
QT_QPA_PLATFORM=offscreen uv run pytest qsim-gui/tests
```

The reference platform for release acceptance is CachyOS under Hyprland in a
native Wayland session at 1920x1080. Offscreen tests do not replace that manual
platform check.
