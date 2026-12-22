# Ember: Design and Implementation of a Statically Typed Language Compiler in Python Targeting LLVM IR

**Final report**

Mubbasher Ahmed (f2023-628) · Muhammad Abdul Rehman Khan (f2023-005) · Rana Sarim Maqbool (f2023-025)

---

## 1. Summary

Ember is a compiler, written in Python, for a small statically typed imperative language. It implements every phase from source text to a native executable: a hand-written lexer, a recursive-descent parser with precedence climbing, a semantic analyzer with scoped symbol tables and a type checker, and an LLVM IR generator built on llvmlite. LLVM's optimization pipeline then optimizes the IR, which is either JIT-executed or emitted as an object file and linked into an executable.

All objectives in the proposal were met, including all four stretch features (arrays, strings, `for` loops with `break`/`continue`, and type inference). A 151-test pytest suite checks correctness. At -O2, the compiled benchmarks run 37–168× faster than equivalent Python programs and up to 6× faster than the same code at -O0.

| Proposal objective | Status | Where |
|---|---|---|
| Design a language and specify it in EBNF | Done | `docs/grammar.ebnf`, README "The language" |
| Lexer, recursive-descent parser, semantic analyzer with clear errors | Done | `lexer.py`, `parser.py`, `checker.py`, `errors.py` |
| Generate valid LLVM IR; native executables; JIT option | Done | `codegen.py`, `driver.py`, `ember run` / `ember build` |
| Evaluate LLVM optimizations (IR size, run time, vs Python) | Done | `benchmarks/`, Section 7 |
| Core features: int, bool, variables, operators, if/else, while, recursion, print | Done | |
| Stretch features: arrays, strings, for + break/continue, type inference | Done | |
| Test suite of valid and invalid programs | Done | `tests/` (151 tests) |

## 2. Language overview

```rust
fn fib(n: int) -> int {
    if n < 2 { return n; }
    return fib(n - 1) + fib(n - 2);
}

fn main() {
    let total = 0;                 // inferred int
    let seen: [bool; 10];          // zero-initialized array
    for i in 0..10 {
        seen[i] = fib(i) % 2 == 0;
        if seen[i] { total += fib(i); }
    }
    print("sum of even fibs:", total);
}
```

* **Types:** `int` (64-bit, wrapping), `bool`, `string` (literals), and fixed-size arrays `[T; N]`.
* **Statements:** `let` (with explicit or inferred type), assignment and compound assignment, `if`/`else if`/`else`, `while`, `for i in a..b`, `break`, `continue`, `return`, `print`, nested blocks.
* **Functions:** typed parameters and return values, any declaration order, recursion and mutual recursion. Arrays are passed by reference.
* **Safety:** array indices are bounds-checked and division by zero is trapped, with a run-time error that names the line. `INT_MIN / -1`, which is undefined in LLVM, is given a defined result.

The full grammar is in `docs/grammar.ebnf`; the README describes the language for users.

## 3. Architecture

```text
source ─► Lexer ─► Parser ─► Checker ─► CodeGen ─► LLVM optimizer ─┬─► MCJIT ─► run
           tokens    AST      typed AST   LLVM IR                    └─► object file ─► cc ─► executable
```

Each phase is a separate module with a narrow interface: a list of tokens, an AST, an AST annotated with types, an `llvmlite.ir.Module`, and finally an `llvmlite.binding.ModuleRef`. The CLI exposes every intermediate stage (`tokens`, `ast`, `ir`, `asm`, `stats`), which was also how we debugged each phase.

### 3.1 Lexical analysis (`lexer.py`)

A single-pass, hand-written scanner. It skips whitespace and `//` and `/* */` comments, recognizes identifiers and keywords (keywords come from a table lookup after an identifier is scanned), integer literals with `_` separators, and string literals with escape sequences. Operators use longest match: two-character operators such as `->`, `..`, `<=`, `&&` and `+=` are tried before one-character ones, which is why `0..10` is a range and not a malformed number. Every token records its line and column for diagnostics. Errors cover unexpected characters, unterminated strings and comments, unknown escapes, malformed numbers and literals over 64 bits.

### 3.2 Syntax analysis (`parser.py`)

Statements and declarations use recursive descent, one method per grammar rule. Binary expressions use **precedence climbing**: `expression(min_prec)` parses a unary operand, then keeps consuming operators whose precedence is at least `min_prec`, parsing each right operand at `prec + 1`. This makes every operator left-associative and keeps the precedence table (`BINARY_PREC`) as data instead of six near-identical functions. Two details:

* Assignment and expression statements share a prefix. The parser parses an expression first, then checks for an assignment operator, and rejects targets that are not a variable or an array element.
* `-` applied directly to a literal is folded in the parser, so `-9223372036854775808` (INT_MIN) can be written even though `9223372036854775808` alone does not fit.

The parser stops at the first syntax error and reports what it expected and what it found (`expected ';' after variable declaration, found 'print'`).

### 3.3 Semantic analysis (`checker.py`)

The checker makes two passes over the program:

1. **Collect signatures** of all functions, so functions can be used before they are defined and can be mutually recursive. It also validates `main`: it must exist, take no parameters, and return `int` or nothing.
2. **Check bodies** with a chain of `Scope` objects (a symbol table per block). Each expression gets a type in `expr.ty`, which code generation relies on.

Checks include: undefined or redeclared names, operand types of every operator, condition types, argument count and types, return types, assignments to loop variables and whole arrays, `break`/`continue` outside loops, constant out-of-bounds indices, and arrays used where they cannot be copied.

**Return-path analysis:** a non-void function must return on every path. `returns(stmt)` is conservative: a block returns if any statement in it does, an `if` only if both branches do, and `while true` only if its body contains no `break` that belongs to that loop.

**Error recovery:** errors are collected instead of raised immediately. An expression whose type cannot be determined gets type `None`, and every rule stays silent when an operand is `None`. As a result one mistake (an undefined variable, say) is reported once, not again at every later use, while unrelated errors are still all reported in the same run.

### 3.4 Code generation (`codegen.py`)

The generator walks the typed AST with llvmlite's `IRBuilder`.

* **Variables live in stack slots.** Every local, including each parameter, gets an `alloca` placed in the function's dedicated entry block. Reads are `load`s and writes are `store`s. This is the standard front-end strategy recommended by the LLVM Kaleidoscope tutorial: it avoids building SSA form and phi nodes by hand, and LLVM's **mem2reg/SROA** passes promote the slots to SSA registers. Section 7 shows this happening: every scalar `alloca`, `load` and `store` disappears at -O2.
* **Control flow** maps to basic blocks: `if.then`/`if.else`/`if.end`, `while.cond`/`while.body`/`while.end`, and `for.cond`/`for.body`/`for.step`/`for.end`. `continue` in a `for` loop jumps to `for.step` so the counter is still incremented. A loop stack supplies the targets for `break` and `continue`. Code after a terminator (`return`, `break`, `continue`) is not generated, and an `if` whose branches both return gets an `unreachable` merge block.
* **Short-circuit `&&`/`||`** branch around the right operand and merge with a `phi i1` node.
* **Safety checks:** an index check is a single *unsigned* compare (`idx >= N`), which also rejects negative indices. Division checks for zero, and handles `x / -1` with `select` so LLVM never sees the undefined `INT_MIN / -1`. The failure branches call a `noreturn`, `cold` runtime function, so the optimizer moves them off the hot path.
* **Arrays** are `[N x T]` allocas. Zero-filled arrays use the `llvm.memset` intrinsic, and other repeat literals use a fill loop. Array parameters are pointers, which gives pass-by-reference.
* **Name mangling and linkage:** user functions are emitted as internal `em.<name>`, so they cannot collide with C library symbols and the optimizer is free to inline, specialize or delete them. A small external `main` wrapper calls the user's `main` and turns its result into the process exit code.
* **Run-time support** (printing and panics) consists of external `ember_rt_*` functions. Native executables link `runtime/ember_runtime.c`. In JIT mode the same symbols are bound to Python `ctypes` callbacks with `llvm.add_symbol`, so both modes print byte-identical output.

### 3.5 Optimization and output (`driver.py`)

* The IR text is parsed back by LLVM and **verified**. It is then optimized with LLVM's new pass manager (`PassBuilder`, speed level 1–3), which runs the standard `-O1`/`-O2`/`-O3` pipelines, and verified again.
* **JIT:** MCJIT compiles the module in memory and the program runs on a thread with a 256 MiB stack, so deep recursion and large local arrays work.
* **Native:** the target triple is taken from the linker (`cc -dumpmachine`), so the object file matches its ABI. The object is emitted with the LLVM target machine and linked with `clang`/`gcc` (or `$CC`) together with the runtime.

## 4. Implementation challenges

1. **Wrong object format on Windows.** GCC reports its target as `x86_64-w64-mingw32`. LLVM 22 does not recognize that OS name and silently produced ELF/System V code, so executables linked without errors but crashed. We now normalize the triple to `x86_64-w64-windows-gnu` (`normalize_triple`), and a unit test covers it.
2. **Runtime errors in the JIT.** A panic cannot unwind out of JIT-compiled frames through a Python callback. The JIT panic handler flushes output, prints the message and ends the process with the same exit code as the native runtime (101). The tests therefore run programs in a subprocess.
3. **Console encodings.** Writing through Python's text layer failed for non-ASCII strings on a cp1252 console. JIT callbacks now write raw UTF-8 bytes to `sys.stdout.buffer`, exactly as `printf` does in native code.
4. **llvmlite API changes.** llvmlite 0.45+ removed the legacy pass manager and `llvm.initialize()`. The driver uses the new `PassBuilder` API.

## 5. Testing

`python -m pytest` runs **151 tests, all passing** (about 50 s, most of it spent starting processes and linking):

| Group | Tests | What is checked |
|---|---:|---|
| Lexer unit tests | 11 | token kinds, longest match, positions, comments, 6 error cases |
| Parser unit tests | 22 | precedence and associativity for 10 expressions, statements, signatures, 9 error cases |
| Checker unit tests | 24 | type annotation, forward calls, shadowing, return paths, error collection without cascades, 18 error cases |
| Codegen unit tests | 7 | IR verifies; allocas at -O0, none at -O2; `6*7` folds to `ret i32 42`; phi for `&&`; safety checks; JIT result |
| Golden programs | 14 × 3 | each `tests/programs/valid/*.em` run with the JIT at -O0 and -O2 and as a native -O2 executable; output must match the `.out` file and the exit code must match |
| Run-time errors | 3 × 2 + 1 | division by zero, out of bounds, negative index (JIT and native); output printed before the error is kept |
| Compile errors | 37 + 1 | each `tests/programs/invalid/*.em` must fail with the exact message in its `// expect:` line; caret rendering |

We checked the golden outputs by hand when we created them, and several also confirm known results (20! = 2432902008176640000, Ackermann(3,3) = 61, the longest Collatz chain below 10,000 starts at 6171). Running every valid program at both optimization levels and in both execution modes catches optimizer-sensitive bugs such as undefined behaviour, which would make -O0 and -O2 disagree.

## 6. Example: what the optimizer does

The Fibonacci function at -O0 (`python -m ember ir fib.em -O0`), exactly as generated:

```llvm
define internal i64 @"em.fib"(i64 %"n") {
entry:
  %"n.addr" = alloca i64
  br label %"body"
body:
  store i64 %"n", i64* %"n.addr"
  %"n.1" = load i64, i64* %"n.addr"
  %"cmp" = icmp slt i64 %"n.1", 2
  br i1 %"cmp", label %"if.then", label %"if.end"
if.then:
  %"n.2" = load i64, i64* %"n.addr"
  ret i64 %"n.2"
if.end:
  %"n.3" = load i64, i64* %"n.addr"
  %"sub" = sub i64 %"n.3", 1
  %".6" = call i64 @"em.fib"(i64 %"sub")
  %"n.4" = load i64, i64* %"n.addr"
  %"sub.1" = sub i64 %"n.4", 2
  %".7" = call i64 @"em.fib"(i64 %"sub.1")
  %"add" = add i64 %".6", %".7"
  ret i64 %"add"
}
```

At -O2 the stack slot is gone (mem2reg), the second recursive call has been turned into a loop with an accumulator (tail-recursion elimination), and the function uses the faster internal `fastcc` calling convention:

```llvm
define internal fastcc i64 @em.fib(i64 range(i64 0, 11) %n) unnamed_addr #0 {
entry:
  %cmp4 = icmp samesign ult i64 %n, 2
  br i1 %cmp4, label %common.ret, label %if.end
common.ret:
  %accumulator.tr.lcssa = phi i64 [ 0, %entry ], [ %add, %if.end ]
  %n.tr.lcssa = phi i64 [ %n, %entry ], [ %sub.1, %if.end ]
  %accumulator.ret.tr = add i64 %n.tr.lcssa, %accumulator.tr.lcssa
  ret i64 %accumulator.ret.tr
if.end:
  %n.tr6 = phi i64 [ %sub.1, %if.end ], [ %n, %entry ]
  %accumulator.tr5 = phi i64 [ %add, %if.end ], [ 0, %entry ]
  %sub = add nsw i64 %n.tr6, -1
  %.6 = tail call fastcc i64 @em.fib(i64 %sub)
  %sub.1 = add nsw i64 %n.tr6, -2
  %add = add i64 %.6, %accumulator.tr5
  %cmp = icmp samesign ult i64 %n.tr6, 4
  br i1 %cmp, label %common.ret, label %if.end
}
```

Because `main` always calls `fib(10)`, LLVM also inferred the value range `range(i64 0, 11)` for the parameter.

## 7. Performance evaluation

`python benchmarks/bench.py` compiles each benchmark at -O0 and -O2, runs each executable 5 times and keeps the best time, runs the equivalent Python program in `benchmarks/*.py`, and checks that all three print the same result. Machine: AMD Ryzen (Family 25 Model 68), Windows, Python 3.11.9, LLVM 22.1, linked with MinGW gcc. Times include process start-up; an empty Ember program takes **33.6 ms** to start on this machine.

### 7.1 IR size

| Benchmark | -O0 instr | -O2 instr | reduction | -O0 alloca | -O2 alloca | -O0 load+store | -O2 load+store |
|---|---:|---:|---:|---:|---:|---:|---:|
| collatz | 80 | 29 | 64% | 6 | 0 | 27 | 0 |
| fib | 23 | 18 | 22% | 1 | 0 | 5 | 0 |
| matmul | 200 | 78 | 61% | 18 | 3 | 64 | 6 |
| primes_trial | 65 | 27 | 58% | 5 | 0 | 21 | 0 |
| sieve | 61 | 27 | 56% | 5 | 1 | 21 | 2 |

At -O2, every scalar variable is promoted to an SSA register. The allocas that remain are the arrays themselves, and the loads and stores that remain are real array accesses.

### 7.2 Execution time

| Benchmark | Workload | Result | Ember -O0 | Ember -O2 | Python | -O2 vs -O0 | -O2 vs Python |
|---|---|---|---:|---:|---:|---:|---:|
| collatz | longest chain below 10⁶ | `837799 524` | 858.2 ms | 143.9 ms | 24180 ms | 6.0× | 168× |
| fib | recursive fib(35) | `9227465` | 79.7 ms | 52.8 ms | 2135 ms | 1.5× | 40× |
| matmul | 300×300 integer matrix product | `367192894` | 118.7 ms | 48.3 ms | 4455 ms | 2.5× | 92× |
| primes_trial | trial division below 10⁶ | `78498` | 206.9 ms | 160.6 ms | 5955 ms | 1.3× | 37× |
| sieve | sieve below 10⁷ | `664579` | 99.2 ms | 51.2 ms | 4292 ms | 1.9× | 84× |

All outputs matched between -O0, -O2 and Python, and they agree with known values (π(10⁶) = 78,498, π(10⁷) = 664,579, fib(35) = 9,227,465, and 837,799 starts the longest Collatz chain below 10⁶).

### 7.3 Discussion

* **Compiled vs interpreted.** Even unoptimized native code is 27–43× faster than CPython, because it does no bytecode dispatch, no boxing and no dynamic type checks. At -O2 the gap grows to 37–168×.
* **-O0 vs -O2.** The largest gains come from loop-heavy code with many variable accesses. In `collatz` (6×), mem2reg keeps `n` and `steps` in registers, and LLVM turns `% 2` and `/ 2` into bit operations after proving the divisor is non-zero and not -1, which removes our safety checks there. In `matmul` (2.5×), the loop counters, the running sum `s` and the index arithmetic stay in registers instead of going through memory on every iteration. `primes_trial` gains least because its run time is dominated by the hardware divide in `n % d`, which no optimization removes.
* **Start-up dominates short runs.** Subtracting the 33.6 ms start-up gives `fib` a more realistic -O2 speedup of 46.1 / 19.2 ≈ 2.4×. An earlier run with smaller inputs showed almost no difference for this reason, so we enlarged the workloads.
* **Cost of safety.** Bounds and division checks are cheap because their failure paths are marked `cold`/`noreturn`, and LLVM deletes them when it can prove they never fire. For example, in a loop `for i in 0..len(a) { s += a[i]; }`, no bounds check is left at -O2.
* **Compile time** is about 0.6 s per program for both levels. Most of it is starting Python and the external linker. The front end and IR generation take 5–12 ms, and LLVM parsing plus the -O2 pipeline take 30–45 ms.

## 8. Limitations and future work

* No heap allocation: arrays live on the stack and have a fixed size known at compile time. Dynamic arrays and a garbage collector were out of scope.
* Strings are immutable literals; there is no concatenation, comparison or input.
* No global variables, structs, floats or modules.
* The parser stops at the first syntax error; panic-mode recovery would allow reporting several.
* Possible extensions: debug information (DWARF) through llvmlite's metadata API, a `read_int()` builtin, structs, and a small standard library written in Ember itself.

## 9. How to reproduce

```powershell
pip install -r requirements.txt
python -m pytest                         # 151 tests
python -m ember run examples/hanoi.em    # JIT
python -m ember build examples/sort.em   # native executable
python -m ember ir examples/fib.em -O2   # inspect optimized IR
python benchmarks/bench.py               # regenerates benchmarks/results.md
```

## References

1. A. V. Aho, M. S. Lam, R. Sethi and J. D. Ullman, *Compilers: Principles, Techniques, and Tools*, 2nd ed. Pearson, 2006.
2. LLVM Project, "LLVM Language Reference Manual." https://llvm.org/docs/LangRef.html
3. LLVM Project, "My First Language Frontend with LLVM (Kaleidoscope) Tutorial." https://llvm.org/docs/tutorial/
4. Numba Project, "llvmlite Documentation." https://llvmlite.readthedocs.io
