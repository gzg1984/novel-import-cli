import json
from pathlib import Path

from novel_import_cli.processor import NovelImportProcessor
from novel_import_cli.splitter import SplitConfiguration


def write_novel(tmp_path: Path) -> Path:
    original = tmp_path / "test.txt"
    original.write_text(
        "第一章 开始\n"
        + ("这是正文内容。" * 100)
        + "\n第二章 发展\n"
        + ("继续讲述故事。" * 100)
        + "\n第三章 结束\n"
        + ("故事结束。" * 100),
        encoding="utf-8",
    )
    return original


def test_probe_and_split_write_artifacts(tmp_path):
    artifact_dir = tmp_path / "artifact"
    processor = NovelImportProcessor(artifact_dir)
    probe = processor.probe(write_novel(tmp_path))

    assert probe["status"] == "ok"
    assert probe["detected_encoding"] == "utf-8"
    assert (artifact_dir / "normalized.txt").is_file()
    assert (artifact_dir / "probe.json").is_file()

    split = processor.split(SplitConfiguration(method="chapter_zh"))
    assert split["status"] == "ok"
    assert split["matched_mode"] == "chapter_zh"
    assert split["total_chapters"] == 3
    assert (artifact_dir / "split.json").is_file()

    for chapter_summary in split["chapters"]:
        chapter_path = artifact_dir / chapter_summary["artifact"]
        assert chapter_path.is_file()
        chapter = json.loads(chapter_path.read_text(encoding="utf-8"))
        assert chapter["chapter_num"] > 0
        assert chapter["content"]


def test_validate_accepts_complete_artifact(tmp_path):
    artifact_dir = tmp_path / "artifact"
    processor = NovelImportProcessor(artifact_dir)
    processor.probe(write_novel(tmp_path))
    processor.split(SplitConfiguration(method="chapter_zh"))
    result = processor.validate()
    assert result["status"] == "ok"


def test_clean_updates_normalized_artifact(tmp_path):
    artifact_dir = tmp_path / "artifact"
    processor = NovelImportProcessor(artifact_dir)
    original = write_novel(tmp_path)
    original.write_text(
        "https://example.com\n"
        "第一章 开始\n"
        "扫码关注公众号\n"
        "正文内容",
        encoding="utf-8",
    )
    processor.probe(original)
    result = processor.clean("conservative")
    assert result["status"] == "ok"
    normalized = (artifact_dir / "normalized.txt").read_text(encoding="utf-8")
    assert "https://" not in normalized
    assert "公众号" not in normalized


def test_infer_pattern_from_chinese_headings(tmp_path):
    artifact_dir = tmp_path / "artifact"
    processor = NovelImportProcessor(artifact_dir)
    original = tmp_path / "headings.txt"
    original.write_text(
        "第一章 开始\n正文一\n第二章 发展\n正文二",
        encoding="utf-8",
    )
    processor.probe(original)
    result = processor.infer_pattern([0, len("第一章 开始\n正文一\n")])
    assert result["status"] == "ok"
    assert result["inferred_regex"]
