"""Standalone novel import and chapter splitting library."""

from .encoding import detect_encoding
from .processor import ArtifactStore, NovelImportProcessor
from .splitter import AVAILABLE_MODES, SplitConfiguration, split_text

__all__ = [
    "AVAILABLE_MODES",
    "ArtifactStore",
    "NovelImportProcessor",
    "SplitConfiguration",
    "detect_encoding",
    "split_text",
]
