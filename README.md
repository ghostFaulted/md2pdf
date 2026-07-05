# md2pdf — Markdown to PDF Converter

[![Python Version](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Framework](https://img.shields.io/badge/UI-PyQt6-darkgreen.svg)](https://www.riverbankcomputing.com/software/pyqt/)
[![Engine](https://img.shields.io/badge/Engine-Pandoc%20%2B%20XeLaTeX-orange.svg)](https://pandoc.org/)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

An elegant, asynchronous Windows GUI application designed to convert Obsidian-flavored Markdown files into publication-grade academic PDFs. Powered by PyQt6, Pandoc, and XeLaTeX, the application handles complex LaTeX math formulas, embeds, and specific Obsidian extensions natively.

---

## Key Features

- **Obsidian-Flavored Markdown Support**: 
  - Recursive and nested Obsidian Callouts (converted directly to LaTeX `tcolorbox` blocks).
  - Wikilinks processing (`[[Page Name]]` and `[[Page|Alias]]`).
  - Automatic resolution of Obsidian image embeds (`![[image.png]]`) using global vault path lookup.
- **Asynchronous Compilation Pipeline**: Heavy XeLaTeX compiling processes run inside an isolated `QProcess` background pipe, keeping the PyQt6 GUI responsive.
- **Interactive Live Preview**: Instant visual output powered by `QPdfView` with an integrated Ctrl + Mouse Wheel zoom.
- **Safe Windows File Locking Lockout**: Preview document rendering is executed through RAM memory buffers (`QBuffer` / `QByteArray`), bypassing standard Windows OS file access locks and permitting endless compile-overwrite cycles.
- **Intelligent Font & Alignment Customization**: Built-in font search interface allowing instant system-wide font selection, margin sizing, and output formatting.
- **Automatic Language Detection**: Robust character frequency-based analyzer mapping correct Babel hyphenation dictionaries for English, Ukrainian, and Russian.

---

## System Architecture

The following block diagram represents the execution pipeline:

```
[ Obsidian Markdown ] ──> [ Preprocessor ] ──> [ Pandoc Engine ] ──> [ XeLaTeX Backend ] ──> [ RAM Buffer ] ──> [ Safe QPdfView Preview ]
```

---

## System Requirements

Before running the application, ensure the following system-level CLI binaries are installed on your machine and appended to your system `PATH`:

1. **Pandoc** (Universal markup converter)
   ```powershell
   winget install JohnMacFarlane.Pandoc
   ```
2. **XeLaTeX / MiKTeX** (LaTeX typesetting engine and packages)
   ```powershell
   winget install MiKTeX.MiKTeX
   ```

---

## Installation & Setup

1. Clone this repository to your local machine:
   ```bash
   git clone https://github.com/ghostFaulted/md2pdf.git
   cd md2pdf
   ```

2. Setup virtual environment and activate it:
   ```bash
   python -m venv venv
   # On Windows:
   venv\Scripts\activate
   ```

3. Install required Python packages:
   ```bash
   pip install -r requirements.txt
   ```

4. Run the application:
   ```bash
   python main.py
   ```

---

## File Structure

```text
ghostfaulted-md2pdf/
├── main.py                 # Application entrypoint & dependency checker
├── requirements.txt        # Python pip dependencies
├── core/
│   ├── compiler.py         # Asynchronous compiler wrapper (Pandoc & XeLaTeX executor)
│   ├── preprocessor.py     # Obsidian markdown parser & syntax converter
│   └── system_check.py     # Checks presence of system requirements in PATH
├── gui/
│   ├── dialogs.py          # Customize & default settings forms with font-search
│   ├── safe_pdf_view.py    # PyQt6 QPdfView safe implementation (prevents resize crashes)
│   └── window.py           # Core MainWindow interface and process controller
└── templates/
    └── academic.tex        # LaTeX document template (with tcolorbox & babel)
```

---

## Usage Guide

1. **Select Markdown File**: Use the `Browse .md` button or drag-and-drop your `.md` file directly into the application window.
2. **Select Output Location**: The application automatically points output path next to the input file, but you can alter it using `Save As .pdf`.
3. **Customize Formatting**: Configure fonts, alignments, and Table of Contents (TOC) generation inside the options panels.
4. **Compile**:
   - Press **PREVIEW** to trigger a compilation process rendering output in the right-side layout.
   - Press **COMPILE TO PDF** to compile the document directly to its final output file.

---

## Troubleshooting & Common Mistakes

- **XeLaTeX Output: Font Not Found**: If compilation fails with font loading errors, open **Customize...** and select a font actually installed in your Windows system.
- **Missing CLI Tools**: Ensure you restarted your terminal / IDE after installing Pandoc or MiKTeX, as Windows needs to refresh its environment variables (`PATH`) to detect them.

---

## License

Distributed under the MIT License. See `LICENSE` for more information.