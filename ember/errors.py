"""Diagnostics shared by every compiler phase."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Span:
    """A position in the source text (1-based line and column)."""

    line: int
    col: int

    def __str__(self) -> str:
        return f"{self.line}:{self.col}"


class EmberError(Exception):
    """A compile-time error with a source location.

    `phase` is one of "lexer", "parser", "semantic" and is used both in the
    message and by the tests.
    """

    def __init__(self, message: str, span: Span | None = None, phase: str = "error"):
        super().__init__(message)
        self.message = message
        self.span = span
        self.phase = phase

    def format(self, source: str | None = None, filename: str = "<input>") -> str:
        """Render the error as `file:line:col: phase error: message` plus a caret line."""
        if self.span is None:
            return f"{filename}: {self.phase} error: {self.message}"
        head = f"{filename}:{self.span.line}:{self.span.col}: {self.phase} error: {self.message}"
        if source is None:
            return head
        lines = source.splitlines()
        if 1 <= self.span.line <= len(lines):
            text = lines[self.span.line - 1].replace("\t", " ")
            gutter = f"{self.span.line:4d} | "
            caret = " " * (len(gutter) + self.span.col - 1) + "^"
            return f"{head}\n{gutter}{text}\n{caret}"
        return head

    def __str__(self) -> str:
        return self.format()


class EmberErrors(Exception):
    """Several errors reported together (the semantic analyzer collects them)."""

    def __init__(self, errors: list[EmberError]):
        super().__init__("; ".join(e.message for e in errors))
        self.errors = errors

    def format(self, source: str | None = None, filename: str = "<input>") -> str:
        parts = [e.format(source, filename) for e in self.errors]
        n = len(self.errors)
        parts.append(f"{n} error{'s' if n != 1 else ''} found.")
        return "\n".join(parts)
