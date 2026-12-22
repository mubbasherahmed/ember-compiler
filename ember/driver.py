"""Phase 5: optimization and output.

Glues the phases together and talks to LLVM through llvmlite.binding:
verification, the optimization pipeline, JIT execution, object-file emission
and linking into a native executable.
"""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

import llvmlite.binding as llvm

from . import astnodes as A
from .checker import check
from .codegen import generate
from .lexer import Token, tokenize
from .parser import Parser

RUNTIME_C = Path(__file__).parent / "runtime" / "ember_runtime.c"
PANIC_EXIT_CODE = 101

_initialized = False


def init_llvm() -> None:
    global _initialized
    if not _initialized:
        llvm.initialize_native_target()
        llvm.initialize_native_asmprinter()
        _initialized = True


# ---------------------------------------------------------------- front end
def lex(source: str) -> list[Token]:
    return tokenize(source)


def parse(source: str) -> A.Program:
    return Parser(tokenize(source)).program()


def analyze(source: str) -> A.Program:
    return check(parse(source))


def compile_to_ir(source: str, module_name: str = "ember") -> str:
    """Source text -> unoptimized textual LLVM IR."""
    return str(generate(analyze(source), module_name))


# ---------------------------------------------------------------- back end
def target_triple(for_linking: bool) -> str:
    """The triple to compile for.

    For native executables we ask the C compiler that will link them, so that
    object files match its ABI (e.g. MinGW on Windows instead of MSVC).
    """
    if for_linking:
        cc = find_cc()
        if cc:
            try:
                out = subprocess.run([cc, "-dumpmachine"], capture_output=True, text=True, timeout=30)
                if out.returncode == 0 and out.stdout.strip():
                    return normalize_triple(out.stdout.strip())
            except OSError:
                pass
    return llvm.get_default_triple()


def normalize_triple(triple: str) -> str:
    """GCC spells MinGW targets `x86_64-w64-mingw32`; LLVM wants `x86_64-w64-windows-gnu`
    (otherwise it silently falls back to ELF / System V code)."""
    parts = triple.split("-")
    if parts and parts[-1].startswith("mingw"):
        return "-".join(parts[:-1] + ["windows", "gnu"])
    return triple


def target_machine(opt: int, triple: str | None = None) -> llvm.TargetMachine:
    init_llvm()
    triple = triple or llvm.get_default_triple()
    target = llvm.Target.from_triple(triple)
    return target.create_target_machine(opt=opt, reloc="pic", codemodel="default")


def to_llvm_module(ir_text: str, opt: int = 0, triple: str | None = None) -> llvm.ModuleRef:
    """Parse and verify IR text, then run the optimization pipeline for -O`opt`."""
    init_llvm()
    tm = target_machine(opt, triple)
    mod = llvm.parse_assembly(ir_text)
    mod.triple = tm.triple
    mod.data_layout = str(tm.target_data)
    mod.verify()
    optimize(mod, opt, tm)
    mod.verify()
    return mod


def optimize(mod: llvm.ModuleRef, opt: int, tm: llvm.TargetMachine) -> None:
    if opt <= 0:
        return
    pto = llvm.create_pipeline_tuning_options(speed_level=min(opt, 3))
    pb = llvm.create_pass_builder(tm, pto)
    mpm = pb.getModulePassManager()
    mpm.run(mod, pb)


@dataclass
class IRStats:
    functions: int
    blocks: int
    instructions: int
    allocas: int
    loads: int
    stores: int


def ir_stats(mod: llvm.ModuleRef) -> IRStats:
    funcs = blocks = insts = allocas = loads = stores = 0
    for f in mod.functions:
        if f.is_declaration:
            continue
        funcs += 1
        for b in f.blocks:
            blocks += 1
            for i in b.instructions:
                insts += 1
                op = i.opcode
                allocas += op == "alloca"
                loads += op == "load"
                stores += op == "store"
    return IRStats(funcs, blocks, insts, allocas, loads, stores)


# ---------------------------------------------------------------- JIT
_PRINT_INT = ctypes.CFUNCTYPE(None, ctypes.c_int64)
_PRINT_BOOL = ctypes.CFUNCTYPE(None, ctypes.c_int32)
_PRINT_STR = ctypes.CFUNCTYPE(None, ctypes.c_char_p)
_PRINT_VOID = ctypes.CFUNCTYPE(None)
_PANIC = ctypes.CFUNCTYPE(None, ctypes.c_char_p, ctypes.c_int64)


def _out(data: bytes) -> None:
    # Write raw UTF-8 bytes, exactly like the native runtime's printf/fputs,
    # independent of the console's text encoding.
    sys.stdout.buffer.write(data)


def _jit_panic(msg: bytes, line: int) -> None:
    sys.stdout.flush()
    sys.stderr.write(f"runtime error: {msg.decode('utf8')} (line {line})\n")
    sys.stderr.flush()
    # We are inside JIT-compiled code and cannot unwind through it; end the
    # process exactly like the native runtime does.
    os._exit(PANIC_EXIT_CODE)


# Keep references so the callbacks are not garbage-collected.
_JIT_RUNTIME = {
    "ember_rt_print_int": _PRINT_INT(lambda v: _out(str(v).encode())),
    "ember_rt_print_bool": _PRINT_BOOL(lambda v: _out(b"true" if v else b"false")),
    "ember_rt_print_str": _PRINT_STR(lambda s: _out(s)),
    "ember_rt_print_space": _PRINT_VOID(lambda: _out(b" ")),
    "ember_rt_print_newline": _PRINT_VOID(lambda: _out(b"\n")),
    "ember_rt_panic": _PANIC(_jit_panic),
}


def run_jit(mod: llvm.ModuleRef, opt: int = 0) -> int:
    """JIT-compile the module with MCJIT and run `main`. Returns its exit code."""
    init_llvm()
    for name, cb in _JIT_RUNTIME.items():
        llvm.add_symbol(name, ctypes.cast(cb, ctypes.c_void_p).value)
    tm = target_machine(opt)
    engine = llvm.create_mcjit_compiler(mod, tm)
    engine.finalize_object()
    engine.run_static_constructors()
    addr = engine.get_function_address("main")
    sys.stdout.flush()  # runtime callbacks write below the text layer
    main = ctypes.CFUNCTYPE(ctypes.c_int32)(addr)

    # Run on a thread with a large stack: deep recursion and big local arrays
    # would overflow Python's default main-thread stack.
    result: list[int] = []
    errors: list[BaseException] = []

    def target() -> None:
        try:
            result.append(main())
        except BaseException as exc:  # pragma: no cover
            errors.append(exc)

    old = threading.stack_size()
    try:
        threading.stack_size(256 * 1024 * 1024)
    except (ValueError, RuntimeError):  # pragma: no cover
        pass
    try:
        t = threading.Thread(target=target)
        t.start()
        t.join()
    finally:
        threading.stack_size(old)
    sys.stdout.flush()
    if errors:
        raise errors[0]
    return result[0]


# ---------------------------------------------------------------- native output
def find_cc() -> str | None:
    """The C compiler used as linker: $CC, then clang, gcc, cc."""
    env = os.environ.get("CC")
    if env:
        return env
    for name in ("clang", "gcc", "cc"):
        path = shutil.which(name)
        if path:
            return path
    return None


def emit_object(mod: llvm.ModuleRef, opt: int, triple: str) -> bytes:
    return target_machine(opt, triple).emit_object(mod)


def emit_assembly(mod: llvm.ModuleRef, opt: int, triple: str) -> str:
    return target_machine(opt, triple).emit_assembly(mod)


class LinkError(Exception):
    pass


def link(obj_path: Path, exe_path: Path, opt: int) -> None:
    cc = find_cc()
    if cc is None:
        raise LinkError("no C compiler found to link with (install clang or gcc, or set CC)")
    cmd = [cc, f"-O{min(opt, 2)}", str(obj_path), str(RUNTIME_C), "-o", str(exe_path)]
    if platform.system() == "Windows":
        cmd.append("-Wl,--stack,268435456")  # 256 MiB stack, like the JIT thread
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise LinkError(f"linking failed: {' '.join(cmd)}\n{proc.stdout}{proc.stderr}")


def build_executable(source: str, exe_path: Path, opt: int = 2, keep_object: Path | None = None) -> Path:
    """Compile Ember source all the way to a native executable."""
    triple = target_triple(for_linking=True)
    mod = to_llvm_module(compile_to_ir(source), opt, triple)
    exe_path = Path(exe_path)
    if platform.system() == "Windows" and exe_path.suffix == "":
        exe_path = exe_path.with_suffix(".exe")
    obj = emit_object(mod, opt, triple)
    if keep_object is not None:
        Path(keep_object).write_bytes(obj)
    with tempfile.TemporaryDirectory() as tmp:
        obj_path = Path(tmp) / "program.o"
        obj_path.write_bytes(obj)
        link(obj_path, exe_path, opt)
    return exe_path
