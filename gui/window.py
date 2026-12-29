import os
import shutil
import tempfile
import traceback
from pathlib import Path

from PyQt6.QtCore import (
    QBuffer,
    QByteArray,
    QIODevice,
    QPointF,
    QProcess,
    QSettings,
    QTimer,
    QUrl,
    Qt,
)
from PyQt6.QtGui import QDesktopServices, QDragEnterEvent, QDropEvent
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
        self.setMinimumSize(1120, 720)
        self.setAcceptDrops(True)

        self.input_file = ""
        self.output_file = ""
        self.preview_temp_pdf_path = os.path.join(
            tempfile.gettempdir(), "md2pdf_preview_cache.pdf"
        )

        self.settings = QSettings("md2pdf", "md2pdf_app")
        self.fallback_font = get_preferred_default_font()

        # Current document options initialized from persistent defaults
        self.doc_options = {
            "mainfont": str(self.settings.value("default_font", self.fallback_font)),
            "fontsize": int(self.settings.value("default_fontsize", 11)),
            "linestretch": float(self.settings.value("default_linestretch", 1.0)),
            "codefont": str(self.settings.value("default_codefont", "")),
            "highlight_style": str(self.settings.value("default_highlight_style", "tango")),
            "papersize": str(self.settings.value("default_papersize", "a4")),
            "margin_x": float(self.settings.value("default_margin_x", 2.5)),
            "margin_y": float(self.settings.value("default_margin_y", 2.5)),
            "toc_depth": int(self.settings.value("default_toc_depth", 3)),
            "page_numbers": _as_bool(self.settings.value("default_page_numbers", True)),
            "section_numbering": _as_bool(
                self.settings.value("default_section_numbering", False)
            ),
        }

        self.compiler = MarkdownCompiler()
        self.current_tmp_dir = None
        self.active_job_type = "pdf"  # "preview" | "pdf" | "typst"
        self.user_canceled = False

        self.auto_preview_timer = QTimer(self)
        self.auto_preview_timer.setSingleShot(True)
        self.auto_preview_timer.setInterval(300)
        self.auto_preview_timer.timeout.connect(self._start_preview_compilation)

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
        left_widget.setMinimumWidth(400)
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(5, 5, 5, 5)

        # File Paths group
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

        # Options group
        opt_group = QGroupBox("Options")
        opt_layout = QVBoxLayout()

        row_settings = QHBoxLayout()
        self.chk_toc = QCheckBox("Table of Contents")
        self.chk_toc.setChecked(_as_bool(self.settings.value("default_toc", False)))
        self.chk_toc.stateChanged.connect(self._schedule_auto_preview)

        self.chk_auto_preview = QCheckBox("Auto-preview")
        self.chk_auto_preview.setChecked(_as_bool(self.settings.value("auto_preview", False)))
        self.chk_auto_preview.stateChanged.connect(self._save_auto_preview_pref)

        row_settings.addWidget(self.chk_toc)
        row_settings.addWidget(self.chk_auto_preview)
        opt_layout.addLayout(row_settings)

        row_mode = QHBoxLayout()
        row_mode.addWidget(QLabel("Parser Mode:"))
        self.cmb_mode = QComboBox()
        self.cmb_mode.addItems(["Obsidian MD", "Raw MD"])
        self.cmb_mode.setCurrentText(str(self.settings.value("default_mode", "Obsidian MD")))
        self.cmb_mode.currentTextChanged.connect(self._schedule_auto_preview)
        row_mode.addWidget(self.cmb_mode)
        opt_layout.addLayout(row_mode)

        row_align = QHBoxLayout()
        row_align.addWidget(QLabel("Text Alignment:"))
        self.cmb_align = QComboBox()
        self.cmb_align.addItems(["Justified", "Align Left", "Center", "Align Right"])
        self.cmb_align.setCurrentText(str(self.settings.value("default_alignment", "Justified")))
        self.cmb_align.currentTextChanged.connect(self._schedule_auto_preview)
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

        # Primary actions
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

        # Secondary cross-platform utility actions
        util_layout = QHBoxLayout()
        self.btn_open_pdf = QPushButton("Open PDF")
        self.btn_open_pdf.clicked.connect(self._open_output_pdf)

        self.btn_open_folder = QPushButton("Open Folder")
        self.btn_open_folder.clicked.connect(self._open_output_folder)

        self.btn_export_typ = QPushButton("Export .typ")
        self.btn_export_typ.clicked.connect(self._start_typst_export)

        util_layout.addWidget(self.btn_open_pdf)
        util_layout.addWidget(self.btn_open_folder)
        util_layout.addWidget(self.btn_export_typ)
        left_layout.addLayout(util_layout)

        self.console = QTextEdit()
        self.console.setReadOnly(True)
        self.console.setStyleSheet(
            "font-family: monospace; background-color: #1e1e1e; color: #d4d4d4;"
        )
        left_layout.addWidget(self.console)

        # Right preview panel
        right_widget = QWidget()
        right_widget.setMinimumWidth(380)
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(5, 5, 5, 5)

        preview_group = QGroupBox("PDF Live Preview")
        preview_layout = QVBoxLayout(preview_group)
        preview_layout.setContentsMargins(2, 2, 2, 2)

        toolbar_layout = QHBoxLayout()
        self.btn_prev_page = QPushButton("<")
        self.btn_prev_page.setFixedWidth(30)
        self.btn_prev_page.clicked.connect(self._prev_page)

        self.lbl_page = QLabel("Page 0 / 0")
        self.lbl_page.setMinimumWidth(75)
        self.lbl_page.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.btn_next_page = QPushButton(">")
        self.btn_next_page.setFixedWidth(30)
        self.btn_next_page.clicked.connect(self._next_page)

        self.btn_zoom_out = QPushButton("-")
        self.btn_zoom_out.setFixedWidth(28)
        self.btn_zoom_out.clicked.connect(lambda: self._adjust_zoom(-0.15))

        self.lbl_zoom = QLabel("Fit Width")
        self.lbl_zoom.setMinimumWidth(68)
        self.lbl_zoom.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.btn_zoom_in = QPushButton("+")
        self.btn_zoom_in.setFixedWidth(28)
        self.btn_zoom_in.clicked.connect(lambda: self._adjust_zoom(0.15))

        self.btn_fit = QPushButton("Fit Width")
        self.btn_fit.setFixedWidth(78)
        self.btn_fit.clicked.connect(self._fit_to_width)

        toolbar_layout.addWidget(self.btn_prev_page)
        toolbar_layout.addWidget(self.lbl_page)
        toolbar_layout.addWidget(self.btn_next_page)
        toolbar_layout.addStretch()
        toolbar_layout.addWidget(self.btn_zoom_out)
        toolbar_layout.addWidget(self.lbl_zoom)
        toolbar_layout.addWidget(self.btn_zoom_in)
        toolbar_layout.addWidget(self.btn_fit)
        preview_layout.addLayout(toolbar_layout)

        self.pdf_view = SafePdfView(self)
        self.pdf_document = QPdfDocument(self)
        self.pdf_view.setDocument(self.pdf_document)
        self.pdf_view.pageNavigator().currentPageChanged.connect(self._update_page_indicator)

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

        self._update_action_states()
        self._update_page_indicator()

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

    def _update_action_states(self):
        if self.input_file:
            self.btn_preview.setStyleSheet(
                "font-weight: bold; background-color: #198754; color: white;"
            )
        else:
            self.btn_preview.setStyleSheet(
                "font-weight: bold; background-color: #333333; color: #888888; border: 1px solid #555555;"
            )

        has_output_pdf = bool(self.output_file) and os.path.isfile(self.output_file)
        has_output_dir = bool(self.output_file) and os.path.isdir(
            str(Path(self.output_file).parent)
        )
        self.btn_open_pdf.setEnabled(has_output_pdf)
        self.btn_open_folder.setEnabled(has_output_dir)
        self.btn_export_typ.setEnabled(bool(self.input_file))

    def _save_auto_preview_pref(self):
        self.settings.setValue(
            "auto_preview", "true" if self.chk_auto_preview.isChecked() else "false"
        )

    def _schedule_auto_preview(self):
        if (
            self.chk_auto_preview.isChecked()
            and self.input_file
            and self.process.state() != QProcess.ProcessState.Running
        ):
            self.auto_preview_timer.start()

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
        self._update_action_states()
        self._schedule_auto_preview()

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
            self._update_action_states()

    def _open_output_pdf(self):
        if self.output_file and os.path.isfile(self.output_file):
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.output_file))

    def _open_output_folder(self):
        if self.output_file:
            folder = str(Path(self.output_file).parent)
            if os.path.isdir(folder):
                QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def _open_customize_dialog(self):
        dialog = CustomizeDialog(self.doc_options, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.doc_options.update(dialog.get_values())
            self._schedule_auto_preview()

    def _open_default_settings_dialog(self):
        defaults = {
            "mainfont": str(self.settings.value("default_font", self.fallback_font)),
            "fontsize": int(self.settings.value("default_fontsize", 11)),
            "mode": str(self.settings.value("default_mode", "Obsidian MD")),
            "alignment": str(self.settings.value("default_alignment", "Justified")),
            "papersize": str(self.settings.value("default_papersize", "a4")),
            "margin_x": float(self.settings.value("default_margin_x", 2.5)),
            "margin_y": float(self.settings.value("default_margin_y", 2.5)),
            "linestretch": float(self.settings.value("default_linestretch", 1.0)),
            "highlight_style": str(self.settings.value("default_highlight_style", "tango")),
            "toc": _as_bool(self.settings.value("default_toc", False)),
            "page_numbers": _as_bool(self.settings.value("default_page_numbers", True)),
            "section_numbering": _as_bool(
                self.settings.value("default_section_numbering", False)
            ),
        }

        dialog = DefaultSettingsDialog(defaults, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            vals = dialog.get_values()
            self.settings.setValue("default_font", vals["mainfont"])
            self.settings.setValue("default_fontsize", vals["fontsize"])
            self.settings.setValue("default_mode", vals["mode"])
            self.settings.setValue("default_alignment", vals["alignment"])
            self.settings.setValue("default_papersize", vals["papersize"])
            self.settings.setValue("default_margin_x", vals["margin_x"])
            self.settings.setValue("default_margin_y", vals["margin_y"])
            self.settings.setValue("default_linestretch", vals["linestretch"])
            self.settings.setValue("default_highlight_style", vals["highlight_style"])
            self.settings.setValue("default_toc", "true" if vals["toc"] else "false")
            self.settings.setValue(
                "default_page_numbers", "true" if vals["page_numbers"] else "false"
            )
            self.settings.setValue(
                "default_section_numbering",
                "true" if vals["section_numbering"] else "false",
            )

            self.doc_options.update({
                "mainfont": vals["mainfont"],
                "fontsize": vals["fontsize"],
                "papersize": vals["papersize"],
                "margin_x": vals["margin_x"],
                "margin_y": vals["margin_y"],
                "linestretch": vals["linestretch"],
                "highlight_style": vals["highlight_style"],
                "page_numbers": vals["page_numbers"],
                "section_numbering": vals["section_numbering"],
            })
            self.cmb_mode.setCurrentText(vals["mode"])
            self.chk_toc.setChecked(vals["toc"])
            self.cmb_align.setCurrentText(vals["alignment"])

    def _collect_compile_options(self) -> dict:
        return {
            "toc": self.chk_toc.isChecked(),
            "toc_depth": self.doc_options["toc_depth"],
            "obsidian_mode": self.cmb_mode.currentText() == "Obsidian MD",
            "mainfont": self.doc_options["mainfont"],
            "codefont": self.doc_options["codefont"],
            "fontsize": f"{self.doc_options['fontsize']}pt",
            "alignment": self.cmb_align.currentText(),
            "papersize": self.doc_options["papersize"],
            "margin_x": self.doc_options["margin_x"],
            "margin_y": self.doc_options["margin_y"],
            "linestretch": self.doc_options["linestretch"],
            "highlight_style": self.doc_options["highlight_style"],
            "page_numbers": self.doc_options["page_numbers"],
            "section_numbering": self.doc_options["section_numbering"],
        }

    def _start_preview_compilation(self):
        if self.process.state() == QProcess.ProcessState.Running:
            return
        self._start_compilation(job_type="preview")

    def _start_typst_export(self):
        if not self.input_file:
            self._show_centered_message(
                "Missing File",
                "Please select an input markdown file first.",
                QMessageBox.Icon.Warning,
            )
            return

        default_typ = str(Path(self.input_file).with_suffix(".typ"))
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Typst Source", default_typ, "Typst Files (*.typ)"
        )
        if path:
            self._start_compilation(job_type="typst", custom_output=path)

    def _on_convert_clicked(self):
        if self.process.state() == QProcess.ProcessState.Running:
            self.user_canceled = True
            self.process.kill()
        else:
            self._start_compilation(job_type="pdf")

    def _clear_pdf_buffers(self):
        self.pdf_document.close()
        if hasattr(self, "active_pdf_buffer"):
            self.active_pdf_buffer.close()
            del self.active_pdf_buffer
        if hasattr(self, "active_pdf_data"):
            del self.active_pdf_data
        self._update_page_indicator()

    def _cleanup_temp_files(self):
        if self.current_tmp_dir and os.path.exists(self.current_tmp_dir):
            shutil.rmtree(self.current_tmp_dir, ignore_errors=True)
            self.current_tmp_dir = None

    def _set_controls_enabled(self, enabled: bool):
        self.btn_in.setEnabled(enabled)
        self.btn_out.setEnabled(enabled)
        self.chk_toc.setEnabled(enabled)
        self.chk_auto_preview.setEnabled(enabled)
        self.cmb_mode.setEnabled(enabled)
        self.cmb_align.setEnabled(enabled)
        self.btn_customize.setEnabled(enabled)
        self.btn_default_settings.setEnabled(enabled)
        self.btn_preview.setEnabled(enabled)
        self.btn_export_typ.setEnabled(enabled and bool(self.input_file))

    def _start_compilation(self, job_type: str, custom_output: str | None = None):
        try:
            if not self.input_file:
                self._show_centered_message(
                    "Missing File",
                    "Please select an input markdown file first.",
                    QMessageBox.Icon.Warning,
                )
                return

            if job_type == "pdf" and not self.output_file:
                self._show_centered_message(
                    "Missing Destination",
                    "Please specify where to save the final PDF.",
                    QMessageBox.Icon.Warning,
                )
                return

            self.auto_preview_timer.stop()
            self.console.clear()
            if job_type != "typst":
                self._clear_pdf_buffers()

            if job_type == "preview":
                target_output = self.preview_temp_pdf_path
                out_fmt = "pdf"
            elif job_type == "typst":
                target_output = custom_output or str(Path(self.input_file).with_suffix(".typ"))
                out_fmt = "typst"
            else:
                target_output = self.output_file
                out_fmt = "pdf"

            success, res, tmp_dir = self.compiler.prepare(
                self.input_file,
                target_output,
                self._collect_compile_options(),
                output_format=out_fmt,
            )
            if not success:
                self.console.append(str(res))
                return

            self.current_tmp_dir = tmp_dir
            self.active_job_type = job_type
            self.user_canceled = False

            self._set_controls_enabled(False)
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
        self._set_controls_enabled(True)
        self.btn_convert.setText("COMPILE TO PDF")
        self.btn_convert.setStyleSheet(
            "font-weight: bold; background-color: #0d6efd; color: white;"
        )
        self._update_action_states()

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

            if self.active_job_type != "preview":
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
        job = self.active_job_type

        if exit_status == QProcess.ExitStatus.NormalExit and exit_code == 0:
            if job == "typst":
                self.console.append("\n>>> TYPST EXPORT SUCCESSFUL <<<")
                self._show_centered_message(
                    "Success",
                    "Typst source file exported successfully.",
                    QMessageBox.Icon.Information,
                )
            else:
                self.console.append("\n>>> COMPILATION SUCCESSFUL <<<")
                try:
                    active_pdf = (
                        self.preview_temp_pdf_path if job == "preview" else self.output_file
                    )
                    self._clear_pdf_buffers()

                    pdf_bytes_data = Path(active_pdf).read_bytes()
                    self.active_pdf_data = QByteArray(pdf_bytes_data)
                    self.active_pdf_buffer = QBuffer(self.active_pdf_data)
                    self.active_pdf_buffer.open(QIODevice.OpenModeFlag.ReadOnly)

                    self.pdf_document.load(self.active_pdf_buffer)
                    self.pdf_view.setPageMode(QPdfView.PageMode.MultiPage)
                    self._fit_to_width()
                    self._update_page_indicator()
                except Exception as e:
                    self.console.append(f"\nFailed to load preview: {e}")

                if job == "pdf":
                    self._show_centered_message(
                        "Success",
                        "PDF exported and saved successfully.",
                        QMessageBox.Icon.Information,
                    )
        else:
            self.console.append("\n>>> COMPILATION FAILED OR CANCELED <<<")
            if job != "preview":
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

    def _update_page_indicator(self, *args):
        page_count = self.pdf_document.pageCount()
        if page_count <= 0:
            self.lbl_page.setText("Page 0 / 0")
            self.btn_prev_page.setEnabled(False)
            self.btn_next_page.setEnabled(False)
            return

        current = self.pdf_view.pageNavigator().currentPage()
        self.lbl_page.setText(f"Page {current + 1} / {page_count}")
        self.btn_prev_page.setEnabled(current > 0)
        self.btn_next_page.setEnabled(current < page_count - 1)

    def _prev_page(self):
        nav = self.pdf_view.pageNavigator()
        target = max(0, nav.currentPage() - 1)
        nav.jump(target, QPointF(0, 0))

    def _next_page(self):
        page_count = self.pdf_document.pageCount()
        nav = self.pdf_view.pageNavigator()
        target = min(max(0, page_count - 1), nav.currentPage() + 1)
        nav.jump(target, QPointF(0, 0))

    def _adjust_zoom(self, delta: float):
        if self.pdf_document.pageCount() <= 0:
            return
        new_zoom = max(0.5, min(3.0, self.pdf_view.zoomFactor() + delta))
        self.pdf_view.setZoomMode(QPdfView.ZoomMode.Custom)
        self.pdf_view.setZoomFactor(new_zoom)

    def _on_zoom_state_changed(self, *args):
        mode = self.pdf_view.zoomMode()
        if mode == QPdfView.ZoomMode.FitToWidth:
            self.lbl_zoom.setText("Fit Width")
        elif mode == QPdfView.ZoomMode.FitInView:
            self.lbl_zoom.setText("Fit View")
        else:
            factor = self.pdf_view.zoomFactor()
            self.lbl_zoom.setText(f"{int(factor * 100)}%")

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
        self.auto_preview_timer.stop()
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