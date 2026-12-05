import pytest

from app.ahb.expression import ExpressionSyntaxError, Truth, parse, references


def evaluate(expression: str, **values: Truth) -> Truth:
    return parse(expression).evaluate(lambda key: values[f"c{key}"])


def test_and_binds_stronger_than_or() -> None:
    assert evaluate("[1] ∨ [2] ∧ [3]", c1=True, c2=False, c3=False) is True
    assert evaluate("([1] ∨ [2]) ∧ [3]", c1=True, c2=False, c3=False) is False


def test_or_binds_stronger_than_xor() -> None:
    assert evaluate("[1] ⊻ [2] ∨ [3]", c1=True, c2=False, c3=True) is False


def test_juxtaposition_means_and() -> None:
    assert evaluate("[1] [2]", c1=True, c2=False) is False
    assert evaluate("[1] [2]", c1=True, c2=True) is True


@pytest.mark.parametrize(
    ("expression", "c1", "c2", "expected"),
    [
        ("[1] ∧ [2]", False, None, False),  # false wins
        ("[1] ∧ [2]", True, None, None),
        ("[1] ∨ [2]", True, None, True),  # true wins
        ("[1] ∨ [2]", False, None, None),
        ("[1] ⊻ [2]", True, None, None),
        ("[1] ⊻ [2]", True, True, False),
    ],
)
def test_three_valued_logic(expression: str, c1: Truth, c2: Truth, expected: Truth) -> None:
    assert evaluate(expression, c1=c1, c2=c2) is expected


def test_word_operators_are_accepted() -> None:
    assert evaluate("[1] and ([2] or [3])", c1=True, c2=False, c3=True) is True


def test_references_lists_all_operands() -> None:
    expression = parse("([931] [111] ∧ [495]) ⊻ ([134] ∧ [4P0..1])")

    assert list(references(expression)) == ["931", "111", "495", "134", "4P0..1"]


@pytest.mark.parametrize("text", ["", "[1] ∧", "([1]", "[1])", "92", "[1] ∧ ∨ [2]"])
def test_invalid_expressions_raise(text: str) -> None:
    with pytest.raises(ExpressionSyntaxError):
        parse(text)
