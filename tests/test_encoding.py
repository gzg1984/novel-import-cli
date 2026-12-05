from novel_import_cli.encoding import detect_encoding, decode_normalized


def test_utf8_detection():
    raw = "第一章 开始\n这是正文。".encode("utf-8")
    result = detect_encoding(raw)
    assert result.encoding == "utf-8"
    assert result.confidence >= 0.9


def test_utf8_bom_detection():
    raw = b"\xef\xbb\xbf" + "第一章 开始".encode("utf-8")
    result = detect_encoding(raw)
    assert result.encoding == "utf-8-sig"
    assert decode_normalized(raw, result.encoding).startswith("第一章")


def test_utf16_bom_detection():
    raw = "第一章 开始".encode("utf-16")
    result = detect_encoding(raw)
    assert result.encoding == "utf-16"
    assert "第一章" in decode_normalized(raw, result.encoding)


def test_empty_file_fallback():
    result = detect_encoding(b"")
    assert result.encoding == "utf-8"
    assert result.confidence == 1.0


def test_gb18030_detection():
    raw = "第一章 开始\n这是用 GB18030 编码的小说正文。".encode("gb18030")
    result = detect_encoding(raw)
    assert result.encoding == "gb18030"
