import os
import re
from pathlib import Path


class ObsidianPreprocessor:
    VALID_CALLOUTS = {
        "note": "note",
        "abstract": "abstract",
        "summary": "abstract",
        "tldr": "abstract",
        "info": "info",
        "todo": "todo",
        "tip": "tip",
        "hint": "tip",
        "important": "tip",
        "success": "success",
        "check": "success",
        "done": "success",
        "question": "question",
        "help": "question",
        "faq": "question",
        "warning": "warning",
        "caution": "warning",
        "attention": "warning",
        "failure": "failure",
        "fail": "failure",
        "missing": "failure",
        "danger": "danger",
        "error": "danger",
        "bug": "bug",
        "example": "example",
        "quote": "quote",
        "cite": "quote",
    }

    IMAGE_EXTENSIONS = {
        ".png", ".jpg", ".jpeg", ".gif", ".webp",
        ".svg", ".bmp", ".pdf", ".tif", ".tiff", ".avif",
    }

    MAX_EMBED_DEPTH = 3

    def __init__(self, base_dir: str | Path):
        self.base_dir = Path(base_dir).resolve()
        self.vault_root = self._find_vault_root()
        self._vault_files_cache: list[Path] | None = None
        self._vault_by_name: dict[str, Path] = {}

    def process(
        self,
        text: str,
        _depth: int = 0,
        _seen_notes: set[Path] | None = None,
        _current_file: Path | None = None,
    ) -> str:
        seen = set(_seen_notes) if _seen_notes else set()
        if _current_file is not None:
            seen.add(_current_file.resolve())

        frontmatter, body = self._split_frontmatter(text)
        body = self._strip_comments(body)
        body = self._normalize_headings(body)
        body = self._strip_block_ids(body)
        body = self._process_embeds(body, depth=_depth, seen_notes=seen)
        body = self._process_standard_images(body)
        body = self._process_wikilinks(body)
        body = self._process_highlights(body)
        body = self._process_callouts_recursive(body)
        return frontmatter + body

    @staticmethod
    def _split_frontmatter(text: str) -> tuple[str, str]:
        m = re.match(r"^(---\r?\n.*?\r?\n---\r?\n)", text, flags=re.DOTALL)
        if m:
            return m.group(1), text[m.end():]
        return "", text

    def _find_vault_root(self) -> Path | None:
        curr = self.base_dir.resolve()
        for parent in [curr] + list(curr.parents):
            if (parent / ".obsidian").is_dir():
                return parent
        return None

    def _ensure_vault_cache(self) -> None:
        if self._vault_files_cache is not None:
            return

        self._vault_files_cache = []
        self._vault_by_name = {}
        if not self.vault_root:
            return

        try:
            for root, dirs, files in os.walk(self.vault_root):
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                for file in files:
                    p = (Path(root) / file).resolve()
                    self._vault_files_cache.append(p)
                    self._vault_by_name.setdefault(file.lower(), p)
        except OSError:
            pass

    def _find_vault_file(self, raw_target: str, append_md: bool = False) -> Path | None:
        cleaned = raw_target.strip().strip("<>").replace("\\", "/")
        if not cleaned:
            return None

        candidates = [cleaned]
        if append_md and Path(cleaned).suffix == "":
            candidates.append(f"{cleaned}.md")

        # 1. Relative to current document directory
        for cand in candidates:
            local_path = (self.base_dir / cand).resolve()
            if local_path.is_file():
                return local_path

        # 2. Relative to vault root
        if self.vault_root:
            for cand in candidates:
                vault_path = (self.vault_root / cand).resolve()
                if vault_path.is_file():
                    return vault_path

            # 3. Vault suffix match, then basename fallback
            self._ensure_vault_cache()
            lower_cands = [c.lower() for c in candidates]
            for file_path in self._vault_files_cache or []:
                rel_posix = file_path.relative_to(self.vault_root).as_posix().lower()
                if any(rel_posix == c or rel_posix.endswith("/" + c) for c in lower_cands):
                    return file_path
            for cand in lower_cands:
                name = Path(cand).name
                if name in self._vault_by_name:
                    return self._vault_by_name[name]

        return None

    def _resolve_image_path(self, img_name: str) -> str:
        found = self._find_vault_file(img_name, append_md=False)
        if found is not None:
            return found.as_posix()
        # Typst 0.15+ requires forward slashes in paths
        return img_name.strip().strip("<>").replace("\\", "/")

    @staticmethod
    def _escape_typst_string(text: str) -> str:
        return text.replace("\\", "\\\\").replace('"', '\\"')

    @staticmethod
    def _update_fence_state(line: str, active_fence: str | None) -> str | None:
        m = re.match(r"^\s{0,3}(`{3,}|~{3,})", line)
        if not m:
            return active_fence
        marker = m.group(1)
        if active_fence is None:
            return marker
        if marker[0] == active_fence[0] and len(marker) >= len(active_fence):
            return None
        return active_fence

    def _transform_outside_code(self, text: str, fn) -> str:
        """
        Apply a transformation function only to segments outside fenced code blocks
        and inline code spans.
        """
        lines = text.splitlines(keepends=True)
        result_parts: list[str] = []
        active_fence: str | None = None
        buffer: list[str] = []

        def flush_buffer() -> None:
            if not buffer:
                return
            chunk = "".join(buffer)
            buffer.clear()
            # Split by inline code spans while keeping delimiters
            segments = re.split(r"(`+[^`]*?`+)", chunk)
            for idx, seg in enumerate(segments):
                if idx % 2 == 1:
                    result_parts.append(seg)
                else:
                    result_parts.append(fn(seg))

        for line in lines:
            next_fence = self._update_fence_state(line, active_fence)
            if active_fence is not None or next_fence != active_fence:
                flush_buffer()
                active_fence = next_fence
                result_parts.append(line)
            else:
                buffer.append(line)

        flush_buffer()
        return "".join(result_parts)

    def _strip_comments(self, text: str) -> str:
        return self._transform_outside_code(
            text,
            lambda seg: re.sub(r"%%.*?%%", "", seg, flags=re.DOTALL),
        )

    def _process_highlights(self, text: str) -> str:
        def repl_seg(seg: str) -> str:
            return re.sub(
                r"==(?=\S)(.+?)(?<=\S)==",
                lambda m: f"`#highlight[`{{=typst}}{m.group(1)}`]`{{=typst}}",
                seg,
            )

        return self._transform_outside_code(text, repl_seg)

    def _strip_block_ids(self, text: str) -> str:
        lines = text.splitlines()
        out = []
        active_fence = None
        in_display_math = False
        block_id_re = re.compile(r"[ \t]+\^[A-Za-z0-9-]{2,}[ \t]*$")

        for line in lines:
            next_fence = self._update_fence_state(line, active_fence)
            if active_fence is not None or next_fence != active_fence:
                active_fence = next_fence
                out.append(line)
                continue

            if line.strip().startswith("$$"):
                if line.strip() == "$$" or line.count("$$") % 2 == 1:
                    in_display_math = not in_display_math
                out.append(line)
                continue

            if in_display_math:
                out.append(line)
                continue

            out.append(block_id_re.sub("", line))

        return "\n".join(out)

    def _normalize_headings(self, text: str) -> str:
        lines = text.splitlines()
        out = []
        active_fence = None
        heading_re = re.compile(r"^#{1,6}\s")

        for idx, line in enumerate(lines):
            next_fence = self._update_fence_state(line, active_fence)
            if active_fence is not None or next_fence != active_fence:
                active_fence = next_fence
                out.append(line)
                continue

            is_heading = bool(heading_re.match(line))
            if is_heading and out and out[-1].strip() != "":
                out.append("")
            out.append(line)
            if is_heading and idx + 1 < len(lines) and lines[idx + 1].strip() != "":
                out.append("")

        return "\n".join(out)

    @staticmethod
    def _extract_heading_section(md_text: str, target_heading: str) -> str:
        lines = md_text.splitlines()
        target_norm = target_heading.strip().lower()
        start_idx = None
        start_level = None

        for idx, line in enumerate(lines):
            m = re.match(r"^(#{1,6})\s+(.*)$", line)
            if not m:
                continue
            level = len(m.group(1))
            title = m.group(2).strip().lower()
            if start_idx is None:
                if title == target_norm:
                    start_idx = idx
                    start_level = level
            elif level <= start_level:
                return "\n".join(lines[start_idx:idx])

        if start_idx is not None:
            return "\n".join(lines[start_idx:])
        return md_text

    def _process_embeds(self, text: str, depth: int, seen_notes: set[Path]) -> str:
        def repl(m: re.Match) -> str:
            inner = m.group(1)
            parts = inner.split("|")
            raw_target = parts[0].strip()
            meta_parts = [p.strip() for p in parts[1:]]

            target_path_str, _, anchor = raw_target.partition("#")
            target_path_str = target_path_str.strip()
            anchor = anchor.strip()
            suffix = Path(target_path_str).suffix.lower()

            # Image / PDF attachment embed
            if suffix in self.IMAGE_EXTENSIONS:
                resolved_path = self._resolve_image_path(target_path_str)
                alt = target_path_str
                width = None

                for part in meta_parts:
                    if part.isdigit():
                        width = part
                    elif re.match(r"^\d+x\d+$", part):
                        width = part.split("x")[0]
                    else:
                        alt = part

                if width:
                    return f"![{alt}](<{resolved_path}>){{width={width}px}}"
                return f"![{alt}](<{resolved_path}>)"

            # Markdown note transclusion
            if depth >= self.MAX_EMBED_DEPTH:
                return target_path_str or anchor

            note_path = self._find_vault_file(target_path_str, append_md=True) if target_path_str else None
            if note_path and note_path.suffix.lower() == ".md" and note_path not in seen_notes:
                try:
                    raw_note = note_path.read_text(encoding="utf-8", errors="replace")
                    _, note_body = self._split_frontmatter(raw_note)
                    if anchor and not anchor.startswith("^"):
                        note_body = self._extract_heading_section(note_body, anchor)
                    sub_processor = ObsidianPreprocessor(note_path.parent)
                    if self.vault_root:
                        sub_processor.vault_root = self.vault_root
                        sub_processor._vault_files_cache = self._vault_files_cache
                        sub_processor._vault_by_name = self._vault_by_name
                    rendered = sub_processor.process(
                        note_body,
                        _depth=depth + 1,
                        _seen_notes=seen_notes,
                        _current_file=note_path,
                    )
                    return f"\n\n{rendered}\n\n"
                except OSError:
                    pass

            return meta_parts[0] if meta_parts else (target_path_str or anchor)

        return self._transform_outside_code(
            text,
            lambda seg: re.sub(r"!\[\[([^\]]+)\]\]", repl, seg),
        )

    def _process_standard_images(self, text: str) -> str:
        def repl(m: re.Match) -> str:
            alt = m.group("alt")
            img_path = m.group("path").strip().strip("<>")

            if img_path.startswith(("http://", "https://", "ftp://")):
                return m.group(0)

            resolved_path = self._resolve_image_path(img_path)
            return f"![{alt}](<{resolved_path}>)"

        return self._transform_outside_code(
            text,
            lambda seg: re.sub(r"!\[(?P<alt>.*?)\]\((?P<path>[^)]+)\)", repl, seg),
        )

    def _process_wikilinks(self, text: str) -> str:
        def repl_seg(seg: str) -> str:
            # [[#Heading|Alias]] or [[Note#Heading|Alias]] -> Alias
            seg = re.sub(r"\[\[[^\]|]*\|([^\]]+)\]\]", r"\1", seg)
            # [[#Heading]] -> Heading
            seg = re.sub(r"\[\[#([^\]]+)\]\]", r"\1", seg)
            # [[Note#Heading]] or [[Note]] -> Note
            seg = re.sub(r"\[\[([^\]|#]+)(?:#[^\]]*)?\]\]", r"\1", seg)
            return seg

        return self._transform_outside_code(text, repl_seg)

    def _process_callouts_recursive(self, text: str) -> str:
        lines = text.splitlines()
        processed_lines = []
        i = 0
        n = len(lines)
        active_fence = None

        while i < n:
            line = lines[i]
            next_fence = self._update_fence_state(line, active_fence)
            if active_fence is not None or next_fence != active_fence:
                active_fence = next_fence
                processed_lines.append(line)
                i += 1
                continue

            # Support optional Obsidian fold indicators (+/-) after callout type
            m_start = re.match(
                r"^\s{0,3}>\s*\[!(?P<type>[a-zA-Z-]+)\][+-]?\s*(?P<title>.*)?", line
            )

            if m_start:
                raw_type = m_start.group("type").lower()
                c_type = self.VALID_CALLOUTS.get(raw_type, "default")

                title_text = m_start.group("title").strip() if m_start.group("title") else ""
                callout_title = title_text if title_text else raw_type.capitalize()

                callout_lines = []
                i += 1

                while i < n:
                    next_line = lines[i]
                    m_cont = re.match(r"^\s{0,3}>\s?(?P<content>.*)", next_line)

                    if m_cont:
                        callout_lines.append(m_cont.group("content"))
                        i += 1
                    elif next_line.strip() == "":
                        peek_index = i + 1
                        blockquote_continues = False
                        while peek_index < n:
                            peek_line = lines[peek_index]
                            if re.match(r"^\s{0,3}>\s?.*", peek_line):
                                blockquote_continues = True
                                break
                            elif peek_line.strip() == "":
                                peek_index += 1
                            else:
                                break

                        if blockquote_continues:
                            for _ in range(peek_index - i):
                                callout_lines.append("")
                            i = peek_index
                        else:
                            break
                    else:
                        break

                cleaned_content = "\n".join(callout_lines)
                processed_content = self._process_callouts_recursive(cleaned_content)
                safe_title = self._escape_typst_string(callout_title)

                processed_lines.extend([
                    "",
                    "```{=typst}",
                    f'#obscallout("{c_type}", "{safe_title}")[',
                    "```",
                    "",
                    processed_content,
                    "",
                    "```{=typst}",
                    "]",
                    "```",
                    "",
                ])
            else:
                processed_lines.append(line)
                i += 1

        return "\n".join(processed_lines)