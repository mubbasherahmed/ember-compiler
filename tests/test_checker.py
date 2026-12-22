import pytest

from ember import astnodes as A
from ember.checker import check
from ember.errors import EmberErrors
from ember.parser import parse
from ember.types import BOOL, INT, STRING, ArrayType


def analyze(src):
    return check(parse(src))


def errors(src):
    with pytest.raises(EmberErrors) as exc:
        analyze(src)
    return [e.message for e in exc.value.errors]


def test_expressions_are_annotated_with_types():
    prog = analyze("""
        fn f(n: int) -> bool { return n > 0; }
        fn main() {
            let a = 1 + 2;
            let b = f(a) && true;
            let c = "s";
            let d = [1, 2, 3];
            let e = d[0];
        }
    """)
    lets = prog.functions[1].body.stmts
    assert [s.ty for s in lets] == [INT, BOOL, STRING, ArrayType(INT, 3), INT]
    assert lets[1].init.left.ty == BOOL


def test_functions_can_be_used_before_definition():
    analyze("fn main() { print(later(1)); } fn later(x: int) -> int { return x; }")


def test_shadowing_in_inner_scope_is_allowed():
    analyze("fn main() { let x = 1; { let x = true; print(x); } print(x + 1); }")


def test_all_paths_return():
    analyze("""
        fn a(n: int) -> int { if n > 0 { return 1; } else { return 2; } }
        fn b(n: int) -> int { while true { if n > 0 { return n; } n += 1; } }
        fn c(n: int) -> int { { return n; } }
        fn main() { }
    """)


def test_infinite_loop_with_break_does_not_count_as_returning():
    assert "may reach its end without returning a value" in errors(
        "fn f() -> int { while true { break; } } fn main() { }"
    )[0]


def test_errors_are_collected_and_do_not_cascade():
    msgs = errors("""
        fn main() {
            let x = undefined_name + 1;
            let y: int = x;
            print(x * 2);
            let z: bool = 5;
        }
    """)
    # `x` has no known type, so its later uses are not reported again.
    assert msgs == [
        "undefined variable 'undefined_name'",
        "cannot initialize variable 'z' of type bool with a value of type int",
    ]


@pytest.mark.parametrize("src, message", [
    ("fn main() { let a = [1, 2]; a = [3, 4]; }", "cannot assign to a whole array"),
    ("fn main() { let s = \"a\"; s += \"b\"; }", "operator '+=' needs int operands"),
    ("fn main() { print(len(5)); }", "len() needs an array, found int"),
    ("fn f() -> [int; 2] { } fn main() { }", "functions cannot return arrays"),
    ("fn main() -> bool { return true; }", "'main' must return int or nothing"),
    ("fn main() { let f = 1; f(); }", "'f' is a variable, not a function"),
    ("fn g() { } fn main() { let x = g; }", "function 'g' used as a value"),
    ("fn main() { continue; }", "'continue' outside of a loop"),
    ("fn main() { for i in 0..true { } }", "range bounds must be int, found bool"),
    ("fn main() { let a = [0; 2]; print(a[true]); }", "array index must be int, found bool"),
    ("fn main() { print(-true); }", "operator '-' needs a int operand, found bool"),
    ("fn main() { print(!1); }", "operator '!' needs a bool operand, found int"),
    ("fn main() { print(1 == true); }", "cannot compare int with bool"),
    ("fn main() { let a = [1]; print(a); }", "cannot print a value of type [int; 1]"),
    ("fn len() { } fn main() { }", "'len' is a built-in function"),
    ("fn f() -> int { return; } fn main() { }", "function 'f' must return a value of type int"),
    ("fn main() { x = 1; }", "assignment to undeclared variable 'x'"),
    ("fn main() { let a: [int; 0]; }", "array size must be positive"),
])
def test_semantic_errors(src, message):
    msgs = errors(src)
    assert any(message in m for m in msgs), msgs
