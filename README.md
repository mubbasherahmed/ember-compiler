# Ember

Ember is a compiler for a small, statically typed imperative language. It is written in Python and produces native executables through LLVM: a hand-written lexer, a recursive-descent parser, a type checker and an LLVM IR generator (via [llvmlite](https://llvmlite.readthedocs.io)) feed LLVM's optimizer and code generator. Programs can be JIT-compiled and run directly, or compiled to an object file and linked into an executable.

```text
source.em ──► lexer ──► parser ──► semantic analysis ──► IR generation ──► LLVM passes ──┬─► JIT (MCJIT)
             tokens      AST        typed AST            LLVM IR (allocas)   SSA IR        └─► object file ─► linker ─► executable
```

## Quick start

Requirements: Python 3.10+, `pip install -r requirements.txt` (llvmlite and pytest). To build native executables you also need a C compiler to link with: `clang` or `gcc`, or set the `CC` environment variable. On Windows, MSYS2's `gcc` works. JIT mode needs no C compiler.

```powershell
pip install -r requirements.txt
python -m ember run examples/fib.em            # JIT-compile and run
python -m ember build examples/fib.em -O2      # native executable (examples/fib.exe)
python -m pytest                               # run the test suite
python benchmarks/bench.py                     # -O0 vs -O2 vs Python
```

## Command-line interface

`python -m ember <command> FILE [options]`

| Command | What it does |
|---|---|
| `run FILE [-O n]` | JIT-compile and run; the exit code is `main`'s return value (default `-O0`) |
| `build FILE [-O n] [-o OUT] [--emit-obj PATH]` | compile and link a native executable (default `-O2`) |
| `ir FILE [-O n] [-o OUT]` | print the LLVM IR; `-O0` shows the IR exactly as generated |
| `asm FILE [-O n] [-o OUT]` | print the machine assembly |
| `check FILE` | lex, parse and type-check only |
| `tokens FILE` | print the token stream |
| `ast FILE [--raw]` | print the AST (type-annotated unless `--raw`) |
| `stats FILE [-O n]` | compare IR size (instructions, allocas, loads, stores) at -O0 and -O*n* |

Exit codes: `0` success (or `main`'s value), `1` compile error, `2` I/O or link error, `101` run-time error.

## The language

```rust
// Comments: // to end of line, or /* block */
fn gcd(a: int, b: int) -> int {
    while b != 0 {
        let t = a % b;      // type inferred as int
        a = b;              // parameters are mutable local copies
        b = t;
    }
    return a;
}

fn main() -> int {
    let primes = [2, 3, 5, 7, 11];       // [int; 5]
    let total: int = 0;
    for i in 0..len(primes) {             // end is exclusive
        if primes[i] == 5 { continue; }
        total += primes[i];
    }
    print("total:", total, "gcd:", gcd(84, 36));
    return 0;                             // becomes the process exit code
}
```

### Types

| Type | Values | LLVM type |
|---|---|---|
| `int` | 64-bit signed integers; overflow wraps (two's complement) | `i64` |
| `bool` | `true`, `false` | `i1` |
| `string` | string literals (UTF-8, escapes `\n \t \r \0 \\ \"`); can be stored, passed and printed | `i8*` |
| `[T; N]` | fixed-size array of `int`, `bool` or `string` | `[N x T]` |

### Declarations and statements

* `let x: T = e;`, `let x = e;` (type inferred), `let x: T;` (zero value: `0`, `false`, `""`, or all-zero array). All variables are mutable.
* Assignment `x = e;` plus compound `+= -= *= /= %=` on `int` variables and array elements.
* `if cond { } else if cond { } else { }`, `while cond { }`, and `for i in a..b { }`, where the end `b` is evaluated once and the loop variable is read-only. `break` and `continue` work in both kinds of loop.
* `return e;` / `return;`. Functions may be declared in any order and may be recursive or mutually recursive.
* `print(a, b, ...)` prints its arguments separated by spaces, followed by a newline.
* Block scoping: an inner block may shadow an outer variable; redeclaring a name in the same scope is an error.

### Operators (lowest to highest precedence)

`||` · `&&` · `==` `!=` · `<` `<=` `>` `>=` · `+` `-` · `*` `/` `%` · unary `-` `!`

`&&` and `||` short-circuit. `/` and `%` truncate toward zero, as in C. `==`/`!=` work on `int` and `bool`.

### Arrays

* Created only by a literal: `[1, 2, 3]`, the repeat form `[0; 1000]`, or a typed `let a: [int; 8];` (zero-filled).
* `a[i]` is bounds-checked at run time, and constant indices are also checked at compile time. `len(a)` is a compile-time constant.
* Arrays are passed to functions **by reference**: a function can modify the caller's array. Arrays cannot be copied, assigned as a whole or returned.

### Run-time errors

Division or remainder by zero and out-of-bounds indexing stop the program with exit code 101:

```text
runtime error: array index out of bounds (line 7)
```

## Error messages

Errors show the phase, the position, the source line and a caret. The semantic analyzer reports every error it finds, not just the first:

```text
prog.em:3:19: semantic error: cannot initialize variable 'a' of type bool with a value of type int
   3 |     let a: bool = 1;
                         ^
prog.em:4:11: semantic error: undefined variable 'b'
   4 |     print(b);
                 ^
2 errors found.
```

## Project layout

```text
ember/
  lexer.py       phase 1  hand-written scanner → tokens
  parser.py      phase 2  recursive descent + precedence climbing → AST
  astnodes.py             AST node classes and tree printer
  checker.py     phase 3  scoped symbol tables, type checking, return-path analysis
  types.py                int / bool / string / array types
  codegen.py     phase 4  llvmlite IR builder → LLVM IR (stack slots for mem2reg)
  driver.py      phase 5  verification, optimization pipeline, JIT, object emission, linking
  runtime/ember_runtime.c run-time support linked into native executables
  cli.py                  command-line interface
  errors.py               diagnostics with source positions
docs/grammar.ebnf         the formal grammar
docs/report.md            final project report
examples/                 sample programs
tests/                    pytest suite (unit tests and golden programs)
benchmarks/               benchmark programs, Python equivalents, bench.py, results.md
```

## Tests

`python -m pytest` runs 151 tests:

* unit tests for the lexer, parser (precedence), checker and code generator (IR validity, mem2reg, constant folding, JIT);
* **golden-output tests**: every program in `tests/programs/valid/` is run with the JIT at -O0 and -O2 and as a native -O2 executable, and its output must equal the `.out` file;
* **run-time error tests** (`tests/programs/runtime/`) in both JIT and native mode;
* **error-message tests**: each program in `tests/programs/invalid/` must fail with the message in its `// expect:` line.

Native tests are skipped automatically when no C compiler is available.

## Authors

Mubbasher Ahmed (f2023-628), Muhammad Abdul Rehman Khan (f2023-005), Rana Sarim Maqbool (f2023-025)
