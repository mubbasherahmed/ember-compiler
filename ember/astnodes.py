"""Abstract syntax tree node definitions.

Expression nodes carry a `ty` slot that the semantic analyzer fills in; the
code generator relies on it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .errors import Span
from .types import Type


# ---------------------------------------------------------------- type syntax
@dataclass
class TypeExpr:
    span: Span


@dataclass
class NamedType(TypeExpr):
    name: str  # "int" | "bool" | "string"


@dataclass
class ArrayTypeExpr(TypeExpr):
    elem: TypeExpr
    size: int


# ---------------------------------------------------------------- expressions
@dataclass
class Expr:
    span: Span
    ty: Optional[Type] = field(default=None, init=False, compare=False)


@dataclass
class IntLit(Expr):
    value: int


@dataclass
class BoolLit(Expr):
    value: bool


@dataclass
class StringLit(Expr):
    value: str


@dataclass
class ArrayLit(Expr):
    elements: list[Expr]


@dataclass
class ArrayRepeat(Expr):
    """`[value; count]` – an array of `count` copies of `value`."""

    value: Expr
    count: int


@dataclass
class Name(Expr):
    ident: str


@dataclass
class Unary(Expr):
    op: str  # "-" | "!"
    operand: Expr


@dataclass
class Binary(Expr):
    op: str
    left: Expr
    right: Expr


@dataclass
class Call(Expr):
    callee: str
    args: list[Expr]


@dataclass
class Index(Expr):
    array: Expr
    index: Expr


# ---------------------------------------------------------------- statements
@dataclass
class Stmt:
    span: Span


@dataclass
class Let(Stmt):
    name: str
    type_expr: Optional[TypeExpr]
    init: Optional[Expr]
    ty: Optional[Type] = field(default=None, init=False, compare=False)


@dataclass
class Assign(Stmt):
    target: Expr  # Name or Index
    op: str  # "=", "+=", "-=", ...
    value: Expr


@dataclass
class ExprStmt(Stmt):
    expr: Expr


@dataclass
class Block(Stmt):
    stmts: list[Stmt]


@dataclass
class If(Stmt):
    cond: Expr
    then: Block
    otherwise: Optional[Stmt]  # Block or If (else-if chain) or None


@dataclass
class While(Stmt):
    cond: Expr
    body: Block


@dataclass
class For(Stmt):
    """`for i in start..end { ... }` – end is exclusive and evaluated once."""

    var: str
    start: Expr
    end: Expr
    body: Block


@dataclass
class Return(Stmt):
    value: Optional[Expr]


@dataclass
class Break(Stmt):
    pass


@dataclass
class Continue(Stmt):
    pass


@dataclass
class Print(Stmt):
    args: list[Expr]


# ---------------------------------------------------------------- top level
@dataclass
class Param:
    name: str
    type_expr: TypeExpr
    span: Span
    ty: Optional[Type] = field(default=None, init=False, compare=False)


@dataclass
class Function:
    name: str
    params: list[Param]
    ret_expr: Optional[TypeExpr]
    body: Block
    span: Span
    ret: Optional[Type] = field(default=None, init=False, compare=False)


@dataclass
class Program:
    functions: list[Function]


# ---------------------------------------------------------------- pretty printer
def dump(node, indent: int = 0) -> str:
    """Render an AST as an indented tree (used by `ember ast`)."""
    pad = "  " * indent
    if isinstance(node, list):
        return "\n".join(dump(n, indent) for n in node)
    if not hasattr(node, "__dataclass_fields__"):
        return pad + repr(node)
    name = type(node).__name__
    simple, children = [], []
    for fname in node.__dataclass_fields__:
        if fname in ("span",):
            continue
        val = getattr(node, fname)
        if fname == "ty":
            if val is not None:
                simple.append(f"ty={val}")
            continue
        if fname == "ret" and isinstance(node, Function):
            if val is not None:
                simple.append(f"ret={val}")
            continue
        if isinstance(val, (Expr, Stmt, TypeExpr, Function, Param, Program)):
            children.append((fname, val))
        elif isinstance(val, list) and val and hasattr(val[0], "__dataclass_fields__"):
            children.append((fname, val))
        elif isinstance(val, list):
            simple.append(f"{fname}=[]")
        elif val is not None:
            simple.append(f"{fname}={val!r}")
    head = f"{pad}{name}" + (f"({', '.join(simple)})" if simple else "")
    lines = [head]
    for fname, val in children:
        lines.append(f"{pad}  .{fname}:")
        lines.append(dump(val, indent + 2))
    return "\n".join(lines)
