"""Provision the three user-level CLIs. Never log package manager output or sign in."""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from windows_paths import cli_tempdir, disk_path

ROOT = Path(__file__).resolve().parents[2]
VERSIONS = json.loads((ROOT / "tools/config/codex_capabilities.json").read_text("utf8"))["skillCommands"]
NPM = {"firecrawl": "firecrawl-cli", "dws": "dingtalk-workspace-cli"}
EXE = {"browser-use": "browser-use.exe", "firecrawl": "firecrawl.cmd", "dws": "dws.cmd"}


def run(*args, timeout=30):
    result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                            timeout=timeout, cwd=tempfile.gettempdir())
    if result.returncode:
        raise ValueError(f"{Path(args[0]).name} 执行失败，退出码 {result.returncode}")
    return result.stdout.decode("utf8", "replace").strip()


def probe(name):
    path = shutil.which(name + ".exe") or shutil.which(EXE[name])
    if not path:
        return None
    output = run(path, "--version")
    match = re.search(r"\b[vV]?(\d+\.\d+\.\d+)\b", output)
    if not match:
        raise ValueError("无法识别版本")
    return match.group(1)


def extract_dws(package):
    arch = {"amd64":"amd64", "arm64":"arm64"}[platform.machine().lower()]
    assets = package / "assets"
    archive = assets / ("dws-windows-" + arch + ".zip")
    checks = (assets / "checksums.txt").read_text("utf8").splitlines()
    digest = next(row.split()[0] for row in checks if row.split()[-1] == archive.name)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
        raise ValueError("DWS 平台包校验失败")
    vendor = package / "vendor"
    vendor.mkdir(exist_ok=True)
    with zipfile.ZipFile(archive) as z, tempfile.TemporaryDirectory(dir=vendor) as t:
        binary = Path(z.extract("dws.exe", t))
        binary.rename(vendor / "dws.exe")


def prefer_cmd(root, name):
    # npm generates both launchers. Windows PowerShell can block the .ps1 before trying .cmd.
    cmd = root.parent / (name + ".cmd")
    ps1 = cmd.with_suffix(".ps1")
    if not ps1.exists():
        return
    target = "node_modules/" + NPM[name] + "/"
    if not cmd.is_file() or any(
        f.is_symlink() or target not in f.read_text("utf-8-sig").replace("\\", "/")
        for f in (cmd, ps1)
    ):
        raise ValueError("命令入口不匹配，请检查 npm 全局目录")
    ps1.rename(root / NPM[name] / (name + ".ps1.bak"))


def install_npm(name, version):
    npm = shutil.which("npm.cmd")
    node = shutil.which("node.exe")
    if not npm or not node or int(run(node, "-p", "process.versions.node.split('.')[0]").strip()) < 22:
        raise ValueError("请安装 Node.js 22+ 和 npm")
    root = Path(run(npm, "root", "-g"))
    package = root / NPM[name]
    fresh = not package.exists()
    if fresh:
        if any((root.parent / (name + suffix)).exists() for suffix in ("", ".ps1", ".cmd")):
            raise ValueError("存在同名入口，保留原件，请确认 npm 全局目录")
        run(npm, "install", "--global", "--ignore-scripts", "--no-fund", "--no-audit",
            "--registry=https://registry.npmjs.org", NPM[name] + "@" + version, timeout=900)
    if name == "dws" and not (package / "vendor/dws.exe").exists():
        # The npm postinstall also distributes skills. Extract only its checked Windows binary.
        info = json.loads((package / "package.json").read_text("utf8"))
        if info["name"] != NPM[name] or info["version"] != version:
            raise ValueError("已有钉钉包版本不同，保留原件")
        extract_dws(package)
    if fresh:
        prefer_cmd(root, name)


def install_browser(version):
    uv = shutil.which("uv.exe")
    with cli_tempdir() as work:
        if not uv:
            run(sys.executable, "-I", "-m", "pip", "install", "--target", work,
                "--only-binary=:all:", "--no-deps", "--index-url", "https://pypi.org/simple",
                "uv==0.13.5", timeout=600)
            uv = str(work / next(disk_path(work).rglob("uv.exe")).relative_to(disk_path(work)))
        python = sys.executable if (3, 11) <= sys.version_info[:2] <= (3, 13) else "3.13"
        run(uv, "tool", "install", "--python", python, "--no-build", "--default-index",
            "https://pypi.org/simple", "browser-use==" + version, timeout=1200)
        if not shutil.which(EXE["browser-use"]):
            run(uv, "tool", "update-shell")
            os.environ["PATH"] += os.pathsep + run(uv, "tool", "dir", "--bin")
            print("请重开终端以加载用户命令目录。")


def sync(apply):
    if set(VERSIONS) != set(EXE) or not all(re.fullmatch(r"\d+\.\d+\.\d+", v) for v in VERSIONS.values()):
        raise ValueError("命令清单无效")
    os.environ.update(DWS_NO_UPDATE_CHECK="1", ANONYMIZED_TELEMETRY="false",
                      FIRECRAWL_NO_UPDATE_CHECK="1", PYTHONUTF8="1")
    failed = False
    for name, pin in VERSIONS.items():
        try:
            version = probe(name)
            if version is None and apply:
                print(f"正在安装 {name} {pin}", flush=True)
                if name in NPM:
                    install_npm(name, pin)
                else:
                    install_browser(pin)
                version = probe(name)
            if version is None:
                raise ValueError("未安装或命令目录不在 PATH 中")
            print(f"  {name} {version}")
        except (ValueError, OSError, subprocess.TimeoutExpired, StopIteration, KeyError) as exc:
            reason = str(exc) if type(exc) is ValueError else type(exc).__name__
            print(f"  {name} 检查失败：{reason}")
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] not in (["apply"], ["check"]):
        sys.exit(2)
    sys.exit(sync(sys.argv[1] == "apply"))
