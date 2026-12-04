"""Install the bundled, offline CPython 3.11 E5 runtime into the engine cache."""
from __future__ import annotations

import hashlib
import json
import os
import platform
import random
import shutil
import subprocess
import sys
sys.dont_write_bytecode = True
import tempfile
import time
import venv
from pathlib import Path

from engine import runtime_python

KIT = Path(__file__).resolve().parent
WHEELS = KIT / "wheels"
REQUIREMENTS = KIT / "requirements.txt"
EXPECTED = {"numpy": "2.4.6", "onnxruntime": "1.32.0", "tokenizers": "0.23.3"}


def fail(message: str) -> "NoReturn":
    raise SystemExit(message)


def check_interpreter() -> None:
    if sys.version_info[:2] != (3, 11) or platform.python_implementation() != "CPython":
        fail("Установщик запускается альтернативным CPython 3.11: python3.11 searchkit/setup_runtime.py")


def check_platform() -> str:
    machine = platform.machine().lower()
    if sys.platform == "darwin":
        if machine not in {"arm64", "aarch64"}:
            fail("В комплекте есть macOS arm64; macOS x86_64 этим wheelhouse не поддерживается.")
        try:
            version = tuple(int(part) for part in platform.mac_ver()[0].split(".")[:2])
        except ValueError:
            version = ()
        if version and version < (14, 0):
            fail("Колёса onnxruntime требуют macOS 14 или новее.")
        return "macos-arm64"
    if sys.platform == "win32":
        if machine not in {"amd64", "x86_64"}:
            fail("В комплекте есть Windows x64; Windows ARM64 и x86 не поддерживаются.")
        return "windows-x64"
    if sys.platform.startswith("linux"):
        if machine not in {"x86_64", "amd64"}:
            fail("В комплекте есть Linux x64; другие архитектуры не поддерживаются.")
        libc, version = platform.libc_ver()
        try:
            glibc = tuple(int(part) for part in version.split(".")[:2]) if libc == "glibc" else ()
        except ValueError:
            glibc = ()
        if not glibc or glibc < (2, 28):
            fail("Колёса Linux рассчитаны на glibc 2.28 или новее; musl не поддерживается.")
        return "linux-x64"
    fail(f"Платформа {sys.platform}/{machine} не входит в локальный комплект.")


def read_requirements() -> list[str]:
    lines = [line.strip() for line in REQUIREMENTS.read_text(encoding="utf-8").splitlines()
             if line.strip() and not line.lstrip().startswith("#")]
    expected = {f"{name}=={version}" for name, version in EXPECTED.items()}
    if set(lines) != expected or len(lines) != len(expected):
        fail("requirements.txt не совпадает с закреплёнными wheel-версиями; сначала обновите локальный wheelhouse.")
    return lines


def verify_wheelhouse() -> str:
    manifest_path = WHEELS / "SHA256SUMS.txt"
    if not manifest_path.is_file():
        fail("Нет SHA256SUMS.txt в searchkit/wheels; комплект runtime неполон.")
    manifest: dict[str, str] = {}
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        parts = line.split(maxsplit=1)
        if len(parts) != 2 or len(parts[0]) != 64:
            fail("Некорректная строка в SHA256SUMS.txt.")
        digest, filename = parts[0].lower(), parts[1].lstrip(" *")
        if filename in manifest:
            fail(f"Дубликат в SHA256SUMS.txt: {filename}")
        manifest[filename] = digest
    wheels = {p.name: p for p in WHEELS.glob("*.whl")}
    if len(wheels) != 9 or set(wheels) != set(manifest):
        fail("Wheelhouse должен содержать ровно 9 учтённых wheel-файлов для трёх платформ.")
    for filename, path in wheels.items():
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != manifest[filename]:
            fail(f"SHA-256 не совпадает: {filename}")
    return hashlib.sha256(manifest_path.read_bytes()).hexdigest()


def expected_wheel_names(target: str) -> dict[str, str]:
    if target == "macos-arm64":
        suffixes = {
            "numpy": "macosx_14_0_arm64.whl",
            "onnxruntime": "macosx_14_0_arm64.whl",
            "tokenizers": "macosx_11_0_arm64.whl",
        }
    elif target == "windows-x64":
        suffixes = {name: "win_amd64.whl" for name in EXPECTED}
    else:
        suffixes = {
            "numpy": "manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl",
            "onnxruntime": "manylinux_2_28_x86_64.whl",
            "tokenizers": "manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
        }
    selected = {}
    for package, version in EXPECTED.items():
        start = f"{package}-{version}-"
        matches = [name for name in (p.name for p in WHEELS.glob("*.whl"))
                   if name.startswith(start) and name.endswith(suffixes[package])]
        if len(matches) != 1:
            fail(f"Wheel {package} {version} для {target} отсутствует или неоднозначен.")
        selected[package] = matches[0]
    return selected


def probe(python: Path) -> bool:
    if not python.is_file():
        return False
    code = (
        "import importlib.metadata as m, onnxruntime as ort, numpy, tokenizers; "
        f"expected={EXPECTED!r}; "
        "assert all(m.version(k)==v for k,v in expected.items()); "
        "assert 'CPUExecutionProvider' in ort.get_available_providers(); "
        "print('runtime ready')"
    )
    result = subprocess.run([str(python), "-c", code], stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, check=False)
    return result.returncode == 0


class InstallLock:
    """Cross-process lock based on exclusive file creation, including Windows."""
    def __init__(self, path: Path, timeout: float = 600.0):
        self.path = path
        self.timeout = timeout
        self.owned = False

    def __enter__(self):
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                with os.fdopen(fd, "w", encoding="ascii") as stream:
                    stream.write(json.dumps({"pid": os.getpid(), "created": time.time()}))
                self.owned = True
                return self
            except FileExistsError:
                try:
                    age = time.time() - self.path.stat().st_mtime
                    if age > 1800:
                        self.path.unlink(missing_ok=True)
                        continue
                except FileNotFoundError:
                    continue
                if time.monotonic() >= deadline:
                    fail("Установка runtime уже выполняется дольше 10 минут; проверьте процесс и повторите запуск.")
                time.sleep(0.2 + random.random() * 0.2)

    def __exit__(self, *_exc):
        if self.owned:
            self.path.unlink(missing_ok=True)


def is_managed_root(root: Path) -> bool:
    if root.is_symlink() or not root.is_dir():
        return False
    marker = root / ".searchkit-runtime.json"
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return data.get("managed_by") == "searchkit.setup_runtime"


def require_replaceable(root: Path) -> None:
    if root.exists() and not is_managed_root(root):
        fail(f"Путь {root} уже существует и не помечен как runtime searchkit; он сохранён без изменений. Укажите пустой путь через VALUECHAIN_PYTHON или разберите его вручную.")


def install(python: Path, root: Path, manifest_hash: str) -> None:
    staging = Path(tempfile.mkdtemp(prefix=f".{root.name}.install-", dir=root.parent))
    backup = None
    try:
        # venv expects the destination not to exist.
        staging.rmdir()
        venv.EnvBuilder(with_pip=True, clear=False).create(staging)
        staged_python = staging / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        env = os.environ.copy()
        env["PIP_NO_INDEX"] = "1"
        env["PIP_CONFIG_FILE"] = os.devnull
        command = [str(staged_python), "-m", "pip", "install", "--no-index", "--no-deps",
                   "--no-cache-dir", "--disable-pip-version-check", "--find-links", str(WHEELS),
                   "-r", str(REQUIREMENTS)]
        subprocess.run(command, check=True, env=env)
        if not probe(staged_python):
            fail("Пакеты установились, но импорт ORT/NumPy/tokenizers не прошёл.")
        (staging / ".searchkit-runtime.json").write_text(json.dumps({
            "managed_by": "searchkit.setup_runtime", "python": "3.11",
            "packages": EXPECTED, "wheelhouse_sha256": manifest_hash,
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if root.exists():
            require_replaceable(root)
            backup = Path(tempfile.mkdtemp(prefix=f".{root.name}.previous-", dir=root.parent))
            backup.rmdir()
            root.rename(backup)
        try:
            staging.rename(root)
        except Exception:
            if backup and backup.exists() and not root.exists():
                backup.rename(root)
            raise
        if backup:
            shutil.rmtree(backup, ignore_errors=True)
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)


def main() -> int:
    check_interpreter()
    target = check_platform()
    lines = read_requirements()
    manifest_hash = verify_wheelhouse()
    expected_wheel_names(target)
    python = runtime_python()
    expected_name = "python.exe" if os.name == "nt" else "python"
    expected_bin = "Scripts" if os.name == "nt" else "bin"
    if python.name.lower() != expected_name or python.parent.name.lower() != expected_bin.lower():
        fail(f"runtime_python() должна указывать на .../{expected_bin}/{expected_name}: {python}")
    root = python.parent.parent
    root.parent.mkdir(parents=True, exist_ok=True)
    lock = root.parent / f".{root.name}.install.lock"
    if probe(python):
        print(python)
        return 0
    with InstallLock(lock):
        if not probe(python):
            require_replaceable(root)
            install(python, root, manifest_hash)
    if not probe(python):
        fail(f"После установки runtime не прошёл проверку: {python}")
    print(python)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
