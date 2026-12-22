"""The Ember type system: int, bool, string, fixed-size arrays and void."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Type:
    pass


@dataclass(frozen=True)
class PrimType(Type):
    name: str

    def __str__(self) -> str:
        return self.name


@dataclass(frozen=True)
class ArrayType(Type):
    elem: Type
    size: int

    def __str__(self) -> str:
        return f"[{self.elem}; {self.size}]"


INT = PrimType("int")
BOOL = PrimType("bool")
STRING = PrimType("string")
VOID = PrimType("void")


def is_scalar(t: Type) -> bool:
    return t in (INT, BOOL, STRING)
