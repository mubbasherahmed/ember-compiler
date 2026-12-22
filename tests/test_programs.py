"""End-to-end golden tests.

* valid/*.em    -> stdout must equal the matching .out file, for the JIT at -O0
                  and -O2 and for a native executable (when a C compiler exists).
                  A `// exit: N` comment gives the expected exit code (default 0).
* runtime/*.em  -> must stop with exit code 101 and the `// expect-runtime:` message.
* invalid/*.em  -> must fail to compile with exit code 1 and the `// expect:` message.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from ember import driver

ROOT = Path(__file__).resolve().parent.parent
PROGRAMS = Path(__file__).resolve().parent / "programs"
VALID = sorted((PROGRAMS / "valid").glob("*.em"))
RUNTIME = sorted((PROGRAMS / "runtime").glob("*.em"))
INVALID = sorted((PROGRAMS / "invalid").glob("*.em"))
HAVE_CC = driver.find_cc() is not None


def ember(*args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONPATH=str(ROOT))
    return subprocess.run([sys.executable, "-m", "ember", *args], capture_output=True, env=env, cwd=ROOT)


def text(b: bytes) -> str:
    return b.decode("utf8").replace("\r\n", "\n")


def directive(path: Path, name: str) -> str | None:
    m = re.search(rf"^// {name}: (.*)$", path.read_text(encoding="utf8"), re.M)
    return m.group(1).strip() if m else None


def expected_exit(path: Path) -> int:
    value = directive(path, "exit")
    return int(value) if value else 0


@pytest.mark.parametrize("opt", ["0", "2"])
@pytest.mark.parametrize("path", VALID, ids=[p.stem for p in VALID])
def test_valid_program_jit(path: Path, opt: str):
    proc = ember("run", str(path), "-O", opt)
    assert text(proc.stderr) == ""
    assert proc.returncode == expected_exit(path)
    assert text(proc.stdout) == text(path.with_suffix(".out").read_bytes())


@pytest.mark.skipif(not HAVE_CC, reason="no C compiler available for linking")
@pytest.mark.parametrize("path", VALID, ids=[p.stem for p in VALID])
def test_valid_program_native(path: Path, tmp_path: Path):
    exe = tmp_path / path.stem
    build = ember("build", str(path), "-O", "2", "-o", str(exe))
    assert build.returncode == 0, text(build.stderr)
    exe_file = exe.with_suffix(".exe") if os.name == "nt" else exe
    proc = subprocess.run([str(exe_file)], capture_output=True)
    assert proc.returncode == expected_exit(path)
    assert text(proc.stdout) == text(path.with_suffix(".out").read_bytes())


@pytest.mark.parametrize("path", RUNTIME, ids=[p.stem for p in RUNTIME])
def test_runtime_error_jit(path: Path):
    proc = ember("run", str(path))
    assert proc.returncode == driver.PANIC_EXIT_CODE
    assert f"runtime error: {directive(path, 'expect-runtime')}" in text(proc.stderr)


@pytest.mark.skipif(not HAVE_CC, reason="no C compiler available for linking")
@pytest.mark.parametrize("path", RUNTIME, ids=[p.stem for p in RUNTIME])
def test_runtime_error_native(path: Path, tmp_path: Path):
    exe = tmp_path / path.stem
    assert ember("build", str(path), "-O", "2", "-o", str(exe)).returncode == 0
    exe_file = exe.with_suffix(".exe") if os.name == "nt" else exe
    proc = subprocess.run([str(exe_file)], capture_output=True)
    assert proc.returncode == driver.PANIC_EXIT_CODE
    assert f"runtime error: {directive(path, 'expect-runtime')}" in text(proc.stderr)


def test_output_before_runtime_error_is_kept():
    proc = ember("run", str(PROGRAMS / "runtime" / "div_zero.em"))
    assert text(proc.stdout) == "5\n"


@pytest.mark.parametrize("path", INVALID, ids=[p.stem for p in INVALID])
def test_invalid_program(path: Path):
    expected = directive(path, "expect")
    assert expected, f"{path.name} has no '// expect:' line"
    proc = ember("check", str(path))
    assert proc.returncode == 1
    assert expected in text(proc.stderr)
    assert text(proc.stdout) == ""


def test_error_message_shows_source_line_and_caret():
    proc = ember("check", str(PROGRAMS / "invalid" / "sem_undefined_var.em"))
    lines = text(proc.stderr).splitlines()
    assert lines[0].endswith("3:11: semantic error: undefined variable 'y'")
    assert lines[1] == "   3 |     print(y);"
    assert lines[2] == " " * 17 + "^"
