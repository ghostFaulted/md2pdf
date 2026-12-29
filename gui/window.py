import os
import shutil
import tempfile
import traceback
from pathlib import Path

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, QProcess, QSettings, Qt
from PyQt6.QtGui import QDragEnterEvent, QDropEvent
from PyQt6.QtPdf import QPdfDocument
from PyQt6.QtPdfWidgets import QPdfView
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.compiler import MarkdownCompiler
from .dialogs import CustomizeDialog, DefaultSettingsDialog, get_preferred_default_font
from .safe_pdf_view import SafePdfView


def _as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() == "true"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("md2pdf - Markdown to PDF Converter")
        self.setMinimumSize(1100, 700)
        self.setAcceptDrops(True)

        self.input_file = ""
        self.output_file = ""
        self.preview_temp_pdf_path = os.path.join(
            tempfile.gettempdir(), "md2pdf_preview_cache.pdf"
        )

        self.settings = QSettings("md2pdf", "md2pdf_app")
        self.fallback_font = get_preferred_default_font()

        self.selected_font = str(self.settings.value("default_font", self.fallback_font))
        self.selected_fontsize = int(self.settings.value("default_fontsize", 11))

        self.compiler = MarkdownCompiler()
        self.current_tmp_dir = None
        self.is_preview_active = False
        self.user_canceled = False

        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self._read_stdout)
        self.process.readyReadStandardError.connect(self._read_stderr)
        self.process.finished.connect(self._on_process_finished)
        self.process.errorOccurred.connect(self._on_process_error)

        self._build_ui()

    def _build_ui(self):
        central_widget = QWidget()
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(5, 5, 5, 5)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        left_widget = QWidget()
        left_widget.setMinimumWidth(380)
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(5, 5, 5, 5)

        file_group = QGroupBox("File Paths")
        file_layout = QVBoxLayout()

        row_in = QHBoxLayout()
        self.lbl_input = QLabel("Input: Not selected")
        self.lbl_input.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        self.btn_in = QPushButton("Browse .md")
        self.btn_in.clicked.connect(self._select_input)
        row_in.addWidget(self.lbl_input)
        row_in.addWidget(self.btn_in)

        row_out = QHBoxLayout()
        self.lbl_output = QLabel("Output: Not selected")
        self.lbl_output.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        self.btn_out = QPushButton("Save As .pdf")
        self.btn_out.clicked.connect(self._select_output)
        row_out.addWidget(self.lbl_output)
        row_out.addWidget(self.btn_out)

        file_layout.addLayout(row_in)
        file_layout.addLayout(row_out)
        file_group.setLayout(file_layout)
        left_layout.addWidget(file_group)

        opt_group = QGroupBox("Options")
        opt_layout = QVBoxLayout()

        row_settings = QHBoxLayout()
        self.chk_toc = QCheckBox("Generate Table of Contents")
        self.chk_toc.setChecked(_as_bool(self.settings.value("default_toc", False)))

        self.cmb_mode = QComboBox()
        self.cmb_mode.addItems(["Obsidian MD", "Raw MD"])
        self.cmb_mode.setCurrentText(str(self.settings.value("default_mode", "Obsidian MD")))

        row_settings.addWidget(self.chk_toc)
        row_settings.addWidget(self.cmb_mode)
        opt_layout.addLayout(row_settings)

        row_align = QHBoxLayout()
        lbl_align = QLabel("Text Alignment:")
        self.cmb_align = QComboBox()
        self.cmb_align.addItems(["Justified", "Align Left", "Center", "Align Right"])
        self.cmb_align.setCurrentText(str(self.settings.value("default_alignment", "Justified")))
        row_align.addWidget(lbl_align)
        row_align.addWidget(self.cmb_align)
        opt_layout.addLayout(row_align)

        row_buttons = QHBoxLayout()
        self.btn_customize = QPushButton("Customize...")
        self.btn_customize.clicked.connect(self._open_customize_dialog)

        self.btn_default_settings = QPushButton("Default Settings...")
        self.btn_default_settings.clicked.connect(self._open_default_settings_dialog)

        row_buttons.addWidget(self.btn_customize)
        row_buttons.addWidget(self.btn_default_settings)
        opt_layout.addLayout(row_buttons)

        opt_group.setLayout(opt_layout)
        left_layout.addWidget(opt_group)

        btn_layout = QHBoxLayout()

        self.btn_preview = QPushButton("PREVIEW")
        self.btn_preview.setMinimumHeight(45)
        self.btn_preview.clicked.connect(self._start_preview_compilation)

        self.btn_convert = QPushButton("COMPILE TO PDF")
        self.btn_convert.setMinimumHeight(45)
        self.btn_convert.setStyleSheet(
            "font-weight: bold; background-color: #0d6efd; color: white;"
        )
        self.btn_convert.clicked.connect(self._on_convert_clicked)

        btn_layout.addWidget(self.btn_preview)
        btn_layout.addWidget(self.btn_convert)
        left_layout.addLayout(btn_layout)

        self.console = QTextEdit()
        self.console.setReadOnly(True)
        self.console.setStyleSheet(
            "font-family: monospace; background-color: #1e1e1e; color: #d4d4d4;"
        )
        left_layout.addWidget(self.console)

        right_widget = QWidget()
        right_widget.setMinimumWidth(350)
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(5, 5, 5, 5)

        preview_group = QGroupBox("PDF Live Preview")
        preview_layout = QVBoxLayout(preview_group)
        preview_layout.setContentsMargins(2, 2, 2, 2)

        zoom_layout = QHBoxLayout()
        self.lbl_zoom = QLabel("Zoom: Fit to Width (Ctrl + Mouse Wheel to Zoom)")
        self.lbl_zoom.setStyleSheet("color: #aaaaaa; font-style: italic; font-weight: bold;")

        self.btn_fit = QPushButton("Fit Width")
        self.btn_fit.setFixedWidth(80)
        self.btn_fit.clicked.connect(self._fit_to_width)

        zoom_layout.addWidget(self.lbl_zoom)
        zoom_layout.addStretch()
        zoom_layout.addWidget(self.btn_fit)

        preview_layout.addLayout(zoom_layout)

        self.pdf_view = SafePdfView(self)
        self.pdf_document = QPdfDocument(self)
        self.pdf_view.setDocument(self.pdf_document)

        preview_layout.addWidget(self.pdf_view)
        right_layout.addWidget(preview_group)

        splitter.addWidget(left_widget)
        splitter.addWidget(right_widget)

        splitter.setCollapsible(0, False)
        splitter.setCollapsible(1, False)

        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 6)

        main_layout.addWidget(splitter)
        self.setCentralWidget(central_widget)

        self.pdf_view.zoomFactorChanged.connect(self._on_zoom_state_changed)
        self.pdf_view.zoomModeChanged.connect(self._on_zoom_state_changed)

        self._update_preview_button_state()

    def _show_centered_message(self, title: str, text: str, icon: QMessageBox.Icon):
        msg_box = QMessageBox(self)
        msg_box.setIcon(icon)
        msg_box.setWindowTitle(title)
        msg_box.setText(text)

        msg_box.show()
        QApplication.processEvents()

        geom = msg_box.geometry()
        parent_geom = self.geometry()
        x = parent_geom.x() + (parent_geom.width() - geom.width()) // 2
        y = parent_geom.y() + (parent_geom.height() - geom.height()) // 2
        msg_box.move(x, y)
        msg_box.exec()

    def _update_preview_button_state(self):
        if self.input_file:
            self.btn_preview.setStyleSheet(
                "font-weight: bold; background-color: #198754; color: white;"
            )
        else:
            self.btn_preview.setStyleSheet(
                "font-weight: bold; background-color: #333333; color: #888888; border: 1px solid #555555;"
            )

    def _set_elided_path(self, label: QLabel, prefix: str, full_path: str):
        path_obj = Path(full_path)
        if len(path_obj.parts) > 2:
            display_text = f"{prefix}: .../{path_obj.parent.name}/{path_obj.name}"
        else:
            display_text = f"{prefix}: {full_path}"

        label.setText(display_text)
        label.setToolTip(full_path)

    def _set_input_file(self, path: str):
        self.input_file = path
        self._set_elided_path(self.lbl_input, "Input", path)
        self.output_file = str(Path(path).with_suffix(".pdf"))
        self._set_elided_path(self.lbl_output, "Output", self.output_file)
        self._update_preview_button_state()

    def _select_input(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Markdown File", "", "Markdown Files (*.md *.markdown)"
        )
        if path:
            self._set_input_file(path)

    def _select_output(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save PDF As", self.output_file, "PDF Files (*.pdf)"
        )
        if path:
            self.output_file = path
            self._set_elided_path(self.lbl_output, "Output", path)

    def _open_customize_dialog(self):
        dialog = CustomizeDialog(self.selected_font, self.selected_fontsize, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.selected_font, self.selected_fontsize = dialog.get_values()

    def _open_default_settings_dialog(self):
        current_font = str(self.settings.value("default_font", self.fallback_font))
        current_size = int(self.settings.value("default_fontsize", 11))
        current_mode = str(self.settings.value("default_mode", "Obsidian MD"))
        current_toc = _as_bool(self.settings.value("default_toc", False))
        current_align = str(self.settings.value("default_alignment", "Justified"))

        dialog = DefaultSettingsDialog(
            current_font, current_size, current_mode, current_toc, current_align, self
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            font, size, mode, toc, align = dialog.get_values()
            self.settings.setValue("default_font", font)
            self.settings.setValue("default_fontsize", size)
            self.settings.setValue("default_mode", mode)
            self.settings.setValue("default_toc", "true" if toc else "false")
            self.settings.setValue("default_alignment", align)

            self.selected_font = font
            self.selected_fontsize = size
            self.cmb_mode.setCurrentText(mode)
            self.chk_toc.setChecked(toc)
            self.cmb_align.setCurrentText(align)

    def _start_preview_compilation(self):
        self._start_compilation(is_preview=True)

    def _on_convert_clicked(self):
        if self.process.state() == QProcess.ProcessState.Running:
            self.user_canceled = True
            self.process.kill()
        else:
            self._start_compilation(is_preview=False)

    def _clear_pdf_buffers(self):
        self.pdf_document.close()
        if hasattr(self, "active_pdf_buffer"):
            self.active_pdf_buffer.close()
            del self.active_pdf_buffer
        if hasattr(self, "active_pdf_data"):
            del self.active_pdf_data

    def _cleanup_temp_files(self):
        if self.current_tmp_dir and os.path.exists(self.current_tmp_dir):
            shutil.rmtree(self.current_tmp_dir, ignore_errors=True)
            self.current_tmp_dir = None

    def _start_compilation(self, is_preview: bool):
        try:
            if not self.input_file:
                self._show_centered_message(
                    "Missing File",
                    "Please select an input markdown file first.",
                    QMessageBox.Icon.Warning,
                )
                return

            if not is_preview and not self.output_file:
                self._show_centered_message(
                    "Missing Destination",
                    "Please specify where to save the final PDF.",
                    QMessageBox.Icon.Warning,
                )
                return

            self.console.clear()
            self._clear_pdf_buffers()

            options = {
                "toc": self.chk_toc.isChecked(),
                "obsidian_mode": self.cmb_mode.currentText() == "Obsidian MD",
                "mainfont": self.selected_font,
                "fontsize": f"{self.selected_fontsize}pt",
                "alignment": self.cmb_align.currentText(),
            }

            target_output = self.preview_temp_pdf_path if is_preview else self.output_file

            success, res, tmp_dir = self.compiler.prepare(
                self.input_file, target_output, options
            )
            if not success:
                self.console.append(str(res))
                return

            self.current_tmp_dir = tmp_dir
            self.is_preview_active = is_preview
            self.user_canceled = False

            self.btn_in.setEnabled(False)
            self.btn_out.setEnabled(False)
            self.chk_toc.setEnabled(False)
            self.cmb_mode.setEnabled(False)
            self.cmb_align.setEnabled(False)
            self.btn_customize.setEnabled(False)
            self.btn_default_settings.setEnabled(False)
            self.btn_preview.setEnabled(False)

            self.btn_convert.setText("CANCEL")
            self.btn_convert.setStyleSheet(
                "font-weight: bold; background-color: #dc3545; color: white;"
            )

            self.process.setWorkingDirectory(tmp_dir)
            self.process.start(res[0], res[1:])

        except Exception:
            error_details = traceback.format_exc()
            self._show_centered_message(
                "Critical Error",
                f"Failed to start compilation:\n{error_details}",
                QMessageBox.Icon.Critical,
            )
            self._cleanup_temp_files()
            self._restore_ui()

    def _read_stdout(self):
        data = self.process.readAllStandardOutput().data()
        self.console.append(data.decode("utf-8", errors="replace"))

    def _read_stderr(self):
        data = self.process.readAllStandardError().data()
        self.console.append(data.decode("utf-8", errors="replace"))

    def _restore_ui(self):
        self.btn_in.setEnabled(True)
        self.btn_out.setEnabled(True)
        self.chk_toc.setEnabled(True)
        self.cmb_mode.setEnabled(True)
        self.cmb_align.setEnabled(True)
        self.btn_customize.setEnabled(True)
        self.btn_default_settings.setEnabled(True)
        self.btn_preview.setEnabled(True)
        self.btn_convert.setText("COMPILE TO PDF")
        self.btn_convert.setStyleSheet(
            "font-weight: bold; background-color: #0d6efd; color: white;"
        )

    def _on_process_error(self, error: QProcess.ProcessError):
        if error == QProcess.ProcessError.FailedToStart:
            err_msg = (
                "Failed to execute compilation tools.\n\n"
                "Possible reasons:\n"
                "1. Pandoc or Typst are not added to your system PATH.\n"
                "2. Security software blocked execution.\n"
                "3. Insufficient system permissions."
            )
            self.console.append(f"\n[CRITICAL ERROR]: {err_msg.replace(chr(10), ' ')}")

            if not self.is_preview_active:
                self._show_centered_message(
                    "Dependency Error", err_msg, QMessageBox.Icon.Critical
                )

            self._cleanup_temp_files()
            self._restore_ui()

        elif error == QProcess.ProcessError.Crashed:
            if not self.user_canceled:
                self.console.append(
                    "\n[CRITICAL ERROR]: Pandoc/Typst engine crashed during compilation."
                )
        elif error == QProcess.ProcessError.WriteError:
            self.console.append(
                "\n[SYSTEM ERROR]: Cannot write data to the compilation process pipes."
            )
        elif error == QProcess.ProcessError.ReadError:
            self.console.append(
                "\n[SYSTEM ERROR]: Cannot read compilation output streams."
            )
        else:
            self.console.append(
                f"\n[SYSTEM ERROR]: Unknown process error occurred. Code: {error}"
            )

    def _on_process_finished(self, exit_code: int, exit_status: QProcess.ExitStatus):
        self._cleanup_temp_files()

        if exit_status == QProcess.ExitStatus.NormalExit and exit_code == 0:
            self.console.append("\n>>> COMPILATION SUCCESSFUL <<<")
            try:
                active_pdf = (
                    self.preview_temp_pdf_path if self.is_preview_active else self.output_file
                )
                self._clear_pdf_buffers()

                with open(active_pdf, "rb") as f:
                    pdf_bytes_data = f.read()

                self.active_pdf_data = QByteArray(pdf_bytes_data)
                self.active_pdf_buffer = QBuffer(self.active_pdf_data)
                self.active_pdf_buffer.open(QIODevice.OpenModeFlag.ReadOnly)

                self.pdf_document.load(self.active_pdf_buffer)
                self.pdf_view.setPageMode(QPdfView.PageMode.MultiPage)
                self._fit_to_width()
            except Exception as e:
                self.console.append(f"\nFailed to load preview: {e}")

            if not self.is_preview_active:
                self._show_centered_message(
                    "Success",
                    "PDF exported and saved successfully.",
                    QMessageBox.Icon.Information,
                )
        else:
            self.console.append("\n>>> COMPILATION FAILED OR CANCELED <<<")
            if not self.is_preview_active:
                if self.user_canceled:
                    self._show_centered_message(
                        "Canceled",
                        "Compilation was canceled by user.",
                        QMessageBox.Icon.Warning,
                    )
                else:
                    self._show_centered_message(
                        "Error",
                        "Compilation failed.\nCheck the console logs for detailed diagnostic output.",
                        QMessageBox.Icon.Critical,
                    )

        self._restore_ui()

    def _on_zoom_state_changed(self, *args):
        mode = self.pdf_view.zoomMode()
        if mode == QPdfView.ZoomMode.FitToWidth:
            self.lbl_zoom.setText("Zoom: Fit to Width (Ctrl + Mouse Wheel to Zoom)")
        elif mode == QPdfView.ZoomMode.FitInView:
            self.lbl_zoom.setText("Zoom: Fit in View (Ctrl + Mouse Wheel to Zoom)")
        else:
            factor = self.pdf_view.zoomFactor()
            self.lbl_zoom.setText(f"Zoom: {int(factor * 100)}% (Ctrl + Mouse Wheel to Zoom)")

    def _fit_to_width(self):
        self.pdf_view.setZoomMode(QPdfView.ZoomMode.FitToWidth)

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile() and url.toLocalFile().lower().endswith(
                    (".md", ".markdown")
                ):
                    event.acceptProposedAction()
                    return

    def dropEvent(self, event: QDropEvent):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile() and url.toLocalFile().lower().endswith(
                    (".md", ".markdown")
                ):
                    self._set_input_file(url.toLocalFile())
                    event.acceptProposedAction()
                    return

    def closeEvent(self, event):
        if hasattr(self, "process") and self.process.state() == QProcess.ProcessState.Running:
            self.user_canceled = True
            self.process.kill()
            self.process.waitForFinished()

        self._cleanup_temp_files()
        self._clear_pdf_buffers()

        if os.path.exists(self.preview_temp_pdf_path):
            try:
                os.remove(self.preview_temp_pdf_path)
            except OSError:
                pass

        event.accept()