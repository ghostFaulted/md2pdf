from PyQt6.QtWidgets import QDialog, QVBoxLayout, QFormLayout, QComboBox, QSpinBox, QCheckBox, QDialogButtonBox, QCompleter
from PyQt6.QtGui import QFontDatabase
from PyQt6.QtCore import Qt

def get_safe_system_fonts() -> list[str]:
    try:
        all_families = QFontDatabase.families()
    except Exception:
        all_families = []

    safe_fonts = []
    for family in all_families:
        if not family:
            continue
        
        if family.startswith("@"):
            continue
            
        safe_fonts.append(family)

    safe_fonts.sort(key=str.casefold)

    if not safe_fonts:
        safe_fonts = ["Times New Roman", "Arial", "Calibri", "Georgia", "Verdana", "Segoe UI", "Consolas"]

    return safe_fonts


class CustomizeDialog(QDialog):
    def __init__(self, current_font: str, current_size: int, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Customize Formatting")
        self.setMinimumWidth(380)
        
        layout = QVBoxLayout(self)
        form_layout = QFormLayout()
        
        self.font_combo = QComboBox()
        self.font_combo.setEditable(True)
        self.font_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        
        system_fonts = get_safe_system_fonts()
        self.font_combo.addItems(system_fonts)
        
        completer = QCompleter(system_fonts, self)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.font_combo.setCompleter(completer)
        
        if current_font in system_fonts:
            self.font_combo.setCurrentText(current_font)
        else:
            default_candidate = "Times New Roman"
            if default_candidate in system_fonts:
                self.font_combo.setCurrentText(default_candidate)
            else:
                self.font_combo.setCurrentText(system_fonts[0])
            
        form_layout.addRow("Main Font:", self.font_combo)
        
        self.size_spin = QSpinBox()
        self.size_spin.setRange(8, 24)
        self.size_spin.setValue(current_size)
        form_layout.addRow("Font Size (pt):", self.size_spin)
        
        layout.addLayout(form_layout)
        
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        
    def get_values(self) -> tuple[str, int]:
        return self.font_combo.currentText(), self.size_spin.value()


class DefaultSettingsDialog(QDialog):
    def __init__(self, current_font: str, current_size: int, current_mode: str, current_toc: bool, current_align: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Default Settings")
        self.setMinimumWidth(380)
        
        layout = QVBoxLayout(self)
        form_layout = QFormLayout()
        
        self.font_combo = QComboBox()
        self.font_combo.setEditable(True)
        self.font_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        
        system_fonts = get_safe_system_fonts()
        self.font_combo.addItems(system_fonts)
        
        completer = QCompleter(system_fonts, self)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.font_combo.setCompleter(completer)
        
        if current_font in system_fonts:
            self.font_combo.setCurrentText(current_font)
        else:
            default_candidate = "Times New Roman"
            if default_candidate in system_fonts:
                self.font_combo.setCurrentText(default_candidate)
            else:
                self.font_combo.setCurrentText(system_fonts[0])
            
        form_layout.addRow("Default Font:", self.font_combo)
        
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
        
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        
    def get_values(self) -> tuple[str, int, str, bool, str]:
        return (
            self.font_combo.currentText(),
            self.size_spin.value(),
            self.mode_combo.currentText(),
            self.toc_chk.isChecked(),
            self.align_combo.currentText()
        )