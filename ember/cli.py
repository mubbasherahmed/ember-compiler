"""Command-line interface: `python -m ember <command> FILE [options]`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__, driver
from .astnodes import dump
from .errors import EmberError, EmberErrors

COMMANDS = {
    "run": "JIT-compile and run a program",
    "build": "compile a program to a native executable",
    "ir": "print the generated LLVM IR",
    "asm": "print the generated machine assembly",
    "check": "type-check a program without generating code",
    "tokens": "print the token stream (lexer output)",
    "ast": "print the type-annotated abstract syntax tree",
    "stats": "compare IR size at -O0 and the chosen -O level",
}


def make_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ember",
        description="Ember: a statically typed language compiled to native code through LLVM.",
    )
    p.add_argument("--version", action="version", version=f"ember {__version__}")
    sub = p.add_subparsers(dest="command", required=True, metavar="command")
    for name, help_text in COMMANDS.items():
        sp = sub.add_parser(name, help=help_text, description=help_text)
        sp.add_argument("file", type=Path, help="Ember source file (.em)")
        if name in ("run", "build", "ir", "asm", "stats"):
            default = 2 if name in ("build", "stats") else 0
            sp.add_argument("-O", dest="opt", type=int, choices=[0, 1, 2, 3], default=default,
                            help=f"optimization level (default {default})")
        if name in ("build", "ir", "asm"):
            sp.add_argument("-o", dest="output", type=Path, help="output file")
        if name == "build":
            sp.add_argument("--emit-obj", type=Path, metavar="PATH", help="also write the object file")
        if name == "ast":
            sp.add_argument("--raw", action="store_true", help="print the tree before type checking")
    return p


def main(argv: list[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    path: Path = args.file
    try:
        source = path.read_text(encoding="utf8")
    except OSError as exc:
        print(f"ember: cannot read {path}: {exc.strerror}", file=sys.stderr)
        return 2

    try:
        return run_command(args, source)
    except (EmberError, EmberErrors) as exc:
        print(exc.format(source, str(path)), file=sys.stderr)
        return 1
    except driver.LinkError as exc:
        print(f"ember: {exc}", file=sys.stderr)
        return 2


def run_command(args: argparse.Namespace, source: str) -> int:
    cmd = args.command
    name = args.file.stem
    if cmd == "tokens":
        for t in driver.lex(source):
            value = "" if t.value is None or t.kind.name == "INT" else f"  {t.value!r}"
            print(f"{t.span.line:4d}:{t.span.col:<4d} {t.kind.name:<14} {t.text}{value}")
        return 0
    if cmd == "ast":
        prog = driver.parse(source) if args.raw else driver.analyze(source)
        print(dump(prog))
        return 0
    if cmd == "check":
        driver.analyze(source)
        print(f"{args.file}: ok")
        return 0
    if cmd == "run":
        mod = driver.to_llvm_module(driver.compile_to_ir(source, name), args.opt)
        return driver.run_jit(mod, args.opt) & 0xFF
    if cmd == "ir":
        ir_text = driver.compile_to_ir(source, name)
        text = str(driver.to_llvm_module(ir_text, args.opt)) if args.opt > 0 else ir_text
        return write_or_print(text, args.output)
    if cmd == "asm":
        triple = driver.target_triple(for_linking=True)
        mod = driver.to_llvm_module(driver.compile_to_ir(source, name), args.opt, triple)
        return write_or_print(driver.emit_assembly(mod, args.opt, triple), args.output)
    if cmd == "build":
        out = args.output or args.file.with_suffix("")
        exe = driver.build_executable(source, out, args.opt, args.emit_obj)
        print(f"built {exe}")
        return 0
    if cmd == "stats":
        ir_text = driver.compile_to_ir(source, name)
        rows = [("-O0", driver.ir_stats(driver.to_llvm_module(ir_text, 0)))]
        if args.opt > 0:
            rows.append((f"-O{args.opt}", driver.ir_stats(driver.to_llvm_module(ir_text, args.opt))))
        fields = ["functions", "blocks", "instructions", "allocas", "loads", "stores"]
        print(f"{'level':<6}" + "".join(f"{f:>14}" for f in fields))
        for level, st in rows:
            print(f"{level:<6}" + "".join(f"{getattr(st, f):>14}" for f in fields))
        return 0
    raise AssertionError(cmd)


def write_or_print(text: str, output: Path | None) -> int:
    if output is None:
        sys.stdout.write(text)
    else:
        output.write_text(text, encoding="utf8")
        print(f"wrote {output}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
