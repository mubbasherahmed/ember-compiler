"""Phase 2: syntax analysis.

A recursive-descent parser for statements and declarations, with precedence
climbing for binary expressions. See docs/grammar.ebnf for the grammar.
"""

from __future__ import annotations

from . import astnodes as A
from .errors import EmberError, Span
from .lexer import T, Token, tokenize

# Binary operator precedence (higher binds tighter). All are left-associative.
BINARY_PREC = {
    T.OR: 1,
    T.AND: 2,
    T.EQ: 3,
    T.NE: 3,
    T.LT: 4,
    T.LE: 4,
    T.GT: 4,
    T.GE: 4,
    T.PLUS: 5,
    T.MINUS: 5,
    T.STAR: 6,
    T.SLASH: 6,
    T.PERCENT: 6,
}

ASSIGN_OPS = {
    T.ASSIGN: "=",
    T.PLUS_ASSIGN: "+=",
    T.MINUS_ASSIGN: "-=",
    T.STAR_ASSIGN: "*=",
    T.SLASH_ASSIGN: "/=",
    T.PERCENT_ASSIGN: "%=",
}

TOKEN_DESC = {
    T.INT: "integer literal",
    T.STRING: "string literal",
    T.IDENT: "identifier",
    T.EOF: "end of file",
}


def describe(tok: Token) -> str:
    if tok.kind in TOKEN_DESC and tok.kind != T.IDENT:
        return TOKEN_DESC[tok.kind]
    return f"'{tok.text}'"


class Parser:
    def __init__(self, tokens: list[Token]):
        self.toks = tokens
        self.i = 0

    # -- token helpers ---------------------------------------------------
    @property
    def tok(self) -> Token:
        return self.toks[self.i]

    def peek(self, n: int = 1) -> Token:
        return self.toks[min(self.i + n, len(self.toks) - 1)]

    def at(self, *kinds: T) -> bool:
        return self.tok.kind in kinds

    def advance(self) -> Token:
        t = self.tok
        if t.kind != T.EOF:
            self.i += 1
        return t

    def accept(self, kind: T) -> Token | None:
        if self.tok.kind == kind:
            return self.advance()
        return None

    def error(self, msg: str, span: Span | None = None) -> EmberError:
        return EmberError(msg, span or self.tok.span, "parser")

    def expect(self, kind: T, what: str) -> Token:
        if self.tok.kind != kind:
            raise self.error(f"expected {what}, found {describe(self.tok)}")
        return self.advance()

    # -- declarations ----------------------------------------------------
    def program(self) -> A.Program:
        funcs = []
        while not self.at(T.EOF):
            if not self.at(T.FN):
                raise self.error(f"expected 'fn' to start a function, found {describe(self.tok)}")
            funcs.append(self.function())
        return A.Program(funcs)

    def function(self) -> A.Function:
        start = self.expect(T.FN, "'fn'")
        name = self.expect(T.IDENT, "function name")
        self.expect(T.LPAREN, "'(' after function name")
        params: list[A.Param] = []
        if not self.at(T.RPAREN):
            while True:
                pname = self.expect(T.IDENT, "parameter name")
                self.expect(T.COLON, "':' after parameter name")
                params.append(A.Param(pname.text, self.type_expr(), pname.span))
                if not self.accept(T.COMMA):
                    break
        self.expect(T.RPAREN, "')' after parameters")
        ret = None
        if self.accept(T.ARROW):
            ret = self.type_expr()
        body = self.block()
        return A.Function(name.text, params, ret, body, start.span)

    def type_expr(self) -> A.TypeExpr:
        t = self.tok
        if t.kind in (T.INT_T, T.BOOL_T, T.STRING_T):
            self.advance()
            return A.NamedType(t.span, t.text)
        if t.kind == T.LBRACKET:
            self.advance()
            elem = self.type_expr()
            self.expect(T.SEMI, "';' in array type")
            size = self.expect(T.INT, "array size")
            self.expect(T.RBRACKET, "']' to close array type")
            return A.ArrayTypeExpr(t.span, elem, size.value)
        raise self.error(f"expected a type, found {describe(t)}")

    # -- statements ------------------------------------------------------
    def block(self) -> A.Block:
        start = self.expect(T.LBRACE, "'{'")
        stmts = []
        while not self.at(T.RBRACE):
            if self.at(T.EOF):
                raise self.error("expected '}' before end of file")
            stmts.append(self.statement())
        self.advance()
        return A.Block(start.span, stmts)

    def statement(self) -> A.Stmt:
        t = self.tok
        k = t.kind
        if k == T.LET:
            return self.let_stmt()
        if k == T.IF:
            return self.if_stmt()
        if k == T.WHILE:
            self.advance()
            cond = self.expression()
            return A.While(t.span, cond, self.block())
        if k == T.FOR:
            self.advance()
            var = self.expect(T.IDENT, "loop variable name")
            self.expect(T.IN, "'in' after loop variable")
            lo = self.expression()
            self.expect(T.DOTDOT, "'..' in range")
            hi = self.expression()
            return A.For(t.span, var.text, lo, hi, self.block())
        if k == T.RETURN:
            self.advance()
            value = None if self.at(T.SEMI) else self.expression()
            self.expect(T.SEMI, "';' after return")
            return A.Return(t.span, value)
        if k == T.BREAK:
            self.advance()
            self.expect(T.SEMI, "';' after 'break'")
            return A.Break(t.span)
        if k == T.CONTINUE:
            self.advance()
            self.expect(T.SEMI, "';' after 'continue'")
            return A.Continue(t.span)
        if k == T.PRINT:
            self.advance()
            self.expect(T.LPAREN, "'(' after 'print'")
            args = self.arguments()
            self.expect(T.SEMI, "';' after print(...)")
            return A.Print(t.span, args)
        if k == T.LBRACE:
            return self.block()
        # assignment or expression statement
        expr = self.expression()
        if self.tok.kind in ASSIGN_OPS:
            op_tok = self.advance()
            if not isinstance(expr, (A.Name, A.Index)):
                raise self.error("invalid assignment target", op_tok.span)
            value = self.expression()
            self.expect(T.SEMI, "';' after assignment")
            return A.Assign(expr.span, expr, ASSIGN_OPS[op_tok.kind], value)
        self.expect(T.SEMI, "';' after expression")
        return A.ExprStmt(expr.span, expr)

    def let_stmt(self) -> A.Let:
        start = self.advance()
        name = self.expect(T.IDENT, "variable name after 'let'")
        texpr = self.type_expr() if self.accept(T.COLON) else None
        init = None
        if self.accept(T.ASSIGN):
            init = self.expression()
        elif texpr is None:
            raise self.error(f"variable '{name.text}' needs a type or an initializer")
        self.expect(T.SEMI, "';' after variable declaration")
        return A.Let(start.span, name.text, texpr, init)

    def if_stmt(self) -> A.If:
        start = self.advance()
        cond = self.expression()
        then = self.block()
        otherwise = None
        if self.accept(T.ELSE):
            otherwise = self.if_stmt() if self.at(T.IF) else self.block()
        return A.If(start.span, cond, then, otherwise)

    def arguments(self) -> list[A.Expr]:
        """Parse `expr, expr, ... )` – the '(' has already been consumed."""
        args: list[A.Expr] = []
        if not self.at(T.RPAREN):
            while True:
                args.append(self.expression())
                if not self.accept(T.COMMA):
                    break
        self.expect(T.RPAREN, "')' after arguments")
        return args

    # -- expressions (precedence climbing) ---------------------------------
    def expression(self, min_prec: int = 1) -> A.Expr:
        left = self.unary()
        while self.tok.kind in BINARY_PREC and BINARY_PREC[self.tok.kind] >= min_prec:
            op = self.advance()
            right = self.expression(BINARY_PREC[op.kind] + 1)
            left = A.Binary(op.span, op.text, left, right)
        return left

    def unary(self) -> A.Expr:
        if self.at(T.MINUS, T.NOT):
            op = self.advance()
            operand = self.unary()
            # fold "-<literal>" so that the most negative int can be written
            if op.kind == T.MINUS and isinstance(operand, A.IntLit):
                return A.IntLit(op.span, -operand.value)
            return A.Unary(op.span, op.text, operand)
        return self.postfix()

    def postfix(self) -> A.Expr:
        expr = self.primary()
        while self.at(T.LBRACKET):
            lb = self.advance()
            index = self.expression()
            self.expect(T.RBRACKET, "']' after index")
            expr = A.Index(lb.span, expr, index)
        return expr

    def primary(self) -> A.Expr:
        t = self.tok
        k = t.kind
        if k == T.INT:
            self.advance()
            return A.IntLit(t.span, t.value)
        if k in (T.TRUE, T.FALSE):
            self.advance()
            return A.BoolLit(t.span, k == T.TRUE)
        if k == T.STRING:
            self.advance()
            return A.StringLit(t.span, t.value)
        if k == T.IDENT:
            self.advance()
            if self.accept(T.LPAREN):
                return A.Call(t.span, t.text, self.arguments())
            return A.Name(t.span, t.text)
        if k == T.LPAREN:
            self.advance()
            e = self.expression()
            self.expect(T.RPAREN, "')'")
            return e
        if k == T.LBRACKET:
            self.advance()
            if self.accept(T.RBRACKET):
                raise self.error("empty array literals are not allowed", t.span)
            first = self.expression()
            if self.accept(T.SEMI):
                count = self.expect(T.INT, "repeat count in [value; count]")
                self.expect(T.RBRACKET, "']'")
                return A.ArrayRepeat(t.span, first, count.value)
            elems = [first]
            while self.accept(T.COMMA):
                if self.at(T.RBRACKET):
                    break  # trailing comma
                elems.append(self.expression())
            self.expect(T.RBRACKET, "']' to close array literal")
            return A.ArrayLit(t.span, elems)
        raise self.error(f"expected an expression, found {describe(t)}")


def parse(source: str) -> A.Program:
    return Parser(tokenize(source)).program()
