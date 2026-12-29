import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .preprocessor import ObsidianPreprocessor


def detect_language(raw_text: str) -> str:
    """
    Detect document language and return an ISO 639-1 code for Typst.
    """
    text_lower = raw_text.lower()

    ua_markers = sum(text_lower.count(c) for c in "іїєґ")
    ru_markers = sum(text_lower.count(c) for c in "ыэъё")
    cyrillic_count = sum(1 for c in text_lower if 1024 <= ord(c) <= 1279)

    if cyrillic_count == 0:
        return "en"

    if ua_markers > 0 and ua_markers >= ru_markers:
        return "uk"
    if ru_markers > 0 and ru_markers > ua_markers:
        return "ru"
    return "uk"


class MarkdownCompiler:
    def __init__(self):
        try:
            if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
                self.base_dir = Path(sys._MEIPASS)
            else:
                self.base_dir = Path(__file__).resolve().parent.parent
        except Exception:
            self.base_dir = Path(os.getcwd())

        self.template_path = self.base_dir / "templates" / "academic.typst"

    def prepare(
        self, input_path: str, output_path: str, options: Dict[str, Any]
    ) -> Tuple[bool, List[str] | str, Optional[str]]:
        input_file = Path(input_path)
        if not input_file.exists():
            return False, f"Error: Input file not found at {input_path}", None

        if not self.template_path.exists():
            return False, f"Error: Template not found at {self.template_path}", None

        work_dir = input_file.parent.resolve()
        obsidian_mode = options.get("obsidian_mode", True)
        vault_root: Optional[Path] = None

        try:
            with open(input_file, "r", encoding="utf-8", errors="replace") as f:
                raw_text = f.read()

            if obsidian_mode:
                preprocessor = ObsidianPreprocessor(work_dir)
                vault_root = preprocessor.vault_root
                processed_text = preprocessor.process(raw_text)
                input_format = "markdown+hard_line_breaks"
            else:
                processed_text = raw_text
                input_format = "markdown"
        except Exception as e:
            return False, f"Preprocessing failed: {e}", None

        # Pandoc creates temporary media-* dirs in CWD for Typst; isolate per run
        tmp_dir = tempfile.mkdtemp(prefix="md2pdf_")
        tmp_md_path = Path(tmp_dir) / "input.md"

        try:
            with open(tmp_md_path, "w", encoding="utf-8") as tmp_file:
                tmp_file.write(processed_text)

            lang = detect_language(raw_text)

            resource_paths = [str(work_dir)]
            if vault_root and vault_root != work_dir:
                resource_paths.append(str(vault_root))
            resource_arg = os.pathsep.join(resource_paths)

            cmd = [
                "pandoc",
                "-f", input_format,
                str(tmp_md_path),
                "-o", str(Path(output_path).resolve()),
                "--pdf-engine=typst",
                f"--template={self.template_path}",
                f"--resource-path={resource_arg}",
                "--syntax-highlighting=tango",
                "-V", f"lang={lang}",
            ]

            align_map = {
                "Justified": "justified",
                "Align Left": "left",
                "Center": "center",
                "Align Right": "right",
            }
            alignment = align_map.get(options.get("alignment", "Justified"), "justified")
            if alignment != "justified":
                cmd.extend(["-V", f"alignment-{alignment}=true"])
                cmd.extend(["-V", f"alignment={alignment}"])

            if options.get("toc", False):
                cmd.append("--toc")
            if options.get("mainfont"):
                cmd.extend(["-V", f"mainfont={options['mainfont']}"])
            if options.get("fontsize"):
                cmd.extend(["-V", f"fontsize={options['fontsize']}"])

            return True, cmd, tmp_dir
        except Exception as e:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            return False, f"Unexpected preparation error: {e}", None