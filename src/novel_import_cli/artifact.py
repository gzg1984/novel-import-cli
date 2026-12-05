"""On-disk artifact helpers."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any


class ArtifactError(ValueError):
    pass


def ensure_artifact_dir(path: str | Path) -> Path:
    artifact_dir = Path(path).expanduser().resolve()
    artifact_dir.mkdir(parents=True, exist_ok=True)
    if not artifact_dir.is_dir():
        raise ArtifactError("工件目录不是目录")
    return artifact_dir


def read_json(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ArtifactError(f"文件不存在: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ArtifactError(f"无效 JSON: {path}") from exc
    if not isinstance(data, dict):
        raise ArtifactError(f"JSON 根节点必须是对象: {path}")
    return data


def write_json(path: str | Path, data: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def remove_old_split_artifacts(artifact_dir: str | Path) -> None:
    artifact_dir = Path(artifact_dir)
    for name in ("split.json", "clean.json"):
        path = artifact_dir / name
        if path.exists():
            path.unlink()
    chapters_dir = artifact_dir / "chapters"
    if chapters_dir.exists():
        shutil.rmtree(chapters_dir)
