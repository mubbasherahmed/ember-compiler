"""Phase 3: semantic analysis.

Resolves names with a stack of scoped symbol tables, computes and checks the
type of every expression, and validates calls, returns and control flow.
Errors are collected so that several can be reported at once; an expression
whose type could not be determined gets `ty = None`, which silences follow-up
errors about the same expression.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import astnodes as A
from .errors import EmberError, EmberErrors, Span
from .lexer import INT_MAX
from .types import BOOL, INT, STRING, VOID, ArrayType, Type, is_scalar

BUILTINS = {"len"}


@dataclass
class VarSymbol:
    name: str
    ty: Type
    mutable: bool = True
    is_param: bool = False


@dataclass
class FuncSymbol:
    name: str
    params: list[Type]
    ret: Type
    node: A.Function


class Scope:
    def __init__(self, parent: "Scope | None" = None):
        self.parent = parent
        self.names: dict[str, VarSymbol] = {}

    def lookup(self, name: str) -> VarSymbol | None:
        s: Scope | None = self
        while s is not None:
            if name in s.names:
                return s.names[name]
            s = s.parent
        return None


class Checker:
    def __init__(self):
        self.errors: list[EmberError] = []
        self.funcs: dict[str, FuncSymbol] = {}
        self.scope: Scope = Scope()
        self.current: FuncSymbol | None = None
        self.loop_depth = 0

    # -- helpers ---------------------------------------------------------
    def error(self, msg: str, span: Span) -> None:
        self.errors.append(EmberError(msg, span, "semantic"))

    def push(self) -> None:
        self.scope = Scope(self.scope)

    def pop(self) -> None:
        assert self.scope.parent is not None
        self.scope = self.scope.parent

    def declare(self, name: str, sym: VarSymbol, span: Span) -> None:
        if name in self.scope.names:
            self.error(f"variable '{name}' is already declared in this scope", span)
        if name in self.funcs or name in BUILTINS:
            self.error(f"variable '{name}' shadows a function of the same name", span)
        self.scope.names[name] = sym

    def resolve_type(self, t: A.TypeExpr) -> Type | None:
        if isinstance(t, A.NamedType):
            return {"int": INT, "bool": BOOL, "string": STRING}[t.name]
        assert isinstance(t, A.ArrayTypeExpr)
        elem = self.resolve_type(t.elem)
        if elem is None:
            return None
        if not is_scalar(elem):
            self.error("array elements must be int, bool or string", t.elem.span)
            return None
        if t.size <= 0:
            self.error("array size must be positive", t.span)
            return None
        return ArrayType(elem, t.size)

    # -- program ---------------------------------------------------------
    def check(self, prog: A.Program) -> None:
        # Pass 1: collect signatures so that functions can call each other
        # regardless of declaration order (and recurse).
        for fn in prog.functions:
            if fn.name in self.funcs:
                self.error(f"function '{fn.name}' is already defined", fn.span)
                continue
            if fn.name in BUILTINS:
                self.error(f"'{fn.name}' is a built-in function and cannot be redefined", fn.span)
                continue
            ptypes = []
            for p in fn.params:
                p.ty = self.resolve_type(p.type_expr)
                ptypes.append(p.ty)
            ret = VOID
            if fn.ret_expr is not None:
                r = self.resolve_type(fn.ret_expr)
                if isinstance(r, ArrayType):
                    self.error("functions cannot return arrays", fn.ret_expr.span)
                    r = None
                ret = r if r is not None else VOID
            fn.ret = ret
            self.funcs[fn.name] = FuncSymbol(fn.name, ptypes, ret, fn)

        main = self.funcs.get("main")
        if main is None:
            self.errors.append(EmberError("program has no 'main' function", None, "semantic"))
        else:
            if main.params:
                self.error("'main' must not take parameters", main.node.span)
            if main.ret not in (INT, VOID):
                self.error("'main' must return int or nothing", main.node.span)

        # Pass 2: check bodies.
        for fn in prog.functions:
            if self.funcs.get(fn.name) is not None and self.funcs[fn.name].node is fn:
                self.function(fn)

        if self.errors:
            raise EmberErrors(self.errors)

    def function(self, fn: A.Function) -> None:
        self.current = self.funcs[fn.name]
        self.push()
        for p in fn.params:
            if p.ty is not None:
                self.declare(p.name, VarSymbol(p.name, p.ty, True, True), p.span)
        self.block(fn.body, new_scope=False)
        self.pop()
        if fn.ret != VOID and not returns(fn.body):
            self.error(f"function '{fn.name}' may reach its end without returning a value", fn.span)
        self.current = None

    # -- statements --------------------------------------------------------
    def block(self, b: A.Block, new_scope: bool = True) -> None:
        if new_scope:
            self.push()
        for s in b.stmts:
            self.stmt(s)
        if new_scope:
            self.pop()

    def stmt(self, s: A.Stmt) -> None:
        method = getattr(self, "stmt_" + type(s).__name__)
        method(s)

    def stmt_Block(self, s: A.Block) -> None:
        self.block(s)

    def stmt_Let(self, s: A.Let) -> None:
        declared = self.resolve_type(s.type_expr) if s.type_expr is not None else None
        if s.type_expr is not None and declared is None:
            return
        init_ty = None
        if s.init is not None:
            if isinstance(s.init, (A.ArrayLit, A.ArrayRepeat)) or not isinstance(declared, ArrayType):
                init_ty = self.expr(s.init)
            if isinstance(declared, ArrayType) and not isinstance(s.init, (A.ArrayLit, A.ArrayRepeat)):
                self.error("arrays can only be initialized with an array literal (arrays are not copied)", s.init.span)
                return
            if init_ty == VOID:
                self.error("cannot initialize a variable with a function that returns nothing", s.init.span)
                return
            if isinstance(init_ty, ArrayType) and not isinstance(s.init, (A.ArrayLit, A.ArrayRepeat)):
                self.error("arrays can only be initialized with an array literal (arrays are not copied)", s.init.span)
                return
        ty = declared if declared is not None else init_ty
        if declared is not None and init_ty is not None and declared != init_ty:
            self.error(
                f"cannot initialize variable '{s.name}' of type {declared} with a value of type {init_ty}",
                s.init.span,
            )
        if ty is None:
            ty = declared  # may still be None after an error in init
        if ty is None:
            # Declare it anyway with no type so later uses do not report "undefined".
            self.scope.names.setdefault(s.name, VarSymbol(s.name, None))  # type: ignore[arg-type]
            return
        s.ty = ty
        self.declare(s.name, VarSymbol(s.name, ty), s.span)

    def stmt_Assign(self, s: A.Assign) -> None:
        if isinstance(s.target, A.Name):
            sym = self.scope.lookup(s.target.ident)
            if sym is None:
                self.error(f"assignment to undeclared variable '{s.target.ident}'", s.target.span)
                self.expr(s.value)
                return
            if not sym.mutable:
                self.error(f"cannot assign to loop variable '{sym.name}'", s.target.span)
            if isinstance(sym.ty, ArrayType):
                self.error("cannot assign to a whole array; assign its elements instead", s.target.span)
                self.expr(s.value)
                return
            s.target.ty = sym.ty
            target_ty = sym.ty
        else:
            target_ty = self.expr(s.target)
        value_ty = self.expr(s.value)
        if target_ty is None or value_ty is None:
            return
        if s.op != "=":
            if target_ty != INT or value_ty != INT:
                self.error(f"operator '{s.op}' needs int operands, found {target_ty} and {value_ty}", s.span)
            return
        if target_ty != value_ty:
            self.error(f"cannot assign a value of type {value_ty} to a variable of type {target_ty}", s.value.span)

    def stmt_ExprStmt(self, s: A.ExprStmt) -> None:
        self.expr(s.expr, allow_void=True)
        if not isinstance(s.expr, A.Call):
            self.error("expression result is unused (only calls can be used as statements)", s.span)

    def cond(self, e: A.Expr, what: str) -> None:
        t = self.expr(e)
        if t is not None and t != BOOL:
            self.error(f"{what} condition must be bool, found {t}", e.span)

    def stmt_If(self, s: A.If) -> None:
        self.cond(s.cond, "if")
        self.block(s.then)
        if s.otherwise is not None:
            self.stmt(s.otherwise)

    def stmt_While(self, s: A.While) -> None:
        self.cond(s.cond, "while")
        self.loop_depth += 1
        self.block(s.body)
        self.loop_depth -= 1

    def stmt_For(self, s: A.For) -> None:
        for bound in (s.start, s.end):
            t = self.expr(bound)
            if t is not None and t != INT:
                self.error(f"range bounds must be int, found {t}", bound.span)
        self.push()
        self.declare(s.var, VarSymbol(s.var, INT, mutable=False), s.span)
        self.loop_depth += 1
        self.block(s.body)
        self.loop_depth -= 1
        self.pop()

    def stmt_Return(self, s: A.Return) -> None:
        assert self.current is not None
        ret = self.current.ret
        if s.value is None:
            if ret != VOID:
                self.error(f"function '{self.current.name}' must return a value of type {ret}", s.span)
            return
        t = self.expr(s.value, allow_void=True)
        if ret == VOID:
            self.error(f"function '{self.current.name}' does not return a value", s.value.span)
        elif t is not None and t != ret:
            self.error(f"return type mismatch: expected {ret}, found {t}", s.value.span)

    def stmt_Break(self, s: A.Break) -> None:
        if self.loop_depth == 0:
            self.error("'break' outside of a loop", s.span)

    def stmt_Continue(self, s: A.Continue) -> None:
        if self.loop_depth == 0:
            self.error("'continue' outside of a loop", s.span)

    def stmt_Print(self, s: A.Print) -> None:
        for a in s.args:
            t = self.expr(a, allow_void=True)
            if t is not None and not is_scalar(t):
                self.error(f"cannot print a value of type {t}", a.span)

    # -- expressions -------------------------------------------------------
    def expr(self, e: A.Expr, allow_void: bool = False) -> Type | None:
        t = getattr(self, "expr_" + type(e).__name__)(e)
        if t == VOID and not allow_void:
            self.error("this function call does not return a value", e.span)
            t = None
        e.ty = t
        return t

    def expr_IntLit(self, e: A.IntLit) -> Type | None:
        if e.value > INT_MAX:
            self.error(f"integer literal {e.value} does not fit in 64 bits", e.span)
        return INT

    def expr_BoolLit(self, e: A.BoolLit) -> Type | None:
        return BOOL

    def expr_StringLit(self, e: A.StringLit) -> Type | None:
        return STRING

    def expr_ArrayLit(self, e: A.ArrayLit) -> Type | None:
        types = [self.expr(x) for x in e.elements]
        if any(t is None for t in types):
            return None
        first = types[0]
        if not is_scalar(first):
            self.error("array elements must be int, bool or string", e.elements[0].span)
            return None
        for x, t in zip(e.elements, types):
            if t != first:
                self.error(f"array elements must all have the same type: expected {first}, found {t}", x.span)
                return None
        return ArrayType(first, len(types))

    def expr_ArrayRepeat(self, e: A.ArrayRepeat) -> Type | None:
        t = self.expr(e.value)
        if e.count <= 0:
            self.error("array size must be positive", e.span)
            return None
        if t is None:
            return None
        if not is_scalar(t):
            self.error("array elements must be int, bool or string", e.value.span)
            return None
        return ArrayType(t, e.count)

    def expr_Name(self, e: A.Name) -> Type | None:
        sym = self.scope.lookup(e.ident)
        if sym is None:
            if e.ident in self.funcs:
                self.error(f"function '{e.ident}' used as a value (did you mean to call it?)", e.span)
            else:
                self.error(f"undefined variable '{e.ident}'", e.span)
            return None
        return sym.ty

    def expr_Unary(self, e: A.Unary) -> Type | None:
        t = self.expr(e.operand)
        if t is None:
            return None
        want = INT if e.op == "-" else BOOL
        if t != want:
            self.error(f"operator '{e.op}' needs a {want} operand, found {t}", e.span)
            return None
        return want

    def expr_Binary(self, e: A.Binary) -> Type | None:
        lt = self.expr(e.left)
        rt = self.expr(e.right)
        if lt is None or rt is None:
            return None
        op = e.op
        if op in ("+", "-", "*", "/", "%"):
            if lt == INT and rt == INT:
                return INT
            self.error(f"operator '{op}' needs int operands, found {lt} and {rt}", e.span)
            return None
        if op in ("<", "<=", ">", ">="):
            if lt == INT and rt == INT:
                return BOOL
            self.error(f"operator '{op}' needs int operands, found {lt} and {rt}", e.span)
            return None
        if op in ("==", "!="):
            if lt != rt:
                self.error(f"cannot compare {lt} with {rt}", e.span)
                return None
            if lt not in (INT, BOOL):
                self.error(f"operator '{op}' is not supported for type {lt}", e.span)
                return None
            return BOOL
        if op in ("&&", "||"):
            if lt == BOOL and rt == BOOL:
                return BOOL
            self.error(f"operator '{op}' needs bool operands, found {lt} and {rt}", e.span)
            return None
        raise AssertionError(op)

    def expr_Call(self, e: A.Call) -> Type | None:
        if e.callee == "len":
            if len(e.args) != 1:
                self.error(f"len() takes 1 argument but {len(e.args)} were given", e.span)
                for a in e.args:
                    self.expr(a)
                return INT
            t = self.expr(e.args[0])
            if t is not None and not isinstance(t, ArrayType):
                self.error(f"len() needs an array, found {t}", e.args[0].span)
            return INT
        fn = self.funcs.get(e.callee)
        if fn is None:
            if self.scope.lookup(e.callee) is not None:
                self.error(f"'{e.callee}' is a variable, not a function", e.span)
            else:
                self.error(f"call to undefined function '{e.callee}'", e.span)
            for a in e.args:
                self.expr(a)
            return None
        if len(e.args) != len(fn.params):
            self.error(
                f"function '{fn.name}' takes {len(fn.params)} argument{'s' if len(fn.params) != 1 else ''} "
                f"but {len(e.args)} {'were' if len(e.args) != 1 else 'was'} given",
                e.span,
            )
            for a in e.args:
                self.expr(a)
            return fn.ret
        for i, (a, pt) in enumerate(zip(e.args, fn.params), 1):
            at = self.expr(a)
            if at is None or pt is None:
                continue
            if at != pt:
                self.error(f"argument {i} of '{fn.name}' must be {pt}, found {at}", a.span)
            elif isinstance(pt, ArrayType) and not isinstance(a, A.Name):
                self.error("array arguments must be array variables", a.span)
        return fn.ret

    def expr_Index(self, e: A.Index) -> Type | None:
        at = self.expr(e.array)
        it = self.expr(e.index)
        if at is None:
            return None
        if not isinstance(at, ArrayType):
            self.error(f"cannot index a value of type {at}", e.span)
            return None
        if not isinstance(e.array, A.Name):
            self.error("only array variables can be indexed", e.array.span)
            return None
        if it is not None and it != INT:
            self.error(f"array index must be int, found {it}", e.index.span)
        idx = const_int(e.index)
        if idx is not None and not (0 <= idx < at.size):
            self.error(f"index {idx} is out of bounds for array of size {at.size}", e.index.span)
        return at.elem


def const_int(e: A.Expr) -> int | None:
    if isinstance(e, A.IntLit):
        return e.value
    if isinstance(e, A.Unary) and e.op == "-":
        v = const_int(e.operand)
        return None if v is None else -v
    return None


def returns(s: A.Stmt) -> bool:
    """True if executing `s` always ends in a `return` (conservative)."""
    if isinstance(s, A.Return):
        return True
    if isinstance(s, A.Block):
        return any(returns(x) for x in s.stmts)
    if isinstance(s, A.If):
        return s.otherwise is not None and returns(s.then) and returns(s.otherwise)
    if isinstance(s, A.While):
        # `while true { ... }` without a break never falls through.
        return isinstance(s.cond, A.BoolLit) and s.cond.value and not has_break(s.body)
    return False


def has_break(s: A.Stmt) -> bool:
    if isinstance(s, A.Break):
        return True
    if isinstance(s, A.Block):
        return any(has_break(x) for x in s.stmts)
    if isinstance(s, A.If):
        return has_break(s.then) or (s.otherwise is not None and has_break(s.otherwise))
    return False  # a break inside a nested loop belongs to that loop


def check(prog: A.Program) -> A.Program:
    Checker().check(prog)
    return prog
