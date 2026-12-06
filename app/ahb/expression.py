"""Parser and evaluator for AHB condition expressions such as ``([931] [111] ∧ [495]) ⊻ [134]``.

* Operands are references in brackets: ``[92]``, ``[UB1]``, ``[4P0..1]``.
* Operators, strongest first: ∧ (and), ∨ (or), ⊻ (exclusive or). Writing two references
  next to each other without an operator (``[931] [494]``) means ∧.
* Evaluation uses three-valued (Kleene) logic: a condition may be ``None`` = "unknown"
  when we lack the information to decide it (e.g. "if requested via ORDERS").
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import lru_cache

Truth = bool | None
"""Three-valued truth: True, False, or None = unknown (not enough information)."""
Resolver = Callable[[str], Truth]
"""Looks up one condition key such as ``"566"`` and returns its truth."""

AND, OR, XOR = "∧", "∨", "⊻"
_WORD_OPERATORS = {"and": AND, "or": OR, "xor": XOR}
_TOKEN = re.compile(r"\s*(?:(\[[^\]]+\])|(\()|(\))|(∧|∨|⊻)|\b(and|or|xor)\b)", re.IGNORECASE)


class ExpressionSyntaxError(ValueError):
    """A condition expression cannot be read, e.g. a missing ``)``. Raised at load time."""

    pass


@dataclass(frozen=True)
class Ref:
    """A reference to one condition, e.g. ``[566]``."""

    key: str
    """The text inside the brackets: ``566``, ``UB1`` or ``4P0..1``."""

    def evaluate(self, resolve: Resolver) -> Truth:
        """Ask ``resolve`` for this condition's truth: True, False or None (unknown)."""
        return resolve(self.key)


@dataclass(frozen=True)
class BinaryOp:
    """Two sub-expressions joined by ∧ (and), ∨ (or) or ⊻ (exclusive or)."""

    operator: str
    """One of ``AND`` (∧), ``OR`` (∨), ``XOR`` (⊻)."""
    left: Expression
    """Left operand."""
    right: Expression
    """Right operand."""

    def evaluate(self, resolve: Resolver) -> Truth:
        """Evaluate both sides, then combine them with Kleene (three-valued) logic."""
        left, right = self.left.evaluate(resolve), self.right.evaluate(resolve)
        if self.operator == AND:
            return kleene_and(left, right)
        if self.operator == OR:
            return kleene_or(left, right)
        return kleene_xor(left, right)


Expression = Ref | BinaryOp
"""A parsed condition expression: a single ``Ref`` or a tree of ``BinaryOp``."""


def kleene_and(left: Truth, right: Truth) -> Truth:
    """Three-valued AND: False wins, then None (unknown), else True.

    ``True ∧ None`` is None (not enforced); ``False ∧ None`` is False (enforced).
    """
    if left is False or right is False:
        return False
    if left is None or right is None:
        return None
    return True


def kleene_or(left: Truth, right: Truth) -> Truth:
    """Three-valued OR: True wins, then None (unknown), else False."""
    if left is True or right is True:
        return True
    if left is None or right is None:
        return None
    return False


def kleene_xor(left: Truth, right: Truth) -> Truth:
    """Three-valued XOR: unknown if either side is unknown, else True if they differ."""
    if left is None or right is None:
        return None
    return left != right


@lru_cache(maxsize=1024)
def parse(text: str) -> Expression:
    """Parse an expression text into a tree of ``Ref`` and ``BinaryOp``.

    Cached: rule sets parse every expression at load time, so requests reuse the trees. Raises
    ``ExpressionSyntaxError`` for unreadable text.
    """
    tokens = list(_tokenize(text))
    if not tokens:
        raise ExpressionSyntaxError("Expression is empty")
    parser = _Parser(tokens)
    expression = parser.parse_xor()
    if not parser.at_end:
        raise ExpressionSyntaxError(f"Unexpected '{parser.peek()}' in '{text}'")
    return expression


def references(expression: Expression) -> Iterator[str]:
    """Every condition key used in the expression, left to right (may repeat)."""
    if isinstance(expression, Ref):
        yield expression.key
    else:
        yield from references(expression.left)
        yield from references(expression.right)


def _tokenize(text: str) -> Iterator[str]:
    """Split an expression into tokens: ``[n]``, brackets, ∧ ∨ ⊻ (or ``and``/``or``/``xor``)."""
    position = 0
    text = text.strip()
    while position < len(text):
        match = _TOKEN.match(text, position)
        if match is None or match.end() == position:
            raise ExpressionSyntaxError(f"Cannot read '{text[position:]}' in '{text}'")
        ref, open_paren, close_paren, symbol, word = match.groups()
        if word:
            yield _WORD_OPERATORS[word.lower()]
        else:
            yield ref or open_paren or close_paren or symbol
        position = match.end()


class _Parser:
    """Recursive descent: xor := or (⊻ or)* ; or := and (∨ and)* ; and := atom (∧? atom)*"""

    def __init__(self, tokens: list[str]) -> None:
        """Start before the first token."""
        self._tokens = tokens
        self._index = 0

    @property
    def at_end(self) -> bool:
        """True when every token has been consumed."""
        return self._index >= len(self._tokens)

    def peek(self) -> str | None:
        """The next token without consuming it, or ``None`` at the end."""
        return None if self.at_end else self._tokens[self._index]

    def _take(self) -> str:
        """Consume and return the next token."""
        token = self._tokens[self._index]
        self._index += 1
        return token

    def parse_xor(self) -> Expression:
        """Parse ``or (⊻ or)*``: the weakest operator, so the top of the tree."""
        node = self._parse_or()
        while self.peek() == XOR:
            self._take()
            node = BinaryOp(XOR, node, self._parse_or())
        return node

    def _parse_or(self) -> Expression:
        """Parse ``and (∨ and)*``."""
        node = self._parse_and()
        while self.peek() == OR:
            self._take()
            node = BinaryOp(OR, node, self._parse_and())
        return node

    def _parse_and(self) -> Expression:
        """Parse ``atom (∧? atom)*``: two atoms side by side also mean ∧."""
        node = self._parse_atom()
        while self.peek() == AND or self._starts_atom(self.peek()):
            if self.peek() == AND:
                self._take()
            node = BinaryOp(AND, node, self._parse_atom())
        return node

    @staticmethod
    def _starts_atom(token: str | None) -> bool:
        """True if ``token`` can begin an atom: ``[n]`` or ``(``."""
        return token is not None and (token.startswith("[") or token == "(")

    def _parse_atom(self) -> Expression:
        """Parse ``[n]`` or a bracketed sub-expression ``( ... )``."""
        token = self.peek()
        if token is None:
            raise ExpressionSyntaxError("Expression ends unexpectedly")
        self._take()
        if token.startswith("["):
            return Ref(token[1:-1].strip())
        if token == "(":
            node = self.parse_xor()
            if self.peek() != ")":
                raise ExpressionSyntaxError("Missing ')'")
            self._take()
            return node
        raise ExpressionSyntaxError(f"Unexpected '{token}'")
