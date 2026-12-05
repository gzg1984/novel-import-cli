"""Encoding detection and streaming-oriented text normalization."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class EncodingResult:
    encoding: str
    confidence: float
    candidates: list[str]
    warnings: list[str]


_BOM_MARKERS = (
    (b"\xff\xfe", "utf-16"),
    (b"\xfe\xff", "utf-16"),
    (b"\xef\xbb\xbf", "utf-8-sig"),
)
_CJK = re.compile(r"[一-\u9fff]")
_REPLACEMENT = "\ufffd"


def detect_encoding(raw: bytes) -> EncodingResult:
    if not raw:
        return EncodingResult("utf-8", 1.0, ["utf-8"], [])

    for marker, encoding in _BOM_MARKERS:
        if raw.startswith(marker):
            if encoding == "utf-16":
                return EncodingResult("utf-16", 1.0, ["utf-16"], [])
            return EncodingResult("utf-8-sig", 1.0, ["utf-8-sig"], [])

    candidates: list[str] = []
    warnings: list[str] = []

    try:
        text = raw.decode("utf-8")
        cjk_ratio = len(_CJK.findall(text)) / max(1, len(text))
        if cjk_ratio > 0.15 or len(text) < 2_000:
            return EncodingResult("utf-8", 0.99, ["utf-8"], [])
        return EncodingResult("utf-8", 0.95, ["utf-8"], [])
    except UnicodeDecodeError:
        candidates.append("utf-8")

    try:
        sample = raw[:102400]
        text = sample.decode("gb18030")
        mojibake = text.count(_REPLACEMENT)
        cjk_ratio = len(_CJK.findall(text)) / max(1, len(text))
        if mojibake:
            warnings.append("解码后仍包含替换字符")
        if cjk_ratio >= 0.10:
            return EncodingResult("gb18030", 0.90, candidates + ["gb18030"], warnings)
        warnings.append("GB18030 可解码，但 CJK 字符占比较低")
        return EncodingResult("gb18030", 0.75, candidates + ["gb18030"], warnings)
    except UnicodeDecodeError:
        candidates.append("gb18030")

    warnings.append("无法可靠识别编码，已回退 UTF-8 并替换异常字符")
    return EncodingResult("utf-8", 0.35, candidates + ["utf-8"], warnings)


def decode_normalized(raw: bytes, encoding: str) -> str:
    if encoding == "utf-16":
        text = raw.decode("utf-16", errors="replace")
    elif encoding == "utf-8-sig":
        text = raw.decode("utf-8-sig", errors="replace")
    elif encoding == "gb18030":
        text = raw.decode("gb18030", errors="replace")
    else:
        text = raw.decode("utf-8", errors="replace")

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    return text
