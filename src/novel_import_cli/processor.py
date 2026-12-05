"""Two-step probe/split processor and on-disk artifact store."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from .artifact import ArtifactError, ensure_artifact_dir, remove_old_split_artifacts, write_json
from .encoding import decode_normalized, detect_encoding
from .splitter import AVAILABLE_MODES, Chapter, SplitConfiguration, SplitResult, split_text


PROTOCOL_VERSION = "1"


def diagnosis_for(result: SplitResult) -> dict[str, str]:
    chapters = result.chapters
    if not chapters:
        tag = "SINGLE_HUGE_CHAPTER"
        message = "未检测到章节"
        user_message = "未能识别章节"
        suggestion = "尝试固定字数切分或手动标记"
    elif len(chapters) == 1 and chapters[0].word_count > 30000:
        tag = "SINGLE_HUGE_CHAPTER"
        message = "整篇仅识别为一个超过 30000 字的章节"
        user_message = "整本书被识别为一个章节，可能需要选择其他切分方式"
        suggestion = "建议使用按字数切分"
    elif len(chapters) < 5 and sum(ch.word_count for ch in chapters) > 100000:
        tag = "HEADING_TOO_SPARSE"
        message = "章节数量较少"
        user_message = "检测到的章节较少，可能遗漏部分章节"
        suggestion = "尝试切换切分模式或自定义正则"
    else:
        avg = sum(ch.word_count for ch in chapters) / len(chapters)
        if avg < 500 and len(chapters) > 10:
            tag = "HEADING_TOO_DENSE"
            message = "章节平均字数过低"
            user_message = "检测到的章节过多，可能误识别正文为标题"
            suggestion = "建议切换其他切分方式"
        else:
            tag = "OK"
            message = "章节切分正常"
            user_message = "章节切分正常"
            suggestion = ""
    return {
        "tag": tag,
        "message": message,
        "user_message": user_message,
        "suggestion": suggestion,
        "technical_detail": f"matched_mode={result.matched_mode}",
    }


def classify_suspect(chapter: Chapter, index: int, total: int) -> tuple[bool, str]:
    title = chapter.title.replace(" ", "").replace("\u3000", "")
    strong = ("目录", "版权页", "出版", "作者简介", "封面", "广告")
    for keyword in strong:
        if keyword in title:
            return True, f"标题包含疑似元数据关键词: {keyword}"

    boundary = index in (0, total - 1)
    if boundary and chapter.word_count < 500:
        dialogue_markers = sum(line.count("说") for line in chapter.content.splitlines())
        nonempty_lines = sum(bool(line.strip()) for line in chapter.content.splitlines())
        if nonempty_lines > 0 and dialogue_markers / nonempty_lines < 0.2:
            return True, "边界章节极短且无明显对话"
    return False, ""


class ArtifactStore:
    def __init__(self, artifact_dir: str | Path) -> None:
        self.dir = ensure_artifact_dir(artifact_dir)

    def import_original(self, original: str | Path) -> dict[str, Any]:
        original_path = Path(original).expanduser().resolve()
        if not original_path.is_file():
            raise ArtifactError(f"原始文件不存在: {original_path}")
        suffix = original_path.suffix.lower()
        if suffix not in (".txt", ".md"):
            raise ArtifactError("只支持 .txt 和 .md 原始文件")

        destination = self.dir / f"original{suffix}"
        raw = original_path.read_bytes()
        if len(raw) == 0:
            raise ArtifactError("原始文件为空")
        destination.write_bytes(raw)
        return {
            "path": destination,
            "raw": raw,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "size": len(raw),
        }


class NovelImportProcessor:
    def __init__(self, artifact_dir: str | Path) -> None:
        self.store = ArtifactStore(artifact_dir)
        self.dir = self.store.dir

    def probe(self, original: str | Path) -> dict[str, Any]:
        imported = self.store.import_original(original)
        raw = imported["raw"]

        encoding = detect_encoding(raw)
        text = decode_normalized(raw, encoding.encoding)
        normalized_path = self.dir / "normalized.txt"
        normalized_path.write_text(text, encoding="utf-8")

        genre_probe = SplitConfiguration(method="auto")
        preview = split_text(text, genre_probe)
        recommended_method = (
            "genre_no_split"
            if preview.detected_genre in ("essay", "poetry")
            else preview.matched_mode
        )
        alternatives = [
            {"method": mode, "custom_regex": None, "split_points": None, "fixed_size": None}
            for mode in AVAILABLE_MODES
            if mode not in ("auto", recommended_method)
        ][-8:]

        warnings = list(encoding.warnings)
        if len(text) > 100_000_000:
            warnings.append("文本超过 100 MB，建议使用流式切分和分批入库")

        result = {
            "protocol_version": PROTOCOL_VERSION,
            "status": "ok",
            "import_id": self.dir.name,
            "original_sha256": imported["sha256"],
            "original_size": imported["size"],
            "normalized_text_path": str(normalized_path),
            "detected_encoding": encoding.encoding,
            "encoding_confidence": encoding.confidence,
            "encoding_candidates": encoding.candidates,
            "detected_genre": preview.detected_genre,
            "recommended_split": {
                "method": recommended_method,
                "custom_regex": None,
                "split_points": None,
                "fixed_size": None,
            },
            "alternative_splits": alternatives,
            "warnings": warnings,
            "matched_mode_preview": preview.matched_mode,
        }
        write_json(self.dir / "encoding.json", {
            "protocol_version": PROTOCOL_VERSION,
            "status": "ok",
            "detected_encoding": encoding.encoding,
            "encoding_confidence": encoding.confidence,
            "encoding_candidates": encoding.candidates,
            "warnings": warnings,
        })
        write_json(self.dir / "probe.json", result)
        return result

    def split(
        self,
        config: SplitConfiguration,
        result_path: str | Path | None = None,
    ) -> dict[str, Any]:
        normalized_path = self.dir / "normalized.txt"
        if not normalized_path.is_file():
            raise ArtifactError("缺少规范化文本，请先执行 probe")
        text = normalized_path.read_text(encoding="utf-8")
        split_result = split_text(text, config)
        remove_old_split_artifacts(self.dir)

        chapters_dir = self.dir / "chapters"
        chapters_dir.mkdir(parents=True, exist_ok=True)
        chapters: list[dict[str, Any]] = []
        total_words = 0

        for index, chapter in enumerate(split_result.chapters):
            is_suspect, suspect_reason = classify_suspect(
                chapter,
                index,
                len(split_result.chapters),
            )
            artifact_path = chapters_dir / f"{chapter.chapter_num:06d}.json"
            chapter_data = {
                "chapter_num": chapter.chapter_num,
                "title": chapter.title,
                "content": chapter.content,
                "word_count": chapter.word_count,
                "start_offset": chapter.start_offset,
                "end_offset": chapter.end_offset,
                "volume_num": chapter.volume_num,
                "volume_title": chapter.volume_title,
            }
            write_json(artifact_path, chapter_data)
            preview = chapter.content[:100].replace("\n", " ").strip()
            chapters.append({
                "chapter_num": chapter.chapter_num,
                "title": chapter.title,
                "word_count": chapter.word_count,
                "start_offset": chapter.start_offset,
                "end_offset": chapter.end_offset,
                "is_suspect": is_suspect,
                "suspect_reason": suspect_reason,
                "content_preview": preview,
                "artifact": str(artifact_path.relative_to(self.dir)),
            })
            total_words += chapter.word_count

        diagnosis = diagnosis_for(split_result)
        warnings: list[str] = []
        suspect_count = sum(1 for ch in chapters if ch["is_suspect"])
        if suspect_count:
            warnings.append(f"检测到 {suspect_count} 个疑似非正文章节")
        if split_result.is_fallback:
            warnings.append("未匹配到稳定章节标题，已使用回退切分")

        result = {
            "protocol_version": PROTOCOL_VERSION,
            "status": "ok",
            "matched_mode": split_result.matched_mode,
            "is_fallback": split_result.is_fallback,
            "detected_genre": split_result.detected_genre,
            "diagnosis": diagnosis,
            "chapters": chapters,
            "warnings": warnings,
            "total_chapters": len(chapters),
            "total_words": total_words,
        }
        output = Path(result_path) if result_path else self.dir / "split.json"
        write_json(output, result)
        if output.resolve() != (self.dir / "split.json").resolve():
            write_json(self.dir / "split.json", result)
        return result

    def clean(self, mode: str = "conservative") -> dict[str, Any]:
        normalized_path = self.dir / "normalized.txt"
        if not normalized_path.is_file():
            raise ArtifactError("缺少规范化文本，请先执行 probe")
        if mode not in ("conservative", "aggressive"):
            raise ArtifactError("clean mode 必须是 conservative 或 aggressive")
        text = normalized_path.read_text(encoding="utf-8")
        lines = text.split("\n")
        removed: list[int] = []
        cleaned_lines: list[str] = []
        threshold = 0.8 if mode == "conservative" else 0.0

        for line_num, line in enumerate(lines, start=1):
            confidence = 0.0
            if re.search(r"https?://|www\.", line, re.I):
                confidence = 0.95
            elif re.search(r"(公众号|关注|扫码|广告|推广)", line):
                confidence = 0.85
            elif re.match(r"^[\-=*]{3,}$", line.strip()):
                confidence = 0.65
            if confidence >= threshold:
                removed.append(line_num)
            else:
                cleaned_lines.append(line)

        cleaned = "\n".join(cleaned_lines)
        cleaned_path = self.dir / "cleaned.txt"
        cleaned_path.write_text(cleaned, encoding="utf-8")
        normalized_path.write_text(cleaned, encoding="utf-8")
        result = {
            "protocol_version": PROTOCOL_VERSION,
            "status": "ok",
            "mode": mode,
            "removed_line_count": len(removed),
            "removed_lines": removed[:100],
            "cleaned_text_path": str(cleaned_path),
        }
        write_json(self.dir / "clean.json", result)
        return result

    def infer_pattern(self, split_points: list[int]) -> dict[str, Any]:
        normalized_path = self.dir / "normalized.txt"
        if not normalized_path.is_file():
            raise ArtifactError("缺少规范化文本，请先执行 probe")
        if len(split_points) < 2:
            raise ArtifactError("至少需要两个手动切点")
        text = normalized_path.read_text(encoding="utf-8")
        lines_before = [text[:point].count("\n") + 1 for point in split_points]
        headings: list[str] = []
        for pos in sorted(split_points):
            line_start = text.rfind("\n", 0, pos) + 1
            line_end = text.find("\n", pos)
            if line_end < 0:
                line_end = len(text)
            line = text[line_start:line_end].strip()
            if line:
                headings.append(line)

        inferred_regex: str | None = None
        for candidate in (
            r"(?m)^第[零〇一二三四五六七八九十百千0-9]+[章节回卷部篇].*$",
            r"(?m)^第[零〇一二三四五六七八九十百千0-9]+回.*$",
            r"(?m)^\d{1,6}[.．、）)][ \t]*.*$",
            r"(?m)^#{1,3}[ \t]+.*$",
        ):
            if all(re.match(candidate, heading) for heading in headings):
                inferred_regex = candidate
                break

        matches = (
            len(re.findall(inferred_regex, text))
            if inferred_regex
            else 0
        )
        message = (
            "根据手动切点推断出章节标题正则"
            if inferred_regex
            else "未能从手动切点推断出稳定正则，建议使用固定字数或手动切点"
        )
        result = {
            "protocol_version": PROTOCOL_VERSION,
            "status": "ok",
            "inferred_regex": inferred_regex,
            "match_count": matches,
            "split_point_line_numbers": lines_before,
            "message": message,
        }
        write_json(self.dir / "infer-pattern.json", result)
        return result

    def validate(self) -> dict[str, Any]:
        required = [self.dir / "normalized.txt", self.dir / "probe.json"]
        missing = [str(path) for path in required if not path.is_file()]
        if missing:
            return {
                "protocol_version": PROTOCOL_VERSION,
                "status": "error",
                "error_code": "INVALID_ARTIFACT",
                "message": "工件缺少必要文件",
                "missing": missing,
            }
        split_path = self.dir / "split.json"
        if split_path.is_file():
            data = json.loads(split_path.read_text(encoding="utf-8"))
            for chapter in data.get("chapters", []):
                if not (self.dir / chapter["artifact"]).is_file():
                    return {
                        "protocol_version": PROTOCOL_VERSION,
                        "status": "error",
                        "error_code": "INVALID_ARTIFACT",
                        "message": f"章节工件缺失: {chapter['artifact']}",
                    }
        return {
            "protocol_version": PROTOCOL_VERSION,
            "status": "ok",
            "artifact_dir": str(self.dir),
        }
