import pytest

from ember import astnodes as A
from ember.errors import EmberError
from ember.parser import parse


def body(src):
    return parse("fn main() {" + src + "}").functions[0].body.stmts


def expr(src):
    stmt = body(f"let _x = {src};")[0]
    return stmt.init


def show(e):
    """Fully parenthesised rendering of an expression tree."""
    if isinstance(e, A.Binary):
        return f"({show(e.left)} {e.op} {show(e.right)})"
    if isinstance(e, A.Unary):
        return f"({e.op}{show(e.operand)})"
    if isinstance(e, A.IntLit):
        return str(e.value)
    if isinstance(e, A.Name):
        return e.ident
    if isinstance(e, A.Call):
        return f"{e.callee}({', '.join(show(a) for a in e.args)})"
    if isinstance(e, A.Index):
        return f"{show(e.array)}[{show(e.index)}]"
    if isinstance(e, A.BoolLit):
        return str(e.value).lower()
    raise TypeError(e)


@pytest.mark.parametrize("src, tree", [
    ("1 + 2 * 3", "(1 + (2 * 3))"),
    ("1 - 2 - 3", "((1 - 2) - 3)"),
    ("a || b && c", "(a || (b && c))"),
    ("a == b < c", "(a == (b < c))"),
    ("-a * b", "((-a) * b)"),
    ("!a && b", "((!a) && b)"),
    ("(1 + 2) * 3", "((1 + 2) * 3)"),
    ("f(1, g(2)) + a[i + 1]", "(f(1, g(2)) + a[(i + 1)])"),
    ("1 + 2 < 3 * 4 && true", "(((1 + 2) < (3 * 4)) && true)"),
    ("10 % 3 / 2", "((10 % 3) / 2)"),
])
def test_precedence_climbing(src, tree):
    assert show(expr(src)) == tree


def test_negative_literal_is_folded():
    e = expr("-9223372036854775808")
    assert isinstance(e, A.IntLit) and e.value == -(2**63)


def test_function_signature():
    fn = parse("fn f(a: int, b: [bool; 4]) -> string { return \"x\"; }").functions[0]
    assert fn.name == "f"
    assert [p.name for p in fn.params] == ["a", "b"]
    assert isinstance(fn.params[1].type_expr, A.ArrayTypeExpr)
    assert fn.params[1].type_expr.size == 4
    assert isinstance(fn.ret_expr, A.NamedType) and fn.ret_expr.name == "string"


def test_statements():
    stmts = body("""
        let a: int = 1;
        let b = [0; 3];
        a += 2;
        b[1] = a;
        if a > 1 { } else if a < 0 { } else { }
        while false { break; continue; }
        for i in 0..10 { }
        print(a, "x");
        { }
        f();
        return;
    """)
    assert [type(s).__name__ for s in stmts] == [
        "Let", "Let", "Assign", "Assign", "If", "While", "For", "Print", "Block", "ExprStmt", "Return",
    ]
    assert stmts[2].op == "+="
    assert isinstance(stmts[1].init, A.ArrayRepeat) and stmts[1].init.count == 3
    assert isinstance(stmts[4].otherwise, A.If)
    assert isinstance(stmts[4].otherwise.otherwise, A.Block)


@pytest.mark.parametrize("src, message", [
    ("fn main() { let x = 1 }", "expected ';' after variable declaration, found '}'"),
    ("fn main() { x = ; }", "expected an expression, found ';'"),
    ("fn main() { 1 = 2; }", "invalid assignment target"),
    ("fn main( { }", "expected parameter name"),
    ("fn main() -> float { }", "expected a type, found 'float'"),
    ("fn main() { let a = []; }", "empty array literals are not allowed"),
    ("fn main() { for i 0..2 { } }", "expected 'in' after loop variable"),
    ("fn main() {", "expected '}' before end of file"),
    ("main() { }", "expected 'fn' to start a function"),
])
def test_parse_errors(src, message):
    with pytest.raises(EmberError) as exc:
        parse(src)
    assert message in exc.value.message
    assert exc.value.phase == "parser"
