from novel_import_cli.splitter import SplitConfiguration, split_text


def novel_text() -> str:
    body = "这是一段足够长的正文内容，用来测试章节切分和原文偏移。" * 20
    return "\n".join([
        "第一章 开始",
        body,
        "",
        "第二章 发展",
        body,
        "",
        "第三章 高潮",
        body,
    ])


def test_auto_chapter_zh():
    result = split_text(novel_text(), SplitConfiguration(method="auto"))
    assert result.matched_mode == "chapter_zh"
    assert len(result.chapters) == 3
    assert result.chapters[0].start_offset >= 0


def test_fixed_size():
    text = "正文段落。" * 500
    result = split_text(text, SplitConfiguration(method="fixed_size", fixed_size=1000))
    assert result.matched_mode == "fixed_size"
    assert len(result.chapters) >= 2
    assert all(ch.chapter_num > 0 for ch in result.chapters)


def test_custom_regex():
    text = "甲章：初遇\n正文甲\n乙章：离别\n正文乙"
    result = split_text(
        text,
        SplitConfiguration(method="custom_regex", custom_regex=r"(?m)^.{1,3}章："),
    )
    assert len(result.chapters) == 2
    assert result.chapters[0].title.startswith("甲章")


def test_manual_points_preserve_offsets():
    text = "前言\n第一段正文\n第二段正文"
    result = split_text(
        text,
        SplitConfiguration(method="manual_points", split_points=[0, 4]),
    )
    assert len(result.chapters) == 2
    assert result.chapters[0].start_offset == 0
    assert result.chapters[1].start_offset == 4


def test_chapter_content_excludes_heading():
    text = "第一章 开始\n这是第一章正文。\n第二章 发展\n这是第二章正文。"
    result = split_text(text, SplitConfiguration(method="chapter_zh"))
    assert len(result.chapters) == 2
    assert "第一章 开始" not in result.chapters[0].content
    assert "这是第一章正文。" in result.chapters[0].content


def test_chapter_title_strips_chinese_chapter_prefix():
    text = "第三章 打虎\n正文三\n第二章 上山\n正文二\n第四章 下山\n正文四"
    result = split_text(text, SplitConfiguration(method="chapter_zh"))
    assert [chapter.title for chapter in result.chapters] == ["打虎", "上山", "下山"]


def test_empty_text_returns_one_empty_chapter():
    result = split_text("", SplitConfiguration(method="auto"))
    assert len(result.chapters) >= 1
