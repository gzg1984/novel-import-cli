"""Pure chapter splitting implementation for the standalone CLI."""

from __future__ import annotations

import re
from dataclasses import dataclass


AVAILABLE_MODES = [
    "auto",
    "chapter_zh",
    "section_zh",
    "cn_numbered",
    "numbered",
    "chapter_en",
    "markdown",
    "separator",
    "heuristic_title",
    "fixed_size",
    "custom_regex",
    "manual_points",
]


@dataclass(frozen=True)
class SplitConfiguration:
    method: str = "auto"
    custom_regex: str | None = None
    split_points: list[int] | None = None
    fixed_size: int | None = None
    clean_mode: str | None = None


@dataclass
class Chapter:
    chapter_num: int
    title: str
    content: str
    word_count: int
    start_offset: int
    end_offset: int
    volume_num: int | None = None
    volume_title: str | None = None


@dataclass
class SplitResult:
    chapters: list[Chapter]
    matched_mode: str
    is_fallback: bool = False
    detected_genre: str = "novel"


_PATTERNS = [
    ("chapter_zh", re.compile(r"(?m)^[ \t]*(第[零〇一二三四五六七八九十百千0-9]+[章节回卷部篇][^\n]*|番外[ \t]*[^\n]*)")),
    ("section_zh", re.compile(r"(?m)^[ \t]*(第[零〇一二三四五六七八九十百千0-9]+(?:回|节|卷|幕|场|部)[^\n]*)")),
    ("cn_numbered", re.compile(r"(?m)^[ \t]*[一二三四五六七八九十百千]+[、.．][^\n]*")),
    ("numbered", re.compile(r"(?m)^[ \t]*\d{1,6}[.．、）)][ \t]*[^\n]*")),
    ("chapter_en", re.compile(r"(?im)^[ \t]*(chapter|part)[ \t]+\d+[^\n]*")),
    ("markdown", re.compile(r"(?m)^#{1,3}[ \t]+[^\n]+")),
    ("separator", re.compile(r"(?m)^[ \t]*(?:-{3,}|={3,}|[*#]{3,})[ \t]*$")),
]


def detect_genre(text: str) -> str:
    if not text.strip():
        return "novel"
    if len(text) < 3000 and "\n" not in text:
        return "essay"
    prose = len(re.findall(r"[。！？]", text))
    if prose == 0 and len(re.findall(r"[，、]", text)) > 20:
        return "poetry"
    return "novel"


def _fixed_size(text: str, target: int) -> list[Chapter]:
    if not text:
        return [Chapter(1, "全文", "", 0, 0, 0)]
    chapters: list[Chapter] = []
    start = 0
    index = 1
    while start < len(text):
        end = min(start + target, len(text))
        if end < len(text):
            newline = text.rfind("\n", start, end)
            if newline > start:
                end = newline + 1
        content = text[start:end].strip()
        chapters.append(Chapter(index, f"第{index}段", content, len(content), start, end))
        start = end
        index += 1
    return chapters


def _heuristic(text: str) -> list[Chapter] | None:
    candidates: list[tuple[int, str]] = []
    offset = 0
    for line in text.splitlines(keepends=True):
        clean = line.strip()
        if clean and len(clean) <= 30 and not clean.endswith("。"):
            candidates.append((offset, clean))
        offset += len(line)
    if len(candidates) < 2:
        return None
    return _split_matches(text, "heuristic_title", candidates)


def _split_matches(
    text: str,
    mode: str,
    matches: list[tuple[int, str]],
) -> list[Chapter]:
    matches = [(offset, title) for offset, title in matches if offset >= 0]
    matches = sorted(set(matches))
    if not matches:
        return [Chapter(1, "全文", text, len(text.strip()), 0, len(text))]

    first_offset = matches[0][0]
    if first_offset >= 100:
        prologue = text[:first_offset].strip()
        if prologue:
            base = [Chapter(1, "序章", prologue, len(prologue), 0, first_offset)]
            chapter_offset = 2
        else:
            base = []
            chapter_offset = 1
    else:
        base = []
        chapter_offset = 1

    result = list(base)
    for i, (offset, title) in enumerate(matches):
        next_offset = matches[i + 1][0] if i + 1 < len(matches) else len(text)
        newline = text.find("\n", offset, next_offset)
        content_start = newline + 1 if newline >= 0 else offset
        content = text[content_start:next_offset].strip()
        clean_title = title.strip()
        if mode == "chapter_zh":
            match = re.match(r"第[零〇一二三四五六七八九十百千0-9]+章\s*(.*)$", clean_title)
            if match:
                clean_title = match.group(1).strip() or clean_title
            match = re.match(r"第[零〇一二三四五六七八九十百千0-9]+部\s*(.*)$", clean_title)
            if match:
                clean_title = match.group(1).strip() or clean_title
        elif mode == "section_zh":
            clean_title = clean_title
        elif mode in ("cn_numbered", "numbered"):
            clean_title = re.sub(r"^\d{1,6}[.．、）)]\s*", "", clean_title)
            clean_title = re.sub(r"^[一二三四五六七八九十百千]+[、.．]\s*", "", clean_title)
        elif mode == "chapter_en":
            clean_title = re.sub(r"(?i)^(?:chapter|part)\s+\d+\s*", "", clean_title).strip() or clean_title
        elif mode == "markdown":
            clean_title = re.sub(r"^#{1,3}\s*", "", clean_title).strip() or "章节"
        if not clean_title:
            clean_title = f"第{i + 1}章"
        result.append(
            Chapter(
                chapter_num=chapter_offset + i,
                title=clean_title,
                content=content,
                word_count=len(content),
                start_offset=offset,
                end_offset=next_offset,
            )
        )
    return result


def split_text(text: str, config: SplitConfiguration) -> SplitResult:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    genre = detect_genre(text)

    if config.method in ("auto", ""):
        if genre in ("essay", "poetry") and len(text) < 3000:
            return SplitResult(
                [Chapter(1, "全文", text.strip(), len(text.strip()), 0, len(text))],
                f"genre_{genre}",
                False,
                genre,
            )

        candidates: list[tuple[int, str, re.Pattern[str]]] = []
        for priority, (mode, pattern) in enumerate(_PATTERNS):
            matches = list(pattern.finditer(text))
            if len(matches) >= 2:
                candidates.append((len(matches), mode, pattern))
        if candidates:
            mode_rank = {name: index for index, (name, _) in enumerate(_PATTERNS)}
            candidates.sort(key=lambda item: (-mode_rank[item[1]], -item[0]))
            mode = candidates[0][1]
            pattern = candidates[0][2]
            matches = [(m.start(), m.group(0).strip()) for m in pattern.finditer(text)]
            return SplitResult(_split_matches(text, mode, matches), mode, False, genre)

        heuristic = _heuristic(text)
        if heuristic:
            return SplitResult(heuristic, "heuristic_title", True, genre)
        target = config.fixed_size or 8000
        return SplitResult(_fixed_size(text, target), "fixed_size", True, genre)

    if config.method == "custom_regex":
        if not config.custom_regex:
            return SplitResult(
                [Chapter(1, "全文", text.strip(), len(text.strip()), 0, len(text))],
                "custom",
                False,
                genre,
            )
        pattern = re.compile(config.custom_regex, re.MULTILINE)
        matches = [(m.start(), m.group(0).strip()) for m in pattern.finditer(text)]
        if len(matches) >= 2:
            return SplitResult(_split_matches(text, "custom", matches), "custom", False, genre)
        return SplitResult(
            [Chapter(1, "全文", text.strip(), len(text.strip()), 0, len(text))],
            "custom",
            False,
            genre,
        )

    if config.method == "manual_points" and config.split_points:
        points = sorted(set(max(0, min(len(text), p)) for p in config.split_points))
        matches = [(p, text[p:text.find("\n", p) if text.find("\n", p) >= 0 else len(text)].strip()) for p in points]
        matches = [(p, title or f"第{i + 1}章") for i, (p, title) in enumerate(matches)]
        return SplitResult(_split_matches(text, "manual_points", matches), "manual_points", False, genre)

    if config.method == "fixed_size":
        target = config.fixed_size or 8000
        return SplitResult(_fixed_size(text, target), "fixed_size", False, genre)

    if config.method == "genre_no_split":
        return SplitResult(
            [Chapter(1, "全文", text.strip(), len(text.strip()), 0, len(text))],
            "genre_no_split",
            False,
            genre,
        )

    for mode, pattern in _PATTERNS:
        if mode == config.method:
            matches = [(m.start(), m.group(0).strip()) for m in pattern.finditer(text)]
            if len(matches) >= 2:
                return SplitResult(_split_matches(text, mode, matches), mode, False, genre)
            return SplitResult(
                [Chapter(1, "全文", text.strip(), len(text.strip()), 0, len(text))],
                mode,
                False,
                genre,
            )

    if config.method == "heuristic_title":
        chapters = _heuristic(text)
        if chapters:
            return SplitResult(chapters, "heuristic_title", False, genre)
        target = config.fixed_size or 8000
        return SplitResult(_fixed_size(text, target), "fixed_size", True, genre)

    raise ValueError(f"不支持的切分方式: {config.method}")
