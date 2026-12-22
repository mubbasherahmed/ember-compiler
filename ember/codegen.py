"""Phase 4: LLVM IR generation with llvmlite's IR builder.

Every local variable gets a stack slot (`alloca`) in the function's entry
block; LLVM's mem2reg/SROA passes later promote these slots to SSA registers.
Run-time services (printing, panics) are external `ember_rt_*` functions
supplied either by `runtime.py` (native builds) or by Python callbacks (JIT).
"""

from __future__ import annotations

from llvmlite import ir

from . import astnodes as A
from .types import BOOL, INT, STRING, VOID, ArrayType, Type

I1 = ir.IntType(1)
I8 = ir.IntType(8)
I32 = ir.IntType(32)
I64 = ir.IntType(64)
I8P = I8.as_pointer()
VOID_T = ir.VoidType()

# Names of the run-time support functions and their LLVM signatures.
RUNTIME_SIGS = {
    "ember_rt_print_int": ir.FunctionType(VOID_T, [I64]),
    "ember_rt_print_bool": ir.FunctionType(VOID_T, [I32]),
    "ember_rt_print_str": ir.FunctionType(VOID_T, [I8P]),
    "ember_rt_print_space": ir.FunctionType(VOID_T, []),
    "ember_rt_print_newline": ir.FunctionType(VOID_T, []),
    "ember_rt_panic": ir.FunctionType(VOID_T, [I8P, I64]),
}


def llvm_type(t: Type) -> ir.Type:
    if t == INT:
        return I64
    if t == BOOL:
        return I1
    if t == STRING:
        return I8P
    if t == VOID:
        return VOID_T
    if isinstance(t, ArrayType):
        return ir.ArrayType(llvm_type(t.elem), t.size)
    raise TypeError(t)


def mangle(name: str) -> str:
    """User functions live in their own namespace so they never clash with libc."""
    return f"em.{name}"


class Var:
    """A variable's storage: a pointer to its slot (or to the caller's array)."""

    def __init__(self, ptr: ir.Value, ty: Type):
        self.ptr = ptr
        self.ty = ty


class CodeGen:
    def __init__(self, module_name: str = "ember"):
        self.module = ir.Module(name=module_name)
        self.funcs: dict[str, ir.Function] = {}
        self.runtime: dict[str, ir.Function] = {}
        self.strings: dict[str, ir.GlobalVariable] = {}
        self.builder: ir.IRBuilder | None = None
        self.fn: ir.Function | None = None
        self.entry_builder: ir.IRBuilder | None = None
        self.scopes: list[dict[str, Var]] = []
        self.loops: list[tuple[ir.Block, ir.Block]] = []  # (continue target, break target)
        for name, fnty in RUNTIME_SIGS.items():
            f = ir.Function(self.module, fnty, name=name)
            self.runtime[name] = f
        self.runtime["ember_rt_panic"].attributes.add("noreturn")
        self.runtime["ember_rt_panic"].attributes.add("cold")

    # -- module ------------------------------------------------------------
    def generate(self, prog: A.Program) -> ir.Module:
        for fn in prog.functions:
            params = []
            for p in fn.params:
                lt = llvm_type(p.ty)
                params.append(lt.as_pointer() if isinstance(p.ty, ArrayType) else lt)
            fnty = ir.FunctionType(llvm_type(fn.ret), params)
            f = ir.Function(self.module, fnty, name=mangle(fn.name))
            f.linkage = "internal"
            self.funcs[fn.name] = f
        for fn in prog.functions:
            self.function(fn)
        self.emit_entry_point(prog)
        return self.module

    def emit_entry_point(self, prog: A.Program) -> None:
        """The C-level `main`, which calls the user's `main` and returns its result."""
        user_main = next(f for f in prog.functions if f.name == "main")
        f = ir.Function(self.module, ir.FunctionType(I32, []), name="main")
        b = ir.IRBuilder(f.append_basic_block("entry"))
        result = b.call(self.funcs["main"], [])
        if user_main.ret == INT:
            b.ret(b.trunc(result, I32))
        else:
            b.ret(ir.Constant(I32, 0))

    # -- helpers -----------------------------------------------------------
    @property
    def b(self) -> ir.IRBuilder:
        assert self.builder is not None
        return self.builder

    def alloca(self, ty: ir.Type, name: str) -> ir.Value:
        """Allocate a stack slot in the entry block (required for mem2reg)."""
        assert self.entry_builder is not None
        return self.entry_builder.alloca(ty, name=name)

    def lookup(self, name: str) -> Var:
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        raise KeyError(name)

    def string_ptr(self, s: str) -> ir.Value:
        g = self.strings.get(s)
        if g is None:
            data = bytearray(s.encode("utf8")) + b"\0"
            arr = ir.ArrayType(I8, len(data))
            g = ir.GlobalVariable(self.module, arr, name=f".str.{len(self.strings)}")
            g.linkage = "private"
            g.global_constant = True
            g.unnamed_addr = True
            g.initializer = ir.Constant(arr, data)
            self.strings[s] = g
        zero = ir.Constant(I32, 0)
        return self.b.gep(g, [zero, zero], inbounds=True)

    def new_block(self, name: str) -> ir.Block:
        assert self.fn is not None
        return self.fn.append_basic_block(name)

    def terminated(self) -> bool:
        return self.b.block.is_terminated

    def panic(self, message: str, line: int) -> None:
        self.b.call(self.runtime["ember_rt_panic"], [self.string_ptr(message), ir.Constant(I64, line)])
        self.b.unreachable()

    def elem_ptr(self, var: Var, index: ir.Value, line: int) -> ir.Value:
        """Pointer to `var[index]`, with a run-time bounds check."""
        assert isinstance(var.ty, ArrayType)
        size = ir.Constant(I64, var.ty.size)
        # A single unsigned compare rejects both negative and too-large indices.
        bad = self.b.icmp_unsigned(">=", index, size, name="oob")
        with self.b.if_then(bad, likely=False):
            self.panic("array index out of bounds", line)
        zero = ir.Constant(I64, 0)
        return self.b.gep(var.ptr, [zero, index], inbounds=True)

    # -- functions ---------------------------------------------------------
    def function(self, fn: A.Function) -> None:
        f = self.funcs[fn.name]
        self.fn = f
        entry = f.append_basic_block("entry")
        body = f.append_basic_block("body")
        self.entry_builder = ir.IRBuilder(entry)
        self.builder = ir.IRBuilder(body)
        self.scopes = [{}]
        for p, arg in zip(fn.params, f.args):
            arg.name = p.name
            if isinstance(p.ty, ArrayType):
                self.scopes[-1][p.name] = Var(arg, p.ty)  # arrays are passed by reference
            else:
                slot = self.alloca(llvm_type(p.ty), p.name + ".addr")
                self.b.store(arg, slot)
                self.scopes[-1][p.name] = Var(slot, p.ty)
        self.block(fn.body)
        if not self.terminated():
            if fn.ret == VOID:
                self.b.ret_void()
            else:
                self.b.unreachable()  # the checker proved every path returns
        self.entry_builder.branch(body)
        self.builder = None
        self.entry_builder = None

    # -- statements ----------------------------------------------------------
    def block(self, blk: A.Block) -> None:
        self.scopes.append({})
        for s in blk.stmts:
            if self.terminated():
                break  # code after return/break/continue is unreachable
            self.stmt(s)
        self.scopes.pop()

    def stmt(self, s: A.Stmt) -> None:
        getattr(self, "stmt_" + type(s).__name__)(s)

    def stmt_Block(self, s: A.Block) -> None:
        self.block(s)

    def stmt_Let(self, s: A.Let) -> None:
        ty = s.ty
        slot = self.alloca(llvm_type(ty), s.name)
        var = Var(slot, ty)
        if isinstance(ty, ArrayType):
            self.init_array(var, s.init, s.span.line)
        elif s.init is not None:
            self.b.store(self.expr(s.init), slot)
        else:
            self.b.store(self.zero(ty), slot)
        self.scopes[-1][s.name] = var  # declared after the initializer is evaluated

    def zero(self, ty: Type) -> ir.Value:
        if ty == STRING:
            return self.string_ptr("")
        return ir.Constant(llvm_type(ty), 0)

    def init_array(self, var: Var, init: A.Expr | None, line: int) -> None:
        assert isinstance(var.ty, ArrayType)
        arrty = llvm_type(var.ty)
        zero = ir.Constant(I64, 0)
        if isinstance(init, A.ArrayLit):
            for i, e in enumerate(init.elements):
                v = self.expr(e)
                p = self.b.gep(var.ptr, [zero, ir.Constant(I64, i)], inbounds=True)
                self.b.store(v, p)
            return
        zero_fill = init is None or (isinstance(init, A.ArrayRepeat) and is_zero_literal(init.value))
        if zero_fill and var.ty.elem != STRING:
            self.memset_zero(var)
            return
        if init is None:
            fill = self.zero(var.ty.elem)
        else:
            assert isinstance(init, A.ArrayRepeat)
            fill = self.expr(init.value)
        # for (i = 0; i < size; i++) arr[i] = fill;
        idx = self.alloca(I64, "fill.i")
        self.b.store(zero, idx)
        cond_bb, body_bb, end_bb = self.new_block("fill.cond"), self.new_block("fill.body"), self.new_block("fill.end")
        self.b.branch(cond_bb)
        self.b.position_at_end(cond_bb)
        i = self.b.load(idx, typ=I64)
        self.b.cbranch(self.b.icmp_signed("<", i, ir.Constant(I64, var.ty.size)), body_bb, end_bb)
        self.b.position_at_end(body_bb)
        self.b.store(fill, self.b.gep(var.ptr, [zero, i], inbounds=True))
        self.b.store(self.b.add(i, ir.Constant(I64, 1)), idx)
        self.b.branch(cond_bb)
        self.b.position_at_end(end_bb)

    def memset_zero(self, var: Var) -> None:
        assert isinstance(var.ty, ArrayType)
        memset = self.module.declare_intrinsic("llvm.memset", [I8P, I64])
        elem_bytes = 8 if var.ty.elem in (INT, STRING) else 1
        ptr = self.b.bitcast(var.ptr, I8P)
        self.b.call(memset, [ptr, ir.Constant(I8, 0), ir.Constant(I64, elem_bytes * var.ty.size),
                             ir.Constant(I1, 0)])

    def lvalue(self, target: A.Expr) -> ir.Value:
        if isinstance(target, A.Name):
            return self.lookup(target.ident).ptr
        assert isinstance(target, A.Index) and isinstance(target.array, A.Name)
        var = self.lookup(target.array.ident)
        return self.elem_ptr(var, self.expr(target.index), target.span.line)

    def stmt_Assign(self, s: A.Assign) -> None:
        if s.op == "=":
            value = self.expr(s.value)
            ptr = self.lvalue(s.target)
            self.b.store(value, ptr)
            return
        ptr = self.lvalue(s.target)
        old = self.b.load(ptr, typ=I64)
        rhs = self.expr(s.value)
        new = self.arith(s.op[0], old, rhs, s.span.line)
        self.b.store(new, ptr)

    def stmt_ExprStmt(self, s: A.ExprStmt) -> None:
        self.expr(s.expr)

    def stmt_If(self, s: A.If) -> None:
        cond = self.expr(s.cond)
        then_bb = self.new_block("if.then")
        end_bb = self.new_block("if.end")
        else_bb = self.new_block("if.else") if s.otherwise is not None else end_bb
        self.b.cbranch(cond, then_bb, else_bb)
        self.b.position_at_end(then_bb)
        self.block(s.then)
        if not self.terminated():
            self.b.branch(end_bb)
        if s.otherwise is not None:
            self.b.position_at_end(else_bb)
            self.stmt(s.otherwise)
            if not self.terminated():
                self.b.branch(end_bb)
        self.b.position_at_end(end_bb)
        self.seal_if_unreachable(end_bb)

    def seal_if_unreachable(self, bb: ir.Block) -> None:
        """If no branch targets `bb`, mark it unreachable so codegen stops there."""
        assert self.fn is not None
        for other in self.fn.blocks:
            if other is bb or not other.is_terminated:
                continue
            term = other.terminator
            if any(op is bb for op in term.operands):
                return
        self.b.unreachable()

    def stmt_While(self, s: A.While) -> None:
        cond_bb = self.new_block("while.cond")
        body_bb = self.new_block("while.body")
        end_bb = self.new_block("while.end")
        self.b.branch(cond_bb)
        self.b.position_at_end(cond_bb)
        self.b.cbranch(self.expr(s.cond), body_bb, end_bb)
        self.b.position_at_end(body_bb)
        self.loops.append((cond_bb, end_bb))
        self.block(s.body)
        self.loops.pop()
        if not self.terminated():
            self.b.branch(cond_bb)
        self.b.position_at_end(end_bb)

    def stmt_For(self, s: A.For) -> None:
        start = self.expr(s.start)
        end = self.expr(s.end)  # evaluated once
        slot = self.alloca(I64, s.var)
        limit = self.alloca(I64, s.var + ".end")
        self.b.store(start, slot)
        self.b.store(end, limit)
        cond_bb = self.new_block("for.cond")
        body_bb = self.new_block("for.body")
        step_bb = self.new_block("for.step")
        end_bb = self.new_block("for.end")
        self.b.branch(cond_bb)
        self.b.position_at_end(cond_bb)
        i = self.b.load(slot, typ=I64)
        self.b.cbranch(self.b.icmp_signed("<", i, self.b.load(limit, typ=I64)), body_bb, end_bb)
        self.b.position_at_end(body_bb)
        self.scopes.append({s.var: Var(slot, INT)})
        self.loops.append((step_bb, end_bb))
        self.block(s.body)
        self.loops.pop()
        self.scopes.pop()
        if not self.terminated():
            self.b.branch(step_bb)
        self.b.position_at_end(step_bb)
        self.b.store(self.b.add(self.b.load(slot, typ=I64), ir.Constant(I64, 1)), slot)
        self.b.branch(cond_bb)
        self.b.position_at_end(end_bb)

    def stmt_Return(self, s: A.Return) -> None:
        if s.value is None:
            self.b.ret_void()
        else:
            self.b.ret(self.expr(s.value))

    def stmt_Break(self, s: A.Break) -> None:
        self.b.branch(self.loops[-1][1])

    def stmt_Continue(self, s: A.Continue) -> None:
        self.b.branch(self.loops[-1][0])

    def stmt_Print(self, s: A.Print) -> None:
        for n, a in enumerate(s.args):
            if n:
                self.b.call(self.runtime["ember_rt_print_space"], [])
            v = self.expr(a)
            if a.ty == INT:
                self.b.call(self.runtime["ember_rt_print_int"], [v])
            elif a.ty == BOOL:
                self.b.call(self.runtime["ember_rt_print_bool"], [self.b.zext(v, I32)])
            else:
                self.b.call(self.runtime["ember_rt_print_str"], [v])
        self.b.call(self.runtime["ember_rt_print_newline"], [])

    # -- expressions ---------------------------------------------------------
    def expr(self, e: A.Expr) -> ir.Value:
        return getattr(self, "expr_" + type(e).__name__)(e)

    def expr_IntLit(self, e: A.IntLit) -> ir.Value:
        return ir.Constant(I64, e.value)

    def expr_BoolLit(self, e: A.BoolLit) -> ir.Value:
        return ir.Constant(I1, int(e.value))

    def expr_StringLit(self, e: A.StringLit) -> ir.Value:
        return self.string_ptr(e.value)

    def expr_Name(self, e: A.Name) -> ir.Value:
        var = self.lookup(e.ident)
        if isinstance(var.ty, ArrayType):
            return var.ptr  # only used as a call argument (by reference)
        return self.b.load(var.ptr, name=e.ident, typ=llvm_type(var.ty))

    def expr_Index(self, e: A.Index) -> ir.Value:
        assert isinstance(e.array, A.Name)
        var = self.lookup(e.array.ident)
        ptr = self.elem_ptr(var, self.expr(e.index), e.span.line)
        return self.b.load(ptr, typ=llvm_type(e.ty))

    def expr_Unary(self, e: A.Unary) -> ir.Value:
        v = self.expr(e.operand)
        if e.op == "-":
            return self.b.sub(ir.Constant(I64, 0), v, name="neg")
        return self.b.xor(v, ir.Constant(I1, 1), name="not")

    def arith(self, op: str, l: ir.Value, r: ir.Value, line: int) -> ir.Value:
        b = self.b
        if op == "+":
            return b.add(l, r, name="add")
        if op == "-":
            return b.sub(l, r, name="sub")
        if op == "*":
            return b.mul(l, r, name="mul")
        # Division and remainder: trap on zero, and define INT_MIN / -1 (which
        # is undefined behaviour in LLVM) as wrapping arithmetic.
        is_zero = b.icmp_signed("==", r, ir.Constant(I64, 0), name="divzero")
        with b.if_then(is_zero, likely=False):
            self.panic("division by zero", line)
        minus_one = b.icmp_signed("==", r, ir.Constant(I64, -1), name="divm1")
        safe = b.select(minus_one, ir.Constant(I64, 1), r)
        if op == "/":
            return b.select(minus_one, b.sub(ir.Constant(I64, 0), l), b.sdiv(l, safe), name="div")
        return b.select(minus_one, ir.Constant(I64, 0), b.srem(l, safe), name="rem")

    def expr_Binary(self, e: A.Binary) -> ir.Value:
        op = e.op
        if op in ("&&", "||"):
            return self.short_circuit(e)
        l = self.expr(e.left)
        r = self.expr(e.right)
        if op in ("+", "-", "*", "/", "%"):
            return self.arith(op, l, r, e.span.line)
        return self.b.icmp_signed(op, l, r, name="cmp")

    def short_circuit(self, e: A.Binary) -> ir.Value:
        l = self.expr(e.left)
        lhs_bb = self.b.block
        rhs_bb = self.new_block("sc.rhs")
        end_bb = self.new_block("sc.end")
        if e.op == "&&":
            self.b.cbranch(l, rhs_bb, end_bb)
        else:
            self.b.cbranch(l, end_bb, rhs_bb)
        self.b.position_at_end(rhs_bb)
        r = self.expr(e.right)
        rhs_end = self.b.block
        self.b.branch(end_bb)
        self.b.position_at_end(end_bb)
        phi = self.b.phi(I1, name="sc")
        phi.add_incoming(ir.Constant(I1, 0 if e.op == "&&" else 1), lhs_bb)
        phi.add_incoming(r, rhs_end)
        return phi

    def expr_Call(self, e: A.Call) -> ir.Value:
        if e.callee == "len":
            arg = e.args[0]
            assert isinstance(arg.ty, ArrayType)
            if not isinstance(arg, A.Name):
                self.expr(arg)
            return ir.Constant(I64, arg.ty.size)
        args = [self.expr(a) for a in e.args]
        return self.b.call(self.funcs[e.callee], args)

    def expr_ArrayLit(self, e: A.ArrayLit) -> ir.Value:  # pragma: no cover - handled by Let
        raise AssertionError("array literals are only valid as initializers")

    expr_ArrayRepeat = expr_ArrayLit


def is_zero_literal(e: A.Expr) -> bool:
    return (isinstance(e, A.IntLit) and e.value == 0) or (isinstance(e, A.BoolLit) and not e.value)


def generate(prog: A.Program, module_name: str = "ember") -> ir.Module:
    return CodeGen(module_name).generate(prog)
