from PyQt6.QtGui import QFontDatabase
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QSpinBox,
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
    def __init__(self, current_font: str, current_size: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Customize Formatting")
        self.setMinimumWidth(400)
        self.setMinimumHeight(350)

        layout = QVBoxLayout(self)

        layout.addWidget(QLabel("Search and Select Font:"))
        system_fonts = get_safe_system_fonts()
        self.font_selector = FontSearchSelector(current_font, system_fonts, self)
        layout.addWidget(self.font_selector)

        form_layout = QFormLayout()
        self.size_spin = QSpinBox()
        self.size_spin.setRange(8, 24)
        self.size_spin.setValue(current_size)
        form_layout.addRow("Font Size (pt):", self.size_spin)
        layout.addLayout(form_layout)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_values(self) -> tuple[str, int]:
        return self.font_selector.get_selected_font(), self.size_spin.value()


class DefaultSettingsDialog(QDialog):
    def __init__(
        self,
        current_font: str,
        current_size: int,
        current_mode: str,
        current_toc: bool,
        current_align: str,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Default Settings")
        self.setMinimumWidth(420)
        self.setMinimumHeight(480)

        layout = QVBoxLayout(self)

        layout.addWidget(QLabel("Default Font:"))
        system_fonts = get_safe_system_fonts()
        self.font_selector = FontSearchSelector(current_font, system_fonts, self)
        layout.addWidget(self.font_selector)

        form_layout = QFormLayout()

        self.size_spin = QSpinBox()
        self.size_spin.setRange(8, 24)
        self.size_spin.setValue(current_size)
        form_layout.addRow("Default Size (pt):", self.size_spin)

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["Obsidian MD", "Raw MD"])
        self.mode_combo.setCurrentText(current_mode)
        form_layout.addRow("Default Mode:", self.mode_combo)

        self.toc_chk = QCheckBox()
        self.toc_chk.setChecked(current_toc)
        form_layout.addRow("Default TOC:", self.toc_chk)

        self.align_combo = QComboBox()
        self.align_combo.addItems(["Justified", "Align Left", "Center", "Align Right"])
        self.align_combo.setCurrentText(current_align)
        form_layout.addRow("Default Alignment:", self.align_combo)

        layout.addLayout(form_layout)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_values(self) -> tuple[str, int, str, bool, str]:
        return (
            self.font_selector.get_selected_font(),
            self.size_spin.value(),
            self.mode_combo.currentText(),
            self.toc_chk.isChecked(),
            self.align_combo.currentText(),
        )