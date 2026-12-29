from PyQt6.QtGui import QFontDatabase
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

PREFERRED_DEFAULT_FONTS = (
    "Liberation Serif",
    "Noto Serif",
    "Libertinus Serif",
    "DejaVu Serif",
    "Times New Roman",
    "Georgia",
)

PAPER_SIZES = [
    ("A4", "a4"),
    ("US Letter", "us-letter"),
    ("A5", "a5"),
    ("US Legal", "us-legal"),
]

HIGHLIGHT_STYLES = [
    "tango",
    "idiomatic",
    "pygments",
    "kate",
    "breezeDark",
    "monochrome",
    "zenburn",
    "espresso",
    "none",
]


def get_safe_system_fonts() -> list[str]:
    try:
        all_families = QFontDatabase.families()
    except Exception:
        all_families = []

    safe_fonts = [f for f in all_families if f and not f.startswith("@")]
    safe_fonts.sort(key=str.casefold)

    if not safe_fonts:
        safe_fonts = list(PREFERRED_DEFAULT_FONTS) + ["Arial", "Consolas", "DejaVu Sans"]

    return safe_fonts


def get_preferred_default_font(system_fonts: list[str] | None = None) -> str:
    fonts = system_fonts if system_fonts is not None else get_safe_system_fonts()
    lookup = {f.casefold(): f for f in fonts}
    for candidate in PREFERRED_DEFAULT_FONTS:
        if candidate.casefold() in lookup:
            return lookup[candidate.casefold()]
    return fonts[0] if fonts else "Libertinus Serif"


class FontSearchSelector(QWidget):
    """
    Custom font selector widget with an empty search field on top
    and a dynamic list of matching fonts below.
    """

    def __init__(self, current_font: str, system_fonts: list[str], parent=None):
        super().__init__(parent)
        self.system_fonts = system_fonts
        self.current_font = current_font

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Type font name to search...")
        self.search_input.textChanged.connect(self._filter_items)
        layout.addWidget(self.search_input)

        self.list_widget = QListWidget()
        self.list_widget.setMinimumHeight(180)

        self._populate_list()
        self._select_current_font()

        self.list_widget.itemDoubleClicked.connect(self._on_double_clicked)
        layout.addWidget(self.list_widget)

    def _populate_list(self):
        self.list_widget.clear()
        self.list_widget.addItems(self.system_fonts)

    def _filter_items(self, text: str):
        search_text = text.strip().lower()
        has_selection = False

        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            matches = search_text in item.text().lower()
            item.setHidden(not matches)

            if matches and not has_selection and search_text:
                self.list_widget.setCurrentItem(item)
                has_selection = True

        if not search_text:
            self._select_current_font()

    def _select_current_font(self):
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            if item.text().lower() == self.current_font.lower():
                self.list_widget.setCurrentItem(item)
                self.list_widget.scrollToItem(item)
                break

    def get_selected_font(self) -> str:
        selected_items = self.list_widget.selectedItems()
        if selected_items and not selected_items[0].isHidden():
            return selected_items[0].text()
        return self.current_font

    def _on_double_clicked(self, item):
        window = self.window()
        if isinstance(window, QDialog):
            window.accept()


class CustomizeDialog(QDialog):
    def __init__(self, current_opts: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Customize Document")
        self.setMinimumWidth(440)
        self.setMinimumHeight(440)

        system_fonts = get_safe_system_fonts()
        layout = QVBoxLayout(self)

        tabs = QTabWidget()

        # Tab 1: Typography
        typo_tab = QWidget()
        typo_layout = QVBoxLayout(typo_tab)

        typo_layout.addWidget(QLabel("Main Font:"))
        self.font_selector = FontSearchSelector(
            current_opts["mainfont"], system_fonts, self
        )
        typo_layout.addWidget(self.font_selector)

        typo_form = QFormLayout()

        self.size_spin = QSpinBox()
        self.size_spin.setRange(8, 24)
        self.size_spin.setValue(int(current_opts["fontsize"]))
        typo_form.addRow("Font Size (pt):", self.size_spin)

        self.linestretch_spin = QDoubleSpinBox()
        self.linestretch_spin.setRange(1.0, 2.5)
        self.linestretch_spin.setSingleStep(0.1)
        self.linestretch_spin.setDecimals(2)
        self.linestretch_spin.setValue(float(current_opts["linestretch"]))
        typo_form.addRow("Line Spacing:", self.linestretch_spin)

        self.codefont_combo = QComboBox()
        self.codefont_combo.setEditable(True)
        self.codefont_combo.addItem("(Default)")
        self.codefont_combo.addItems(system_fonts)
        current_codefont = current_opts.get("codefont", "")
        self.codefont_combo.setCurrentText(current_codefont if current_codefont else "(Default)")
        typo_form.addRow("Code Font:", self.codefont_combo)

        self.highlight_combo = QComboBox()
        self.highlight_combo.addItems(HIGHLIGHT_STYLES)
        self.highlight_combo.setCurrentText(current_opts.get("highlight_style", "tango"))
        typo_form.addRow("Syntax Highlighting:", self.highlight_combo)

        typo_layout.addLayout(typo_form)
        tabs.addTab(typo_tab, "Typography")

        # Tab 2: Page & Layout
        page_tab = QWidget()
        page_form = QFormLayout(page_tab)

        self.paper_combo = QComboBox()
        for label, value in PAPER_SIZES:
            self.paper_combo.addItem(label, value)
        idx = self.paper_combo.findData(current_opts.get("papersize", "a4"))
        if idx >= 0:
            self.paper_combo.setCurrentIndex(idx)
        page_form.addRow("Paper Size:", self.paper_combo)

        self.margin_x_spin = QDoubleSpinBox()
        self.margin_x_spin.setRange(0.5, 5.0)
        self.margin_x_spin.setSingleStep(0.25)
        self.margin_x_spin.setSuffix(" cm")
        self.margin_x_spin.setValue(float(current_opts.get("margin_x", 2.5)))
        page_form.addRow("Horizontal Margins:", self.margin_x_spin)

        self.margin_y_spin = QDoubleSpinBox()
        self.margin_y_spin.setRange(0.5, 5.0)
        self.margin_y_spin.setSingleStep(0.25)
        self.margin_y_spin.setSuffix(" cm")
        self.margin_y_spin.setValue(float(current_opts.get("margin_y", 2.5)))
        page_form.addRow("Vertical Margins:", self.margin_y_spin)

        self.toc_depth_spin = QSpinBox()
        self.toc_depth_spin.setRange(1, 6)
        self.toc_depth_spin.setValue(int(current_opts.get("toc_depth", 3)))
        page_form.addRow("TOC Depth:", self.toc_depth_spin)

        self.page_numbers_chk = QCheckBox("Show page numbers")
        self.page_numbers_chk.setChecked(bool(current_opts.get("page_numbers", True)))
        page_form.addRow("", self.page_numbers_chk)

        self.section_num_chk = QCheckBox("Number headings (1.1.)")
        self.section_num_chk.setChecked(bool(current_opts.get("section_numbering", False)))
        page_form.addRow("", self.section_num_chk)

        tabs.addTab(page_tab, "Page & Layout")
        layout.addWidget(tabs)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_values(self) -> dict:
        codefont = self.codefont_combo.currentText().strip()
        if codefont == "(Default)":
            codefont = ""
        return {
            "mainfont": self.font_selector.get_selected_font(),
            "fontsize": self.size_spin.value(),
            "linestretch": round(self.linestretch_spin.value(), 2),
            "codefont": codefont,
            "highlight_style": self.highlight_combo.currentText(),
            "papersize": self.paper_combo.currentData(),
            "margin_x": round(self.margin_x_spin.value(), 2),
            "margin_y": round(self.margin_y_spin.value(), 2),
            "toc_depth": self.toc_depth_spin.value(),
            "page_numbers": self.page_numbers_chk.isChecked(),
            "section_numbering": self.section_num_chk.isChecked(),
        }


class DefaultSettingsDialog(QDialog):
    def __init__(self, defaults: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Default Settings")
        self.setMinimumWidth(440)
        self.setMinimumHeight(540)

        layout = QVBoxLayout(self)

        layout.addWidget(QLabel("Default Font:"))
        system_fonts = get_safe_system_fonts()
        self.font_selector = FontSearchSelector(defaults["mainfont"], system_fonts, self)
        layout.addWidget(self.font_selector)

        form_layout = QFormLayout()

        self.size_spin = QSpinBox()
        self.size_spin.setRange(8, 24)
        self.size_spin.setValue(int(defaults["fontsize"]))
        form_layout.addRow("Default Size (pt):", self.size_spin)

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["Obsidian MD", "Raw MD"])
        self.mode_combo.setCurrentText(defaults["mode"])
        form_layout.addRow("Default Mode:", self.mode_combo)

        self.align_combo = QComboBox()
        self.align_combo.addItems(["Justified", "Align Left", "Center", "Align Right"])
        self.align_combo.setCurrentText(defaults["alignment"])
        form_layout.addRow("Default Alignment:", self.align_combo)

        self.paper_combo = QComboBox()
        for label, value in PAPER_SIZES:
            self.paper_combo.addItem(label, value)
        idx = self.paper_combo.findData(defaults["papersize"])
        if idx >= 0:
            self.paper_combo.setCurrentIndex(idx)
        form_layout.addRow("Default Paper Size:", self.paper_combo)

        self.margin_x_spin = QDoubleSpinBox()
        self.margin_x_spin.setRange(0.5, 5.0)
        self.margin_x_spin.setSingleStep(0.25)
        self.margin_x_spin.setSuffix(" cm")
        self.margin_x_spin.setValue(float(defaults["margin_x"]))
        form_layout.addRow("Horizontal Margins:", self.margin_x_spin)

        self.margin_y_spin = QDoubleSpinBox()
        self.margin_y_spin.setRange(0.5, 5.0)
        self.margin_y_spin.setSingleStep(0.25)
        self.margin_y_spin.setSuffix(" cm")
        self.margin_y_spin.setValue(float(defaults["margin_y"]))
        form_layout.addRow("Vertical Margins:", self.margin_y_spin)

        self.linestretch_spin = QDoubleSpinBox()
        self.linestretch_spin.setRange(1.0, 2.5)
        self.linestretch_spin.setSingleStep(0.1)
        self.linestretch_spin.setDecimals(2)
        self.linestretch_spin.setValue(float(defaults["linestretch"]))
        form_layout.addRow("Line Spacing:", self.linestretch_spin)

        self.highlight_combo = QComboBox()
        self.highlight_combo.addItems(HIGHLIGHT_STYLES)
        self.highlight_combo.setCurrentText(defaults["highlight_style"])
        form_layout.addRow("Syntax Highlighting:", self.highlight_combo)

        self.toc_chk = QCheckBox("Generate TOC by default")
        self.toc_chk.setChecked(bool(defaults["toc"]))
        form_layout.addRow("", self.toc_chk)

        self.page_numbers_chk = QCheckBox("Show page numbers by default")
        self.page_numbers_chk.setChecked(bool(defaults["page_numbers"]))
        form_layout.addRow("", self.page_numbers_chk)

        self.section_num_chk = QCheckBox("Number headings by default")
        self.section_num_chk.setChecked(bool(defaults["section_numbering"]))
        form_layout.addRow("", self.section_num_chk)

        layout.addLayout(form_layout)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_values(self) -> dict:
        return {
            "mainfont": self.font_selector.get_selected_font(),
            "fontsize": self.size_spin.value(),
            "mode": self.mode_combo.currentText(),
            "alignment": self.align_combo.currentText(),
            "papersize": self.paper_combo.currentData(),
            "margin_x": round(self.margin_x_spin.value(), 2),
            "margin_y": round(self.margin_y_spin.value(), 2),
            "linestretch": round(self.linestretch_spin.value(), 2),
            "highlight_style": self.highlight_combo.currentText(),
            "toc": self.toc_chk.isChecked(),
            "page_numbers": self.page_numbers_chk.isChecked(),
            "section_numbering": self.section_num_chk.isChecked(),
        }