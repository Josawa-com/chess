"""Reproducible Phase 6 Windows portable build and release assembly."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build" / "pyinstaller"
RELEASE_ROOT = ROOT / "release" / "NEXUS-CHESS-AI"
VERSION = "1.1.0"
PACKAGE_NAME = f"NEXUS-CHESS-AI-{VERSION}"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run(command: list[str], *, cwd: Path = ROOT) -> None:
    print("+", " ".join(command))
    subprocess.run(command, cwd=cwd, check=True)


def build_executable() -> Path:
    BUILD.mkdir(parents=True, exist_ok=True)
    run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onefile",
            "--console",
            "--name",
            "chess-ai",
            "--distpath",
            str(BUILD / "dist"),
            "--workpath",
            str(BUILD / "work"),
            "--specpath",
            str(BUILD),
            "--paths",
            str(ROOT),
            "--add-data",
            f"{ROOT / 'src' / 'chess_ai' / 'perception' / 'assets'};chess_ai/perception/assets",
            "--add-data",
            f"{ROOT / 'src' / 'chess_ai' / 'trainer' / 'assets'};chess_ai/trainer/assets",
            "--collect-submodules",
            "chess_ai",
            "--collect-submodules",
            "performance",
            str(ROOT / "src" / "chess_ai" / "main.py"),
        ]
    )
    executable = BUILD / "dist" / "chess-ai.exe"
    if not executable.is_file():
        raise RuntimeError("PyInstaller did not produce chess-ai.exe")
    return executable


def assemble(executable: Path) -> None:
    if RELEASE_ROOT.exists():
        shutil.rmtree(RELEASE_ROOT)
    portable = RELEASE_ROOT / "portable" / PACKAGE_NAME
    installer = RELEASE_ROOT / "installer"
    manifests = RELEASE_ROOT / "manifests"
    checksums = RELEASE_ROOT / "checksums"
    notes = RELEASE_ROOT / "release-notes"
    for directory in (portable, installer, manifests, checksums, notes):
        directory.mkdir(parents=True, exist_ok=True)
    shutil.copy2(executable, portable / "chess-ai.exe")
    shutil.copy2(ROOT / "LICENSE", portable / "LICENSE")
    shutil.copy2(ROOT / "THIRD_PARTY_NOTICES.md", portable / "THIRD_PARTY_NOTICES.md")
    for document in (
        "README.md",
        "docs/INSTALLATION.md",
        "docs/USER_GUIDE.md",
        "docs/CLI_REFERENCE.md",
        "docs/TROUBLESHOOTING.md",
        "docs/PERFORMANCE_REPORT.md",
        "docs/SECURITY_REVIEW.md",
        "docs/DEPENDENCY_LICENSE_AUDIT.md",
        "docs/PHASE_6_TEST_REPORT.md",
        "docs/FINAL_PROJECT_REPORT.md",
        "docs/RELEASE_CHECKLIST.md",
        "docs/TRAINER.md",
        "CHANGELOG.md",
    ):
        source = ROOT / document
        if source.is_file():
            target = portable / Path(document).name
            shutil.copy2(source, target)
    (portable / "engines" / "stockfish").mkdir(parents=True, exist_ok=True)
    shutil.copy2(
        ROOT / "engines" / "stockfish" / "README.md",
        portable / "engines" / "stockfish" / "README.md",
    )
    for name in (
        "phase6-100-cycle.json",
        "phase6-100-cycle.csv",
        "phase6-10-cycle-followup.json",
    ):
        source = ROOT / "docs" / "benchmarks" / name
        if source.is_file():
            shutil.copy2(source, manifests / name)
    for name in ("PHASE_6_TEST_REPORT.md", "FINAL_PROJECT_REPORT.md", "RELEASE_CHECKLIST.md"):
        source = ROOT / "docs" / name
        if source.is_file():
            shutil.copy2(source, notes / name)
    shutil.copy2(executable, installer / "chess-ai.exe")
    for name in ("install.ps1", "uninstall.ps1"):
        source = ROOT / "packaging" / "windows" / name
        shutil.copy2(source, installer / name)
    manifest = {
        "product": "NEXUS CHESS AI",
        "version": VERSION,
        "built_at": datetime.now(UTC).isoformat(),
        "python": sys.version,
        "platform": sys.platform,
        "executable": "portable/NEXUS-CHESS-AI-1.0.0/chess-ai.exe",
        "executable_sha256": sha256(executable),
        "uv_lock_sha256": sha256(ROOT / "uv.lock"),
        "stockfish_bundled": False,
        "chrome_bundled": False,
        "signed": False,
        "build_command": "uv run --with pyinstaller python scripts/build_release.py",
    }
    (manifests / "build-manifest.json").write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8",
    )
    zip_base = RELEASE_ROOT / "portable" / PACKAGE_NAME
    archive = shutil.make_archive(str(zip_base), "zip", portable.parent, PACKAGE_NAME)
    artifacts = [
        portable / "chess-ai.exe",
        installer / "chess-ai.exe",
        installer / "install.ps1",
        installer / "uninstall.ps1",
        Path(archive),
        manifests / "build-manifest.json",
        manifests / "phase6-100-cycle.json",
        manifests / "phase6-100-cycle.csv",
        manifests / "phase6-10-cycle-followup.json",
    ]
    lines = [f"{sha256(path)}  {path.relative_to(RELEASE_ROOT)}" for path in artifacts]
    (checksums / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (notes / f"RELEASE_NOTES_{VERSION}.md").write_text(
        _release_notes(manifest),
        encoding="utf-8",
    )
    print(f"release assembled at {RELEASE_ROOT}")


def _release_notes(manifest: dict[str, object]) -> str:
    return f"""# NEXUS CHESS AI {VERSION}

Local Windows 11 terminal chess intelligence, browser observation, Stockfish
analysis, guarded local-fixture execution, and bounded game sessions.

- Portable: `portable/NEXUS-CHESS-AI-{VERSION}.zip`
- Installer: `installer/install.ps1` (per-user PowerShell installer)
- Local training board: `chess-ai trainer` (player at top, bot at bottom)
- No code signing certificate was available. The executable is unsigned.
- Chrome and Stockfish are external runtime dependencies and are not bundled.
- Execution is disabled by default and limited to explicitly authorized
  loopback fixtures.

Executable SHA-256: `{manifest['executable_sha256']}`

Checksums verify integrity only; they do not prove publisher identity.
"""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--skip-build",
        action="store_true",
        help="Reuse existing build/pyinstaller/dist/chess-ai.exe.",
    )
    args = parser.parse_args()
    executable = (
        BUILD / "dist" / "chess-ai.exe"
        if args.skip_build
        else build_executable()
    )
    assemble(executable)


if __name__ == "__main__":
    main()
