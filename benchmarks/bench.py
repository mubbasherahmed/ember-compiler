"""Benchmark harness for the Ember compiler.

For every benchmarks/<name>.em with a matching <name>.py it measures:
  * IR size (instructions, allocas, loads/stores) at -O0 and -O2
  * compile time to a native executable at -O0 and -O2
  * run time of the native executable at -O0 and -O2 (best of --runs)
  * run time of the equivalent Python program (best of --py-runs)
and checks that all versions print the same output.

Usage:  python benchmarks/bench.py [--runs 5] [--py-runs 1] [--only fib sieve]
Writes a Markdown table to benchmarks/results.md.
"""

from __future__ import annotations

import argparse
import os
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from ember import driver  # noqa: E402


def best_time(cmd: list[str], runs: int) -> tuple[float, str]:
    best = float("inf")
    out = ""
    for _ in range(runs):
        t0 = time.perf_counter()
        proc = subprocess.run(cmd, capture_output=True)
        elapsed = time.perf_counter() - t0
        if proc.returncode != 0:
            raise RuntimeError(f"{cmd} failed ({proc.returncode}): {proc.stderr.decode()}")
        out = proc.stdout.decode().replace("\r\n", "\n")
        best = min(best, elapsed)
    return best, out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=5, help="native runs per configuration (best is kept)")
    ap.add_argument("--py-runs", type=int, default=1, help="Python runs per benchmark (best is kept)")
    ap.add_argument("--only", nargs="*", help="benchmark names to run")
    args = ap.parse_args()

    if driver.find_cc() is None:
        print("A C compiler (clang or gcc) is needed to link native executables.", file=sys.stderr)
        return 1

    names = sorted(p.stem for p in HERE.glob("*.em") if p.with_suffix(".py").exists())
    if args.only:
        names = [n for n in names if n in args.only]

    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        # Baseline: the cost of starting an (empty) native process.
        empty = driver.build_executable("fn main() { }", Path(tmp) / "empty", 2)
        startup, _ = best_time([str(empty)], max(args.runs, 5))
        print(f"process start-up baseline: {startup*1000:.1f} ms")
        for name in names:
            src = (HERE / f"{name}.em").read_text(encoding="utf8")
            ir_text = driver.compile_to_ir(src, name)
            s0 = driver.ir_stats(driver.to_llvm_module(ir_text, 0))
            s2 = driver.ir_stats(driver.to_llvm_module(ir_text, 2))

            times, outputs, ctimes = {}, {}, {}
            for opt in (0, 2):
                t0 = time.perf_counter()
                exe = driver.build_executable(src, Path(tmp) / f"{name}_O{opt}", opt)
                ctimes[opt] = time.perf_counter() - t0
                times[opt], outputs[opt] = best_time([str(exe)], args.runs)
            py_time, py_out = best_time([sys.executable, str(HERE / f"{name}.py")], args.py_runs)

            ok = outputs[0] == outputs[2] == py_out
            rows.append(dict(name=name, s0=s0, s2=s2, c0=ctimes[0], c2=ctimes[2],
                             t0=times[0], t2=times[2], py=py_time, ok=ok, out=outputs[2].strip()))
            print(f"{name:<14} O0 {times[0]*1000:8.1f} ms   O2 {times[2]*1000:8.1f} ms   "
                  f"Python {py_time*1000:9.1f} ms   output {'matches' if ok else 'MISMATCH'}")

    lines = [
        "# Ember benchmark results",
        "",
        f"Machine: {platform.processor() or platform.machine()} | {platform.system()} {platform.release()} | "
        f"Python {platform.python_version()} | LLVM {'.'.join(map(str, driver.llvm.llvm_version_info))} | "
        f"linker: {os.path.basename(driver.find_cc() or '')}",
        f"Native times are the best of {args.runs} runs and include process start-up; "
        f"Python times are the best of {args.py_runs} run(s). "
        f"Starting an empty native Ember program takes {startup*1000:.1f} ms on this machine.",
        "",
        "## IR size (instructions in defined functions)",
        "",
        "| Benchmark | -O0 instr | -O2 instr | reduction | -O0 alloca | -O2 alloca | -O0 load+store | -O2 load+store |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        s0, s2 = r["s0"], r["s2"]
        red = 100 * (1 - s2.instructions / s0.instructions)
        lines.append(f"| {r['name']} | {s0.instructions} | {s2.instructions} | {red:.0f}% | {s0.allocas} | "
                     f"{s2.allocas} | {s0.loads + s0.stores} | {s2.loads + s2.stores} |")
    lines += [
        "",
        "## Execution time",
        "",
        "| Benchmark | Output | Ember -O0 | Ember -O2 | Python | -O2 vs -O0 | -O2 vs Python | outputs match |",
        "|---|---|---:|---:|---:|---:|---:|:---:|",
    ]
    for r in rows:
        lines.append(f"| {r['name']} | `{r['out']}` | {r['t0']*1000:.1f} ms | {r['t2']*1000:.1f} ms | "
                     f"{r['py']*1000:.0f} ms | {r['t0']/r['t2']:.1f}x | {r['py']/r['t2']:.0f}x | "
                     f"{'yes' if r['ok'] else 'NO'} |")
    lines += [
        "",
        "## Compile time (source to linked executable)",
        "",
        "| Benchmark | -O0 | -O2 |",
        "|---|---:|---:|",
    ]
    for r in rows:
        lines.append(f"| {r['name']} | {r['c0']*1000:.0f} ms | {r['c2']*1000:.0f} ms |")
    (HERE / "results.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    print(f"\nwrote {HERE / 'results.md'}")
    return 0 if all(r["ok"] for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
