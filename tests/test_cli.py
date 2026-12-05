import json
import subprocess
import sys
from pathlib import Path


def run_cli(module_dir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {
        "PYTHONPATH": str(module_dir / "src"),
    }
    return subprocess.run(
        [sys.executable, "-m", "novel_import_cli.cli", *args],
        cwd=module_dir,
        env=env,
        capture_output=True,
        text=True,
    )


def test_cli_probe_split_validate(tmp_path):
    module_dir = Path(__file__).resolve().parents[1]
    original = tmp_path / "novel.txt"
    original.write_text(
        "第一章 开始\n正文一\n第二章 发展\n正文二",
        encoding="utf-8",
    )
    artifact = tmp_path / "artifact"

    probe = run_cli(
        module_dir,
        "probe",
        "--original",
        str(original),
        "--artifact-dir",
        str(artifact),
    )
    assert probe.returncode == 0
    probe_json = json.loads(probe.stdout)
    assert probe_json["status"] == "ok"

    split = run_cli(
        module_dir,
        "split",
        "--artifact-dir",
        str(artifact),
        "--config",
        str(tmp_path / "missing.json"),
    )
    assert split.returncode == 2

    config = tmp_path / "split.json"
    config.write_text(
        json.dumps({"method": "auto"}),
        encoding="utf-8",
    )
    split = run_cli(
        module_dir,
        "split",
        "--artifact-dir",
        str(artifact),
        "--config",
        str(config),
    )
    assert split.returncode == 0
    split_json = json.loads(split.stdout)
    assert split_json["status"] == "ok"
    assert split_json["total_chapters"] >= 1

    validate = run_cli(
        module_dir,
        "validate",
        "--artifact-dir",
        str(artifact),
    )
    assert validate.returncode == 0
    assert json.loads(validate.stdout)["status"] == "ok"


def test_cli_invalid_config_returns_exit_two(tmp_path):
    module_dir = Path(__file__).resolve().parents[1]
    original = tmp_path / "novel.txt"
    original.write_text("第一章 开始\n正文", encoding="utf-8")
    artifact = tmp_path / "artifact"

    probe = run_cli(
        module_dir,
        "probe",
        "--original",
        str(original),
        "--artifact-dir",
        str(artifact),
    )
    assert probe.returncode == 0

    config = tmp_path / "bad.json"
    config.write_text(json.dumps({"method": "unknown"}), encoding="utf-8")
    split = run_cli(
        module_dir,
        "split",
        "--artifact-dir",
        str(artifact),
        "--config",
        str(config),
    )
    assert split.returncode == 2
    assert json.loads(split.stderr)["error_code"] == "INVALID_ARTIFACT"
