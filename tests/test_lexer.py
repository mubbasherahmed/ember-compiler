import pytest

from ember.errors import EmberError
from ember.lexer import T, tokenize


def kinds(src):
    return [t.kind for t in tokenize(src)]


def test_keywords_identifiers_and_literals():
    toks = tokenize('fn main() { let x_1: int = 42; print("hi\\n", true); }')
    assert [t.kind for t in toks] == [
        T.FN, T.IDENT, T.LPAREN, T.RPAREN, T.LBRACE,
        T.LET, T.IDENT, T.COLON, T.INT_T, T.ASSIGN, T.INT, T.SEMI,
        T.PRINT, T.LPAREN, T.STRING, T.COMMA, T.TRUE, T.RPAREN, T.SEMI,
        T.RBRACE, T.EOF,
    ]
    assert toks[6].text == "x_1"
    assert toks[10].value == 42
    assert toks[14].value == "hi\n"


def test_longest_match_operators():
    assert kinds("-> .. == != <= >= && || += -= *= /= %= < > = ! -") == [
        T.ARROW, T.DOTDOT, T.EQ, T.NE, T.LE, T.GE, T.AND, T.OR,
        T.PLUS_ASSIGN, T.MINUS_ASSIGN, T.STAR_ASSIGN, T.SLASH_ASSIGN, T.PERCENT_ASSIGN,
        T.LT, T.GT, T.ASSIGN, T.NOT, T.MINUS, T.EOF,
    ]


def test_range_is_not_a_float():
    assert kinds("0..10") == [T.INT, T.DOTDOT, T.INT, T.EOF]


def test_comments_and_positions():
    toks = tokenize("// line comment\n/* block\ncomment */  x")
    assert toks[0].kind == T.IDENT
    assert (toks[0].span.line, toks[0].span.col) == (3, 13)


def test_underscores_in_numbers():
    assert tokenize("1_000_000")[0].value == 1_000_000


@pytest.mark.parametrize("src, message", [
    ("let x = $;", "unexpected character '$'"),
    ('"abc', "unterminated string literal"),
    ('"a\\z"', "unknown escape sequence"),
    ("/* open", "unterminated block comment"),
    ("123abc", "invalid digit 'a' in number"),
    ("99999999999999999999", "does not fit in 64 bits"),
])
def test_lexer_errors(src, message):
    with pytest.raises(EmberError) as exc:
        tokenize(src)
    assert message in exc.value.message
    assert exc.value.phase == "lexer"
