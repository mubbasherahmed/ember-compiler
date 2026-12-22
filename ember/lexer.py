"""Phase 1: lexical analysis.

A hand-written scanner that turns Ember source text into a list of tokens.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto

from .errors import EmberError, Span


class T(Enum):
    """Token kinds."""

    # literals and names
    INT = auto()
    STRING = auto()
    IDENT = auto()
    # keywords
    FN = auto()
    LET = auto()
    IF = auto()
    ELSE = auto()
    WHILE = auto()
    FOR = auto()
    IN = auto()
    RETURN = auto()
    BREAK = auto()
    CONTINUE = auto()
    PRINT = auto()
    TRUE = auto()
    FALSE = auto()
    INT_T = auto()
    BOOL_T = auto()
    STRING_T = auto()
    # punctuation
    LPAREN = auto()
    RPAREN = auto()
    LBRACE = auto()
    RBRACE = auto()
    LBRACKET = auto()
    RBRACKET = auto()
    COMMA = auto()
    SEMI = auto()
    COLON = auto()
    ARROW = auto()
    DOTDOT = auto()
    # operators
    PLUS = auto()
    MINUS = auto()
    STAR = auto()
    SLASH = auto()
    PERCENT = auto()
    ASSIGN = auto()
    PLUS_ASSIGN = auto()
    MINUS_ASSIGN = auto()
    STAR_ASSIGN = auto()
    SLASH_ASSIGN = auto()
    PERCENT_ASSIGN = auto()
    EQ = auto()
    NE = auto()
    LT = auto()
    LE = auto()
    GT = auto()
    GE = auto()
    AND = auto()
    OR = auto()
    NOT = auto()
    EOF = auto()


KEYWORDS = {
    "fn": T.FN,
    "let": T.LET,
    "if": T.IF,
    "else": T.ELSE,
    "while": T.WHILE,
    "for": T.FOR,
    "in": T.IN,
    "return": T.RETURN,
    "break": T.BREAK,
    "continue": T.CONTINUE,
    "print": T.PRINT,
    "true": T.TRUE,
    "false": T.FALSE,
    "int": T.INT_T,
    "bool": T.BOOL_T,
    "string": T.STRING_T,
}

# Longest operators first so that "->" wins over "-", "<=" over "<", etc.
OPERATORS = [
    ("->", T.ARROW),
    ("..", T.DOTDOT),
    ("==", T.EQ),
    ("!=", T.NE),
    ("<=", T.LE),
    (">=", T.GE),
    ("&&", T.AND),
    ("||", T.OR),
    ("+=", T.PLUS_ASSIGN),
    ("-=", T.MINUS_ASSIGN),
    ("*=", T.STAR_ASSIGN),
    ("/=", T.SLASH_ASSIGN),
    ("%=", T.PERCENT_ASSIGN),
    ("(", T.LPAREN),
    (")", T.RPAREN),
    ("{", T.LBRACE),
    ("}", T.RBRACE),
    ("[", T.LBRACKET),
    ("]", T.RBRACKET),
    (",", T.COMMA),
    (";", T.SEMI),
    (":", T.COLON),
    ("+", T.PLUS),
    ("-", T.MINUS),
    ("*", T.STAR),
    ("/", T.SLASH),
    ("%", T.PERCENT),
    ("=", T.ASSIGN),
    ("<", T.LT),
    (">", T.GT),
    ("!", T.NOT),
]

ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", "\\": "\\", '"': '"'}

INT_MAX = 2**63 - 1


@dataclass(frozen=True)
class Token:
    kind: T
    text: str
    span: Span
    value: object = None  # int value for INT, decoded str for STRING

    def __repr__(self) -> str:
        return f"Token({self.kind.name}, {self.text!r}, {self.span})"


class Lexer:
    def __init__(self, source: str):
        self.src = source
        self.pos = 0
        self.line = 1
        self.col = 1

    # -- helpers ---------------------------------------------------------
    def _peek(self, offset: int = 0) -> str:
        i = self.pos + offset
        return self.src[i] if i < len(self.src) else ""

    def _advance(self) -> str:
        ch = self.src[self.pos]
        self.pos += 1
        if ch == "\n":
            self.line += 1
            self.col = 1
        else:
            self.col += 1
        return ch

    def _error(self, msg: str, span: Span) -> EmberError:
        return EmberError(msg, span, "lexer")

    def _skip_trivia(self) -> None:
        while self.pos < len(self.src):
            ch = self._peek()
            if ch in " \t\r\n":
                self._advance()
            elif ch == "/" and self._peek(1) == "/":
                while self.pos < len(self.src) and self._peek() != "\n":
                    self._advance()
            elif ch == "/" and self._peek(1) == "*":
                start = Span(self.line, self.col)
                self._advance()
                self._advance()
                while not (self._peek() == "*" and self._peek(1) == "/"):
                    if self.pos >= len(self.src):
                        raise self._error("unterminated block comment", start)
                    self._advance()
                self._advance()
                self._advance()
            else:
                return

    # -- main loop -------------------------------------------------------
    def tokens(self) -> list[Token]:
        out: list[Token] = []
        while True:
            self._skip_trivia()
            span = Span(self.line, self.col)
            if self.pos >= len(self.src):
                out.append(Token(T.EOF, "", span))
                return out
            ch = self._peek()
            if ch.isdigit():
                out.append(self._number(span))
            elif ch.isalpha() or ch == "_":
                out.append(self._ident(span))
            elif ch == '"':
                out.append(self._string(span))
            else:
                for text, kind in OPERATORS:
                    if self.src.startswith(text, self.pos):
                        for _ in text:
                            self._advance()
                        out.append(Token(kind, text, span))
                        break
                else:
                    raise self._error(f"unexpected character {ch!r}", span)

    def _number(self, span: Span) -> Token:
        start = self.pos
        while self._peek().isdigit() or self._peek() == "_":
            self._advance()
        if self._peek().isalpha():
            raise self._error(f"invalid digit {self._peek()!r} in number", Span(self.line, self.col))
        text = self.src[start:self.pos]
        value = int(text.replace("_", ""))
        if value > INT_MAX + 1:  # 2**63 is allowed only as the operand of unary minus
            raise self._error(f"integer literal {text} does not fit in 64 bits", span)
        return Token(T.INT, text, span, value)

    def _ident(self, span: Span) -> Token:
        start = self.pos
        while self._peek().isalnum() or self._peek() == "_":
            self._advance()
        text = self.src[start:self.pos]
        return Token(KEYWORDS.get(text, T.IDENT), text, span)

    def _string(self, span: Span) -> Token:
        start = self.pos
        self._advance()  # opening quote
        chars: list[str] = []
        while True:
            ch = self._peek()
            if ch == "" or ch == "\n":
                raise self._error("unterminated string literal", span)
            if ch == '"':
                self._advance()
                break
            if ch == "\\":
                esc_span = Span(self.line, self.col)
                self._advance()
                e = self._peek()
                if e not in ESCAPES:
                    raise self._error(f"unknown escape sequence '\\{e}'", esc_span)
                self._advance()
                chars.append(ESCAPES[e])
            else:
                chars.append(self._advance())
        return Token(T.STRING, self.src[start:self.pos], span, "".join(chars))


def tokenize(source: str) -> list[Token]:
    return Lexer(source).tokens()
