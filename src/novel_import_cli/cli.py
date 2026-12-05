"""Command-line entry point for the standalone importer."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .artifact import ArtifactError, read_json
from .processor import NovelImportProcessor
from .splitter import AVAILABLE_MODES, SplitConfiguration


PROTOCOL_VERSION = "1"


def _error(error_code: str, message: str, exit_code: int) -> int:
    payload = {
        "protocol_version": PROTOCOL_VERSION,
        "status": "error",
        "error_code": error_code,
        "message": message,
    }
    print(json.dumps(payload, ensure_ascii=False), file=sys.stderr)
    return exit_code


def _load_config(path: str | None) -> dict[str, Any]:
    if not path or path == "-":
        data = json.load(sys.stdin)
    else:
        data = read_json(path)
    if not isinstance(data, dict):
        raise ArtifactError("切分配置根节点必须是对象")
    return data


def _split_configuration(data: dict[str, Any]) -> SplitConfiguration:
    method = data.get("method", "auto")
    if method not in AVAILABLE_MODES:
        raise ArtifactError(f"不支持的切分方式: {method}")
    split_points = data.get("split_points")
    if split_points is not None and not isinstance(split_points, list):
        raise ArtifactError("split_points 必须是整数数组")
    if split_points is not None:
        if not all(isinstance(point, int) for point in split_points):
            raise ArtifactError("split_points 必须是整数数组")
    fixed_size = data.get("fixed_size")
    if fixed_size is not None and (not isinstance(fixed_size, int) or fixed_size <= 0):
        raise ArtifactError("fixed_size 必须是正整数")
    return SplitConfiguration(
        method=method,
        custom_regex=data.get("custom_regex"),
        split_points=split_points,
        fixed_size=fixed_size,
        clean_mode=data.get("clean_mode"),
    )


def _print_result(result: dict[str, Any]) -> None:
    print(json.dumps(result, ensure_ascii=False))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="novel-import")
    sub = parser.add_subparsers(dest="command", required=True)

    probe = sub.add_parser("probe", help="探测编码、文本特征和推荐切分")
    probe.add_argument("--original", required=True)
    probe.add_argument("--artifact-dir", required=True)

    split = sub.add_parser("split", help="按配置切分章节")
    split.add_argument("--artifact-dir", required=True)
    split.add_argument("--config", default="-")
    split.add_argument("--result")

    sub.add_parser("list-modes", help="列出可用切分方式")

    clean = sub.add_parser("clean", help="清理噪声并更新规范化正文")
    clean.add_argument("--artifact-dir", required=True)
    clean.add_argument("--mode", choices=["conservative", "aggressive"], default="conservative")

    infer = sub.add_parser("infer-pattern", help="根据手动切点推断模式")
    infer.add_argument("--artifact-dir", required=True)
    infer.add_argument("--points", required=True, help="JSON 整数数组")

    validate = sub.add_parser("validate", help="校验工件完整性")
    validate.add_argument("--artifact-dir", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "list-modes":
            _print_result({
                "protocol_version": PROTOCOL_VERSION,
                "status": "ok",
                "modes": AVAILABLE_MODES,
            })
            return 0

        if args.command == "probe":
            processor = NovelImportProcessor(args.artifact_dir)
            _print_result(processor.probe(args.original))
            return 0

        if args.command == "split":
            config_data = _load_config(args.config)
            processor = NovelImportProcessor(args.artifact_dir)
            result = processor.split(
                _split_configuration(config_data),
                result_path=args.result,
            )
            _print_result(result)
            return 0

        if args.command == "clean":
            processor = NovelImportProcessor(args.artifact_dir)
            _print_result(processor.clean(args.mode))
            return 0

        if args.command == "infer-pattern":
            split_points = json.loads(args.points)
            if not isinstance(split_points, list):
                raise ArtifactError("--points 必须是 JSON 整数数组")
            processor = NovelImportProcessor(args.artifact_dir)
            _print_result(processor.infer_pattern(split_points))
            return 0

        if args.command == "validate":
            result = NovelImportProcessor(args.artifact_dir).validate()
            _print_result(result)
            if result["status"] != "ok":
                return 5
            return 0

        return _error("UNKNOWN_COMMAND", "未知命令", 2)
    except ArtifactError as exc:
        return _error("INVALID_ARTIFACT", str(exc), 2)
    except json.JSONDecodeError as exc:
        return _error("INVALID_CONFIG", f"无效 JSON: {exc}", 2)
    except (OSError, UnicodeError) as exc:
        return _error("FILE_ERROR", str(exc), 3)
    except Exception as exc:
        return _error("INTERNAL_ERROR", str(exc), 4)


if __name__ == "__main__":
    raise SystemExit(main())
