#!/usr/bin/env python3
"""Prepare an offline, private working copy of the two reviewed scaffold archives."""
import argparse
import hashlib
import io
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path


TOOL_ROOT = Path(__file__).resolve().parents[1]
ARCHIVES = (
    ("ruoyi-tdesign-main.zip", "ruoyi-tdesign-main", "ruoyi-tdesign",
     "8233ad68d439447063ce71f25425cdffd4b2965fa00fc78c78b9b786440567c0"),
    ("unibest.zip", "unibest-main-master-1226a2559eac13bb7744a59d39f28abdbec4821b", "unibest",
     "dae131f9dbf1003c787073ad86f5ec0f05cd75c48818b54206b6e18d058b8502"),
)


def unpack(source: Path, prefix: str, destination: Path, digest: str) -> None:
    if not source.is_file():
        raise ValueError(f"缺少 {source.name}，请将指定原包放入 scaffold/ 或通过 --archives 指定所在目录")
    data = source.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"{source.name} SHA-256 不符，拒绝混用版本；请核对 scaffold/README.md")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for entry in archive.infolist():
            parts = entry.filename.removesuffix("/").split("/")
            if (parts[0] != prefix or stat.S_ISLNK(entry.external_attr >> 16)
                    or any(p in ("", ".", "..", ".git") or "\\" in p or ":" in p for p in parts)):
                raise ValueError(f"{source.name} 包含不安全的路径或链接")
            if not entry.is_dir():
                target = destination.joinpath(*parts[1:])
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(entry) as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst)


def initialize(root: Path, archives: Path) -> None:
    root = root.resolve()
    if root.is_relative_to(TOOL_ROOT) or TOOL_ROOT.is_relative_to(root):
        raise ValueError("项目与 EFE 工具仓必须分离")
    if root.exists() and (not root.is_dir() or any(root.iterdir())):
        raise ValueError("目标必须是空目录或不存在，不能覆盖已有工程")
    root.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root.parent, prefix=".efe-init-") as temp:
        stage = Path(temp) / "project"
        for name, prefix, folder, digest in ARCHIVES:
            unpack(archives / name, prefix, stage / folder, digest)
        shutil.copyfile(TOOL_ROOT / "templates/ruoyi-unibest.json", stage / "fence-profiles.json")
        (stage / ".gitignore").write_text(
            "# 原包可能含敏感配置；隔离审计、替换凭据后再逐项解除忽略。\n/ruoyi-tdesign/\n/unibest/\n/efe-output/\n",
            encoding="utf-8",
        )
        if not root.exists():
            stage.rename(root)
        else:
            if any(root.iterdir()):
                raise ValueError("目标目录在准备期间已被使用，停止初始化")
            for item in sorted(stage.iterdir()):
                item.rename(root / item.name)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path, help="工具仓外的新项目目录")
    parser.add_argument("--archives", type=Path, default=TOOL_ROOT / "scaffold", help="两个 ZIP 所在目录")
    args = parser.parse_args()
    try:
        initialize(args.root, args.archives)
    except (ValueError, OSError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))
    print("已准备 ruoyi-tdesign（含 ruoyi-ui）、unibest 和 fence-profiles.json，未安装或执行项目代码。")
    print("原包目录默认被 Git 忽略；先隔离审计并替换敏感配置，再解除忽略。按 scaffold/README.md 继续方案审核。")


if __name__ == "__main__":
    main()
