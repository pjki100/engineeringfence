"""Shared, offline layout detection for preflight, review, planning and execution."""
import json
import os
import stat
from pathlib import Path


PROFILE_ORDER = (
    "backend", "pc", "miniapp", "performance",
    "api_latency", "delivery", "ui_compare", "flow_verify",
)
SKIP_DIRS = {"node_modules", "dist", "build", "efe-output", "verification", "results", "workers", "__pycache__"}


def resolve_output_dir(root: Path, out_rel: str) -> Path:
    """Return root/out_rel after rejecting symlinks, files and escapes."""
    rel = str(out_rel or "").strip().replace("\\", "/")
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    if not parts or ".." in parts or [p for p in parts if ":" in p]:
        raise ValueError("--out 必须是 --root 内的相对子目录")
    root_r = root.resolve(strict=False)
    current = root
    for part in parts:
        current = current / part
        try:
            st = os.lstat(str(current))
        except OSError:
            continue
        if stat.S_ISLNK(st.st_mode):
            raise ValueError("--out 输出目录包含符号链接，拒绝写入: %s" % rel)
        if not stat.S_ISDIR(st.st_mode):
            raise ValueError("--out 输出路径中间项不是目录: %s" % rel)
    try:
        current.resolve(strict=False).relative_to(root_r)
    except ValueError:
        raise ValueError("--out 输出目录越出 --root: %s" % rel)
    return current


def candidate_dirs(root: Path) -> list[Path]:
    dirs = [root]
    try:
        for child in sorted(root.iterdir()):
            if child.name.startswith(".") or child.name in SKIP_DIRS or not child.is_dir():
                continue
            if child.resolve() != child.absolute():
                continue
            dirs.append(child)
            ui = child / "ruoyi-ui"
            if (child / "pom.xml").is_file() and ui.is_dir() and ui.resolve() == ui.absolute():
                dirs.append(ui)
    except OSError:
        pass
    return dirs


def package_info(folder: Path) -> dict:
    package = folder / "package.json"
    if not package.is_file() or package.is_symlink():
        return {}
    try:
        data = json.loads(package.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def frontend_kind(folder: Path) -> str:
    src = folder / "src"
    if any((p / "pages.json").is_file() and (p / "manifest.json").is_file() for p in (folder, src)):
        return "miniapp"
    if not (folder / "package.json").is_file():
        return ""
    data = package_info(folder)
    deps = set()
    for section in ("dependencies", "devDependencies", "peerDependencies"):
        if isinstance(data.get(section), dict):
            deps.update(data[section])
    scripts = data.get("scripts")
    commands = " ".join(str(v) for v in scripts.values()) if isinstance(scripts, dict) else ""
    if "uni-app" in deps or any(k.startswith("@dcloudio/uni-") for k in deps):
        if "mp-weixin" in commands:
            return "miniapp"
        return ""
    if any(marker in commands for marker in ("mp-weixin", "mp-alipay", "uni-build", "uniapp-cli")):
        return ""
    try:
        if src.is_dir() and not src.is_symlink() and any(p.is_file() for p in src.rglob("*.vue")):
            return "pc"
    except OSError:
        pass
    return ""


def detect_project(root: Path) -> tuple[dict[str, str | None], dict]:
    roots = dict.fromkeys(PROFILE_ORDER)
    signals = {}
    for folder in candidate_dirs(root):
        rel = folder.relative_to(root).as_posix()
        kind = frontend_kind(folder)
        if kind and roots[kind] is None:
            roots[kind] = rel
            signals[kind] = {"root": rel}
        pom = (folder / "pom.xml").is_file()
        if roots["backend"] is None and (pom or (folder / "src/main/java").is_dir()):
            roots["backend"] = rel
            signals["backend"] = {"root": rel, "pom": pom}
        for name, files in (
            ("performance", ("performance/plan.json", "performance/budget.json")),
            ("api_latency", ("api-inventory.csv", "api-samples.csv")),
            ("delivery", ("delivery-outputs.json",)),
        ):
            if roots[name] is None and any((folder / f).is_file() for f in files):
                roots[name] = rel
                signals[name] = {"root": rel}
    if roots["api_latency"] is None and roots["backend"] is not None:
        roots["api_latency"] = roots["backend"]
        signals["api_latency"] = {"root": roots["backend"], "inferred_from_backend": True}
    if (root / "ui-compare/manifest.json").is_file():
        roots["ui_compare"] = "."
        signals["ui_compare"] = {"manifest": "ui-compare/manifest.json"}
    if (root / "flow-verification/plan.json").is_file() or (root / "flow-verification/flow-evidence.json").is_file():
        roots["flow_verify"] = "."
        signals["flow_verify"] = {"manifest": "flow-verification/"}
    return roots, signals


def detect_stack(root: Path) -> tuple[list[str], dict]:
    roots, _ = detect_project(root)
    selected = {name: rel for name, rel in roots.items() if rel is not None}
    dirs = candidate_dirs(root)

    def files(names):
        return [(d / n).relative_to(root).as_posix() for d in dirs for n in names if (d / n).is_file()]

    return list(selected), {
        "profile_roots": selected,
        "build_files": files(("pom.xml", "build.gradle", "build.gradle.kts")),
        "lockfiles": files(("package-lock.json", "pnpm-lock.yaml", "yarn.lock")),
        "has_package_json": any((d / "package.json").is_file() for d in dirs),
    }


def baseline_modules(root: Path, roots: dict) -> dict[str, str]:
    modules = {}
    backend = root / roots.get("backend", ".")
    if "pc" in roots:
        pc = root / roots["pc"]
        deps = package_info(pc).get("dependencies")
        if isinstance(deps, dict) and "tdesign-vue-next" in deps:
            modules["pc"] = "Vue 3 / TDesign Vue Next"
            if "backend" in roots and pc == backend / "ruoyi-ui" and (backend / "ruoyi-modules").is_dir():
                modules["backend"] = "ruoyi-tdesign（Java 17 / Maven；ruoyi-modules、script/sql）"
    if "miniapp" in roots:
        mini = root / roots["miniapp"]
        if package_info(mini).get("name") == "unibest" and (mini / "pages.config.ts").is_file():
            modules["miniapp"] = "unibest（pages.config.ts / manifest.config.ts → mp-weixin）"
    return modules
