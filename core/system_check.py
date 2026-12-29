import os
import platform
import shutil
import subprocess
from typing import Dict, Tuple


def _get_install_hint(tool: str) -> str:
    system = platform.system()
    if system == "Windows":
        hints = {
            "pandoc": "winget install --id JohnMacFarlane.Pandoc -e",
            "typst": "winget install --id Typst.Typst -e",
        }
    elif system == "Linux":
        hints = {
            "pandoc": "sudo dnf install pandoc  (or your distro package manager)",
            "typst": "sudo dnf copr enable claaj/typst && sudo dnf install typst  (or GitHub release binary in ~/.local/bin)",
        }
    elif system == "Darwin":
        hints = {
            "pandoc": "brew install pandoc",
            "typst": "brew install typst",
        }
    else:
        hints = {
            "pandoc": "https://pandoc.org/installing.html",
            "typst": "https://github.com/typst/typst/releases",
        }
    return hints.get(tool, "")


def check_dependencies() -> Tuple[bool, Dict[str, bool], str]:
    dependencies = {
        "pandoc": shutil.which("pandoc") is not None,
        "typst": shutil.which("typst") is not None,
    }

    missing_tools = [tool for tool, installed in dependencies.items() if not installed]

    if missing_tools:
        lines = [f"Missing required system tools: {', '.join(missing_tools)}."]
        for tool in missing_tools:
            lines.append(f"- {tool}: install via `{_get_install_hint(tool)}`")
        return False, dependencies, "\n".join(lines)

    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    for tool in dependencies:
        try:
            subprocess.run(
                [tool, "--version"],
                capture_output=True,
                text=True,
                check=True,
                creationflags=creationflags,
            )
        except (subprocess.SubprocessError, OSError):
            return (
                False,
                dependencies,
                f"'{tool}' executable was found in PATH, but failed to execute. Check permissions.",
            )

    return True, dependencies, ""