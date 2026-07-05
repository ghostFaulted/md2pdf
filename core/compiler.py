import os
import sys
import tempfile
import subprocess
import traceback
from pathlib import Path
from typing import Tuple, Dict, List, Optional

from .preprocessor import ObsidianPreprocessor


def detect_language(raw_text: str) -> str:
    text_lower = raw_text.lower()
    
    ua_markers = sum(text_lower.count(c) for c in "іїєґ")
    ru_markers = sum(text_lower.count(c) for c in "ыэъё")
    
    cyrillic_count = sum(1 for c in text_lower if 1024 <= ord(c) <= 1279)
    
    if cyrillic_count == 0:
        return "english"
        
    if ua_markers > 0 and ua_markers >= ru_markers:
        return "ukrainian"
    elif ru_markers > 0 and ru_markers > ua_markers:
        return "russian"
    else:
        return "ukrainian"


class MarkdownCompiler:
    def __init__(self):
        try:
            if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
                self.base_dir = Path(sys._MEIPASS)
            else:
                self.base_dir = Path(__file__).resolve().parent.parent
        except Exception:
            self.base_dir = Path(os.getcwd())
            
        self.template_path = self.base_dir / "templates" / "academic.tex"

    def prepare(self, input_path: str, output_path: str, options: Dict[str, bool]) -> Tuple[bool, List[str] | str, Optional[str]]:
        input_file = Path(input_path)
        if not input_file.exists():
            return False, f"Error: Input file not found at {input_path}", None

        if not self.template_path.exists():
            return False, f"Error: Template not found at {self.template_path}", None

        work_dir = input_file.parent
        obsidian_mode = options.get("obsidian_mode", True)

        try:
            with open(input_file, 'r', encoding='utf-8', errors='replace') as f:
                raw_text = f.read()
            
            if obsidian_mode:
                preprocessor = ObsidianPreprocessor(work_dir)
                processed_text = preprocessor.process(raw_text)
                input_format = "markdown+hard_line_breaks"
            else:
                processed_text = raw_text
                input_format = "markdown"
                
        except Exception as e:
            return False, f"Preprocessing failed: {str(e)}", None

        tmp_fd, tmp_path = tempfile.mkstemp(suffix=".md", text=True)
        fd_closed = False
        
        try:
            with os.fdopen(tmp_fd, 'w', encoding='utf-8') as tmp_file:
                tmp_file.write(processed_text)
            
            fd_closed = True 

            lang = detect_language(raw_text)

            cmd = [
                "pandoc",
                "-f", input_format,
                tmp_path,
                "-o", output_path,
                "--pdf-engine=xelatex",
                f"--template={str(self.template_path)}",
                f"--resource-path={str(work_dir)}",
                "--syntax-highlighting=tango",
                "-V", f"lang={lang}"
            ]
            
            align_map = {
                "Justified": "justified",
                "Align Left": "left",
                "Center": "center",
                "Align Right": "right"
            }
            raw_alignment = options.get("alignment", "Justified")
            alignment = align_map.get(raw_alignment, "justified")
            
            if alignment != "justified":
                cmd.extend(["-V", f"alignment-{alignment}=true"])
                cmd.extend(["-V", f"alignment={alignment}"])

            if options.get("toc", False):
                cmd.append("--toc")
            if options.get("mainfont"):
                cmd.extend(["-V", f"mainfont={options['mainfont']}"])
            if options.get("fontsize"):
                cmd.extend(["-V", f"fontsize={options['fontsize']}"])

            return True, cmd, tmp_path

        except Exception as e:
            if not fd_closed:
                try:
                    os.close(tmp_fd)
                except Exception:
                    pass
            
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass
            return False, f"Unexpected preparation error: {str(e)}", None