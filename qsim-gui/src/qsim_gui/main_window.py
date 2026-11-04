"""Main window of the OpenQSim application."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from libqsim.application.guarded import UserChoice
from libqsim.application.operations import plan_resize, resize
from libqsim.application.session import EditorSession, SaveStatus, SimulationStatus
from libqsim.examples import CircuitExample, list_examples
from PySide6.QtCore import QSettings, QSize, Qt
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QColor,
    QFont,
    QFontMetrics,
    QIcon,
    QImage,
    QPaintEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStatusBar,
    QStyle,
    QStyleOptionTab,
    QStylePainter,
    QTabBar,
    QTabWidget,
    QToolBar,
    QToolButton,
    QWidget,
)

from qsim_gui.commands import CommandActions
from qsim_gui.dialogs import QtUserInterface, UserInterface
from qsim_gui.help import HelpWindow, open_help_window
from qsim_gui.preferences import PreferencesDialog
from qsim_gui.state import SessionAdapter
from qsim_gui.theme import Theme, apply_theme
from qsim_gui.widgets.circuit_canvas import CircuitCanvas
from qsim_gui.widgets.gate_palette import GatePalette
from qsim_gui.widgets.qasm_panel import QasmPanel
from qsim_gui.widgets.results_panel import ResultsPanel


@dataclass
class DocumentContext:
    page: QWidget
    adapter: SessionAdapter
    canvas: CircuitCanvas
    results_panel: ResultsPanel
    qasm_panel: QasmPanel
    palette: GatePalette
    changed_callback: Callable[[], None] | None = None


class DocumentTabBar(QTabBar):
    """Paint dirty document labels in bold while retaining native tab styling."""

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QStylePainter(self)
        for index in range(self.count()):
            option = QStyleOptionTab()
            self.initStyleOption(option, index)
            font = QFont(self.font())
            font.setBold(bool(self.tabData(index)))
            painter.setFont(font)
            option.fontMetrics = QFontMetrics(font)
            painter.drawControl(QStyle.ControlElement.CE_TabBarTab, option)

    def tabSizeHint(self, index: int) -> QSize:
        size = super().tabSizeHint(index)
        if self.tabData(index):
            font = QFont(self.font())
            font.setBold(True)
            bold_width = QFontMetrics(font).horizontalAdvance(self.tabText(index))
            regular_width = self.fontMetrics().horizontalAdvance(self.tabText(index))
            size.setWidth(size.width() + bold_width - regular_width)
        return size


class MainWindow(QMainWindow):
    """OpenQSim application main window."""

    def __init__(
        self,
        adapter: SessionAdapter | None = None,
        ui: UserInterface | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._settings = QSettings("OpenQSim", "OpenQSim")
        self._theme = self._read_theme()
        app = QApplication.instance()
        if app is not None:
            apply_theme(app, self._theme)
        if adapter is None:
            adapter = SessionAdapter(EditorSession())
        self._adapter = adapter
        self._ui = ui if ui is not None else QtUserInterface(self)
        self._help_windows: list[HelpWindow] = []
        self._commands = CommandActions(self, self._adapter, self._ui)
        self._commands.on_export_circuit_image = self.export_circuit_image
        self._commands.on_export_bloch_image = self.export_bloch_image
        self._commands.on_export_histogram_image = self.export_histogram_image
        self._commands.on_new_document = self.new_document
        self._commands.on_open_document = self.open_document
        self._commands.on_import_document = self.import_document
        self._commands.on_example_document = self.example_document
        self._commands.can_save_path = self._can_save_path
        self._commands.enable_file_actions(True)

        self._setup_ui()
        self._contexts: dict[QWidget, DocumentContext] = {}
        self._active_context: DocumentContext | None = None
        self._adapter = adapter
        self._add_document(adapter)

    @property
    def adapter(self) -> SessionAdapter:
        return self._active.adapter

    @property
    def tabs(self) -> QTabWidget:
        return self._tabs

    @property
    def _active(self) -> DocumentContext:
        assert self._active_context is not None
        return self._active_context

    @property
    def commands(self) -> CommandActions:
        return self._commands

    @property
    def ui(self) -> UserInterface:
        return self._ui

    @property
    def canvas(self) -> CircuitCanvas:
        return self._active.canvas

    @property
    def palette(self) -> GatePalette:
        return self._active.palette

    @property
    def results_panel(self) -> ResultsPanel:
        return self._active.results_panel

    @property
    def help_windows(self) -> list[HelpWindow]:
        return self._help_windows

    def _open_help(self, doc_key: str, title: str) -> HelpWindow:
        win = open_help_window(doc_key, title, parent=self)
        self._help_windows.append(win)
        return win

    def _setup_ui(self) -> None:
        self._setup_menus()
        self._setup_toolbar()
        self._setup_central_regions()
        self._setup_status_bar()
        self.resize(1920, 1080)

    def _setup_menus(self) -> None:
        menubar = self.menuBar()

        # File menu
        file_menu = menubar.addMenu("&File")
        file_menu.addAction(self._commands.action_new)
        file_menu.addAction(self._commands.action_open)
        file_menu.addAction(self._commands.action_save)
        file_menu.addAction(self._commands.action_save_as)
        examples_menu = menubar.addMenu("&Examples")
        self.example_actions: dict[str, QAction] = {}
        for example in list_examples():
            action = QAction(f"{example.name} — {example.description}", self)
            action.setToolTip(example.description)
            action.setStatusTip(example.description)
            action.triggered.connect(
                lambda checked=False, item=example: self._commands.handle_load_example(item)
            )
            examples_menu.addAction(action)
            self.example_actions[example.name] = action
        file_menu.addSeparator()
        file_menu.addAction(self._commands.action_import_qasm)
        file_menu.addAction(self._commands.action_export_qasm)

        export_image_menu = QMenu("Export &Image", self)
        export_image_menu.addAction(self._commands.action_export_circuit_image)
        export_image_menu.addAction(self._commands.action_export_bloch_image)
        export_image_menu.addAction(self._commands.action_export_histogram_image)
        file_menu.addMenu(export_image_menu)
        self._commands.action_export_image.setMenu(export_image_menu)

        # Edit menu
        edit_menu = menubar.addMenu("&Edit")
        edit_menu.addAction(self._commands.action_undo)
        edit_menu.addAction(self._commands.action_redo)
        edit_menu.addSeparator()
        edit_menu.addAction(self._commands.action_copy)
        edit_menu.addAction(self._commands.action_paste)
        edit_menu.addAction(self._commands.action_delete)
        edit_menu.addAction(self._commands.action_select_all)
        edit_menu.addAction(self._commands.action_clear)
        edit_menu.addSeparator()
        edit_menu.addAction(self._commands.action_change_target)
        edit_menu.addSeparator()
        self.action_preferences = QAction("Preferences...", self)
        self.action_preferences.setObjectName("action_preferences")
        self.action_preferences.triggered.connect(self._open_preferences)
        edit_menu.addAction(self.action_preferences)

        # Simulate menu
        simulate_menu = menubar.addMenu("&Simulate")
        simulate_menu.addAction(self._commands.action_run)
        simulate_menu.addAction(self._commands.action_step_run)

        # Help menu
        self._help_menu: QMenu = menubar.addMenu("&Help")
        self.action_help_quick_start = QAction("Quick Start", self)
        self.action_help_quick_start.triggered.connect(
            lambda: self._open_help("quick-start", "Quick Start")
        )
        self._help_menu.addAction(self.action_help_quick_start)

        self.action_help_qcs = QAction("QCS Format", self)
        self.action_help_qcs.triggered.connect(lambda: self._open_help("qcs-format", "QCS Format"))
        self._help_menu.addAction(self.action_help_qcs)

        self.action_help_qasm = QAction("OpenQASM Support", self)
        self.action_help_qasm.triggered.connect(
            lambda: self._open_help("qasm-support", "OpenQASM Support")
        )
        self._help_menu.addAction(self.action_help_qasm)

        self._help_menu.addSeparator()

        self.action_help_about = QAction("About OpenQSim", self)
        self.action_help_about.triggered.connect(lambda: self._open_help("about", "About OpenQSim"))
        self._help_menu.addAction(self.action_help_about)

    def _setup_toolbar(self) -> None:
        toolbar = QToolBar("Main Toolbar", self)
        toolbar.setObjectName("main_toolbar")
        self.addToolBar(toolbar)

        toolbar_actions = (
            (self._commands.action_new, "file-plus"),
            (self._commands.action_open, "folder-open"),
            (self._commands.action_save, "save"),
            (self._commands.action_save_as, "file-pen"),
        )
        history_actions = (
            (self._commands.action_undo, "undo-2"),
            (self._commands.action_redo, "redo-2"),
        )
        icon_directory = Path(__file__).parent / "assets" / "icons"
        for action, icon_name in toolbar_actions:
            self._add_icon_action(toolbar, action, icon_directory / f"{icon_name}.svg")

        toolbar.addSeparator()
        for action, icon_name in history_actions:
            self._add_icon_action(toolbar, action, icon_directory / f"{icon_name}.svg")
        toolbar.addSeparator()
        self._add_icon_action(toolbar, self._commands.action_run, icon_directory / "play.svg")
        self._add_icon_action(
            toolbar, self._commands.action_step_run, icon_directory / "step-forward.svg"
        )
        toolbar.addSeparator()
        toolbar.addAction(self._commands.action_export_qasm)
        toolbar.addAction(self._commands.action_export_image)
        toolbar.addSeparator()

        toolbar.addWidget(QLabel(" Qubits: "))
        self._qubit_spin = QSpinBox(self)
        self._qubit_spin.setObjectName("qubit_spin_box")
        self._qubit_spin.setRange(1, 10)
        self._qubit_spin.setValue(self._adapter.circuit.num_qubits)
        self._qubit_spin.valueChanged.connect(self._on_qubit_count_changed)
        toolbar.addWidget(self._qubit_spin)

    @staticmethod
    def _add_icon_action(toolbar: QToolBar, action: QAction, icon_path: Path) -> None:
        action.setIcon(QIcon(str(icon_path)))
        action.setToolTip(action.text())
        toolbar.addAction(action)
        button = toolbar.widgetForAction(action)
        if button is not None:
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            button.setAccessibleName(action.text().removesuffix("..."))

    def _setup_central_regions(self) -> None:
        central_widget = QWidget(self)
        central_widget.setObjectName("central_widget")
        self.setCentralWidget(central_widget)

        layout = QHBoxLayout(central_widget)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(6)

        self._tabs = QTabWidget(central_widget)
        self._tabs.setTabBar(DocumentTabBar(self._tabs))
        self._tabs.setObjectName("editor_tabs")
        self._tabs.setTabsClosable(False)
        self._tabs.currentChanged.connect(self._activate_tab)
        self._tabs.tabBar().setObjectName("editor_tab_bar")
        self._tabs.tabBar().tabBarClicked.connect(self._activate_tab)

        layout.addWidget(self._tabs)

    def _make_document_page(self, adapter: SessionAdapter) -> DocumentContext:
        """Create isolated editor widgets for one retained session."""
        page = QWidget(self._tabs)
        page_layout = QHBoxLayout(page)
        page_layout.setContentsMargins(4, 4, 4, 4)
        page_layout.setSpacing(6)
        palette = GatePalette(parent=page)
        palette.setObjectName("palette_region")
        canvas = CircuitCanvas(
            adapter=adapter,
            ui=self._ui,
            commands=self._commands,
            parent=page,
        )
        palette.gate_selected.connect(canvas.begin_gate_placement)
        canvas.setObjectName("circuit_canvas")

        canvas_scroll = QScrollArea(page)
        canvas_scroll.setObjectName("canvas_region")
        canvas_scroll.setWidget(canvas)
        canvas_scroll.setWidgetResizable(False)

        results_panel = ResultsPanel(adapter=adapter, parent=page)
        results_panel.setObjectName("results_region")

        qasm_panel = QasmPanel(
            adapter=adapter,
            on_apply=self._commands.handle_apply_qasm,
            parent=page,
        )

        workspace = QSplitter(Qt.Orientation.Horizontal, page)
        workspace.setObjectName("workspace_splitter")
        workspace.addWidget(palette)
        workspace.addWidget(canvas_scroll)
        workspace.addWidget(qasm_panel)
        workspace.setSizes([60, 1200, 380])

        regions = QSplitter(Qt.Orientation.Vertical, page)
        regions.setObjectName("main_splitter")
        regions.addWidget(workspace)
        regions.addWidget(results_panel)
        regions.setSizes([600, 400])
        results_panel.setMinimumHeight(350)

        page_layout.addWidget(regions)
        return DocumentContext(page, adapter, canvas, results_panel, qasm_panel, palette, None)

    def _setup_status_bar(self) -> None:
        self.setStatusBar(QStatusBar(self))

    def _add_document(self, adapter: SessionAdapter, title: str | None = None) -> int:
        context = self._make_document_page(adapter)
        self._contexts[context.page] = context
        context.changed_callback = lambda page=context.page: self._refresh_page(page)
        adapter.changed.connect(context.changed_callback)
        close_button = QToolButton(self._tabs.tabBar())
        close_button.setObjectName("tab_close_button")
        close_button.setAutoRaise(True)
        close_button.setToolTip("Close tab")
        close_button.setAccessibleName(f"Close {title or self._document_title(adapter)}")
        close_button.clicked.connect(
            lambda checked=False, page=context.page: self._close_page(page)
        )
        with self._blocked_tab_changes():
            index = self._tabs.addTab(context.page, title or self._document_title(adapter))
            self._tabs.tabBar().setTabButton(index, QTabBar.ButtonPosition.RightSide, close_button)
        self._tabs.setCurrentIndex(index)
        self._activate_tab(index)
        return index

    @contextmanager
    def _blocked_tab_changes(self) -> Iterator[None]:
        previous = self._tabs.blockSignals(True)
        try:
            yield
        finally:
            self._tabs.blockSignals(previous)

    @staticmethod
    def _document_title(adapter: SessionAdapter) -> str:
        return adapter.file_path.name if adapter.file_path is not None else "Untitled"

    def _close_page(self, page: QWidget) -> bool:
        index = self._tabs.indexOf(page)
        return self.close_tab(index) if index >= 0 else False

    def close_tab(self, index: int) -> bool:
        """Close one document after resolving its unsaved changes."""
        page = self._tabs.widget(index) if 0 <= index < self._tabs.count() else None
        context = self._contexts.get(page)
        if context is None:
            return False
        if context.adapter.save_status == SaveStatus.DIRTY:
            self._tabs.setCurrentIndex(index)
            choice = self._ui.prompt_save_changes(
                "Unsaved Changes",
                f"Save changes before closing {self._document_title(context.adapter)}?",
            )
            if choice == UserChoice.CANCEL:
                return False
            if choice == UserChoice.SAVE and not self._commands.handle_save():
                return False
        with self._blocked_tab_changes():
            self._tabs.removeTab(index)
        self._contexts.pop(context.page, None)
        if context.changed_callback is not None:
            context.adapter.changed.disconnect(context.changed_callback)
        context.page.deleteLater()
        if self._tabs.count():
            self._activate_tab(self._tabs.currentIndex())
        if self._tabs.count() == 0:
            self.new_document()
        return True

    def _activate_tab(self, index: int) -> None:
        page = self._tabs.widget(index) if index >= 0 else None
        context = self._contexts.get(page)
        if context is None:
            return
        self._active_context = context
        self._adapter = context.adapter
        self._canvas = context.canvas
        self._results_panel = context.results_panel
        self._commands.set_context(context.adapter, context.canvas.selection_controller)
        self._commands.on_paste_applied = context.canvas.scroll_placements_into_view
        self._on_session_changed()
        for tab_index in range(self._tabs.count()):
            self._refresh_page(self._tabs.widget(tab_index))
        context.canvas.setFocus()

    def _refresh_page(self, page: QWidget) -> None:
        index = self._tabs.indexOf(page)
        if index >= 0:
            self._refresh_tab(index)
            if index == self._tabs.currentIndex():
                self._on_session_changed()

    def _refresh_tab(self, index: int) -> None:
        context = self._contexts.get(self._tabs.widget(index)) if index >= 0 else None
        if context is None:
            return
        dirty = context.adapter.save_status == SaveStatus.DIRTY
        stale = context.adapter.simulation_status == SimulationStatus.STALE
        current = index == self._tabs.currentIndex()
        self._tabs.tabBar().setTabTextColor(
            index, QColor("#f4c66a") if stale else QColor("#ffffff")
        )
        context.page.setProperty("dirty", dirty)
        context.page.setProperty("stale", stale)
        context.page.setProperty("current", current)
        button = self._tabs.tabBar().tabButton(index, QTabBar.ButtonPosition.RightSide)
        if isinstance(button, QToolButton):
            button.setText("●" if dirty else "×")
            button.setFont(
                QFont(button.font().family(), button.font().pointSize(), QFont.Weight.Normal)
            )
            button.setStyleSheet("color: #f4c66a;" if stale else "color: #ffffff;")
        self._tabs.tabBar().setTabData(index, dirty)
        self._tabs.setTabText(index, self._document_title(context.adapter))
        self._tabs.tabBar().setTabToolTip(
            index,
            f"Unsaved changes — {self._document_title(context.adapter)}"
            if dirty
            else self._document_title(context.adapter),
        )
        self._tabs.tabBar().update()
        self._tabs.tabBar().updateGeometry()
        self._tabs.updateGeometry()

    def new_document(self) -> bool:
        self._add_document(SessionAdapter(EditorSession()))
        return True

    def _can_save_path(self, path: Path) -> bool:
        candidate = path.expanduser().resolve()
        return all(
            context.page is self._active.page
            or context.adapter.file_path is None
            or context.adapter.file_path.resolve() != candidate
            for context in self._contexts.values()
        )

    def open_document(self, path: Path | str | None = None) -> bool:
        target = (
            Path(path)
            if path is not None
            else self._ui.choose_open_file(
                "Open Circuit", "OpenQSim Circuit (*.qcs);;All Files (*)"
            )
        )
        if target is None:
            return False
        target = target.expanduser().resolve()
        existing = next(
            (
                i
                for i in range(self._tabs.count())
                if self._contexts[self._tabs.widget(i)].adapter.file_path is not None
                and self._contexts[self._tabs.widget(i)].adapter.file_path.resolve() == target
            ),
            None,
        )
        if existing is not None:
            self._tabs.setCurrentIndex(existing)
            return True
        adapter = SessionAdapter(EditorSession())
        outcome = adapter.session.open(target)
        if not outcome.ok:
            self._ui.show_error("Open Error", outcome.message)
            return False
        self._add_document(adapter)
        return True

    def import_document(self, path: Path | str | None = None) -> bool:
        target = (
            Path(path)
            if path is not None
            else self._ui.choose_open_file("Import OpenQASM", "OpenQASM (*.qasm);;All Files (*)")
        )
        if target is None:
            return False
        adapter = SessionAdapter(EditorSession())
        outcome = adapter.session.import_qasm(target)
        if not outcome.ok:
            self._ui.show_error("Import Error", outcome.message)
            return False
        self._add_document(adapter)
        return True

    def example_document(self, example: CircuitExample) -> bool:
        session = EditorSession()
        outcome = session.load_example(example)
        if not outcome.ok:
            self._ui.show_error("Load Example Error", outcome.message)
            return False
        self._add_document(SessionAdapter(session))
        return True

    def _on_qubit_count_changed(self, n: int) -> None:
        curr_n = self._adapter.circuit.num_qubits
        if n == curr_n:
            return
        if n > curr_n:
            res = resize(self._adapter.circuit, n)
            if res.status == "applied":
                self._adapter.apply(res)
            elif res.status == "rejected":
                self._ui.show_error("Resize Error", "\n".join(res.messages))
                self._sync_qubit_spin()
        else:  # n < curr_n
            plan = plan_resize(self._adapter.circuit, n)
            if plan.needs_confirmation:
                msg = (
                    f"Decreasing the qubit count to {n} will delete "
                    f"{len(plan.affected)} affected gate(s). Proceed?"
                )
                confirmed = self._ui.confirm("Confirm Resize", msg)
                if not confirmed:
                    self._sync_qubit_spin()
                    return
                res = resize(self._adapter.circuit, n, confirmed=True)
            else:
                res = resize(self._adapter.circuit, n)
            if res.status == "applied":
                self._adapter.apply(res)
            elif res.status == "rejected":
                self._ui.show_error("Resize Error", "\n".join(res.messages))
                self._sync_qubit_spin()

    def _read_theme(self) -> Theme:
        try:
            return Theme(self._settings.value("appearance/theme", Theme.DARK_PURPLE.value))
        except ValueError:
            return Theme.DARK_PURPLE

    @property
    def theme(self) -> Theme:
        return self._theme

    def _open_preferences(self) -> None:
        dialog = PreferencesDialog(self._theme, self)
        if dialog.exec() == PreferencesDialog.DialogCode.Accepted:
            self._theme = dialog.selected_theme
            self._settings.setValue("appearance/theme", self._theme.value)
            self._settings.sync()
            app = QApplication.instance()
            if app is not None:
                apply_theme(app, self._theme)

    def _sync_qubit_spin(self) -> None:
        if hasattr(self, "_qubit_spin"):
            self._qubit_spin.blockSignals(True)
            self._qubit_spin.setValue(self._adapter.circuit.num_qubits)
            self._qubit_spin.blockSignals(False)

    def _on_session_changed(self) -> None:
        self._sync_qubit_spin()

        # Window title
        file_name = (
            self._adapter.file_path.name if self._adapter.file_path is not None else "Untitled"
        )
        self.setWindowTitle(f"{file_name} [*] - OpenQSim")
        self.setWindowModified(self._adapter.save_status == SaveStatus.DIRTY)

        index = self._tabs.currentIndex()
        self._refresh_tab(index)

    def closeEvent(self, event: QCloseEvent) -> None:
        """Handle window close event guarded by SaveStatus."""
        for index in reversed(range(self._tabs.count())):
            context = self._contexts[self._tabs.widget(index)]
            if context.adapter.save_status != SaveStatus.DIRTY:
                continue
            self._tabs.setCurrentIndex(index)
            choice = self._ui.prompt_save_changes(
                "Unsaved Changes",
                f"Save changes before closing OpenQSim? ({self._document_title(context.adapter)})",
            )
            if choice == UserChoice.CANCEL:
                event.ignore()
                return
            if choice == UserChoice.SAVE and not self._commands.handle_save():
                event.ignore()
                return
        event.accept()

    def export_circuit_image(self, path: Path | str | None = None) -> bool:
        """Export the currently revealed circuit canvas as a PNG image."""
        if path is None:
            chosen = self._ui.choose_save_file(
                "Export Circuit Diagram",
                "PNG Image (*.png);;All Files (*)",
                default_name="circuit.png",
            )
            if chosen is None:
                return False
            path = chosen
        target = Path(path)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            canvas_size = self._canvas.size()
            image = QImage(canvas_size, QImage.Format.Format_ARGB32)
            image.fill(Qt.GlobalColor.white)
            self._canvas.render(image)
            if not image.save(str(target), "PNG"):
                raise OSError(f"Failed to write image to {target}")
            return True
        except OSError as exc:
            self._ui.show_error("Export Error", f"Failed to export circuit image: {exc}")
            return False

    def export_bloch_image(self, path: Path | str | None = None) -> bool:
        """Export the Bloch sphere view as a PNG image."""
        if path is None:
            chosen = self._ui.choose_save_file(
                "Export Bloch View",
                "PNG Image (*.png);;All Files (*)",
                default_name="bloch.png",
            )
            if chosen is None:
                return False
            path = chosen
        target = Path(path)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            bloch_widget = self._results_panel._bloch_view
            layout = bloch_widget.layout()
            hint = layout.sizeHint() if layout is not None else bloch_widget.sizeHint()
            w = max(hint.width(), bloch_widget.width(), 320)
            h = max(hint.height(), bloch_widget.height(), 200)
            orig_size = bloch_widget.size()
            bloch_widget.resize(w, h)
            image = QImage(QSize(w, h), QImage.Format.Format_ARGB32)
            image.fill(Qt.GlobalColor.white)
            bloch_widget.render(image)
            bloch_widget.resize(orig_size)
            if not image.save(str(target), "PNG"):
                raise OSError(f"Failed to write image to {target}")
            return True
        except OSError as exc:
            self._ui.show_error("Export Error", f"Failed to export Bloch view image: {exc}")
            return False

    def export_histogram_image(self, path: Path | str | None = None) -> bool:
        """Export the histogram view as a PNG image."""
        if path is None:
            chosen = self._ui.choose_save_file(
                "Export Histogram View",
                "PNG Image (*.png);;All Files (*)",
                default_name="histogram.png",
            )
            if chosen is None:
                return False
            path = chosen
        target = Path(path)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            hist_widget = self._results_panel._histogram_view
            w = max(hist_widget.width(), 640)
            h = max(hist_widget.height(), 320)
            orig_size = hist_widget.size()
            hist_widget.resize(w, h)
            image = QImage(QSize(w, h), QImage.Format.Format_ARGB32)
            image.fill(Qt.GlobalColor.white)
            hist_widget.render(image)
            hist_widget.resize(orig_size)
            if not image.save(str(target), "PNG"):
                raise OSError(f"Failed to write image to {target}")
            return True
        except OSError as exc:
            self._ui.show_error("Export Error", f"Failed to export histogram image: {exc}")
            return False
