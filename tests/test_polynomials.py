"""Test the polynomial types `eq36.polynomials.Polynomial` and `eq36.polynomials.PiecewisePolynomial`."""

from __future__ import annotations

from bisect import bisect_left
from fractions import Fraction
from itertools import pairwise
from typing import TYPE_CHECKING

import msgspec
import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from eq36.polynomials import FloatRange, PiecewisePolynomial, Polynomial, _format_interval

if TYPE_CHECKING:
    from collections.abc import Callable
    from random import Random
    from types import ModuleType

    import numpy.typing as npt

## Positive infinity
INF = float("inf")

## Not a number
NAN = float("nan")


def poly(domain: tuple[float, float] | None, *coeffs: float) -> Polynomial:
    """
    Construct a polynomial.

    @param domain The bounds of the domain, or `None` for the default (unbounded) domain
    @param coeffs The polynomial coefficients, in increasing order of degree

    @return The polynomial
    """
    if domain is None:
        return Polynomial(coeffs=coeffs)
    return Polynomial(domain=domain, coeffs=coeffs)


def piecewise(*pieces: Polynomial) -> PiecewisePolynomial:
    """
    Construct a piecewise polynomial.

    @param pieces The polynomial pieces

    @return The piecewise polynomial
    """
    return PiecewisePolynomial(pieces=pieces)


def interval(lower: float, upper: float) -> FloatRange:
    """
    Construct an interval.

    @param lower The lower bound
    @param upper The upper bound

    @return The interval
    """
    return (lower, upper)


@pytest.mark.parametrize(
    ("bounds", "expected"),
    [
        ((0.0, 1.0), "[0.0, 1.0]"),
        ((-INF, 1.0), "(-inf, 1.0]"),
        ((0.0, INF), "[0.0, inf)"),
        ((-INF, INF), "(-inf, inf)"),
    ],
    ids=["finite", "unbounded-below", "unbounded-above", "unbounded"],
)
def test_format_interval(bounds: tuple[float, float], expected: str) -> None:
    """
    Ensure that `_format_interval` closes finite bounds and opens infinite ones.

    @param bounds   The bounds of the interval
    @param expected The formatted interval
    """
    assert _format_interval(interval(*bounds)) == expected


@pytest.mark.parametrize(
    ("domain", "expected"),
    [
        ((0.0, 1.0), (0.0, 1.0)),
        ((1.0, 1.0), (1.0, 1.0)),
        ((-INF, INF), (-INF, INF)),
        (None, (-INF, INF)),
    ],
    ids=["finite", "zero-width", "infinite", "none"],
)
def test_init_sets_domain(domain: tuple[float, float] | None, expected: tuple[float, float]) -> None:
    """
    Ensure that the domain is set from the given bounds, and is unbounded if none are given.

    @param domain   The bounds of the domain, or `None`
    @param expected The expected bounds
    """
    p = poly(domain, 1.0)
    assert p.domain == expected
    assert all(type(bound) is float for bound in p.domain)


@pytest.mark.parametrize("ftype", [np.float64, np.float32, np.longdouble])
def test_init_converts_numpy_bounds_to_float(ftype: type[np.floating]) -> None:
    """
    Ensure that numpy bounds are accepted and stored as Python `float`s.

    @param ftype The numpy floating-point type of the bounds
    """
    # pyrefly: ignore[bad-argument-type]
    p = Polynomial(domain=(ftype(0.0), ftype(1.0)), coeffs=(1.0,))
    assert p.domain == (0.0, 1.0)
    assert all(type(bound) is float for bound in p.domain)


@pytest.mark.parametrize(
    "coeffs",
    [
        (1.0, 2.0, 3.0),
        (1, 2, 3),
        (np.float64(1.0), np.float64(2.0), np.float64(3.0)),
        np.array([1.0, 2.0, 3.0], dtype=np.float64),
        np.array([1.0, 2.0, 3.0], dtype=np.float32),
    ],
    ids=["floats", "ints", "float64s", "float64-array", "float32-array"],
)
def test_init_converts_coefficients_to_float_tuple(coeffs: tuple[float, ...] | npt.NDArray[np.floating]) -> None:
    """
    Ensure that the coefficients, including numpy scalars and arrays, are stored as a `tuple` of Python `float`s.

    @param coeffs The polynomial coefficients
    """
    # pyrefly: ignore[bad-argument-type]
    p = Polynomial(coeffs=coeffs)
    assert type(p.coeffs) is tuple
    assert all(type(c) is float for c in p.coeffs)
    assert p.coeffs == (1.0, 2.0, 3.0)


def test_init_copies_coefficient_array() -> None:
    """Ensure that changing a numpy array of coefficients after construction does not affect the polynomial."""
    coeffs = np.array([1.0, 2.0, 3.0])
    # pyrefly: ignore[bad-argument-type]
    p = Polynomial(coeffs=coeffs)
    coeffs[0] = 99.0
    assert p.coeffs == (1.0, 2.0, 3.0)


@pytest.mark.parametrize(
    ("domain", "coeffs", "match"),
    [
        ((0.0, 1.0), [], "no coefficients"),
        ((0.0, 1.0), [1.0, NAN], "non-finite coefficient"),
        ((0.0, 1.0), [INF], "non-finite coefficient"),
        ((0.0, 1.0), [1.0, -INF], "non-finite coefficient"),
        ((NAN, 1.0), [1.0], "x_min must be a number"),
        ((0.0, NAN), [1.0], "x_max must be a number"),
        ((1.0, 0.0), [1.0], "not properly ordered"),
    ],
    ids=["empty", "nan-coefficient", "inf-coefficient", "negative-inf-coefficient", "nan-min", "nan-max", "unordered"],
)
def test_init_rejects_invalid_arguments(domain: tuple[float, float], coeffs: list[float], match: str) -> None:
    """
    Ensure that `Polynomial` raises a `ValueError` for invalid coefficients or domains.

    @param domain The bounds of the domain
    @param coeffs The polynomial coefficients
    @param match  A pattern matching the expected error message
    """
    with pytest.raises(ValueError, match=match):
        _ = poly(domain, *coeffs)


@pytest.mark.parametrize("field", ["domain", "coeffs"])
def test_polynomial_is_frozen(field: str) -> None:
    """
    Ensure that the fields of a polynomial cannot be reassigned.

    @param field The name of the field to reassign
    """
    p = poly((0.0, 1.0), 1.0)
    with pytest.raises(AttributeError):
        setattr(p, field, getattr(p, field))


def test_polynomial_is_hashable() -> None:
    """Ensure that equal polynomials, however constructed, are equal and hash equally."""
    p = poly((0.0, 1.0), 1.0, 2.0)
    # pyrefly: ignore[bad-argument-type]
    q = Polynomial(domain=(np.float32(0.0), np.float64(1.0)), coeffs=np.array([1, 2], dtype=np.float32))
    assert p == q
    assert hash(p) == hash(q)


## The serialization formats that polynomials must round trip through (JSON cannot represent infinite bounds)
FORMATS = [
    pytest.param(msgspec.msgpack, id="msgpack"),
    pytest.param(msgspec.yaml, id="yaml"),
]


@pytest.mark.parametrize("fmt", FORMATS)
@pytest.mark.parametrize(
    "domain",
    [(0.0, 1.0), (-INF, 1.0), (0.0, INF), None],
    ids=["finite", "unbounded-below", "unbounded-above", "default"],
)
def test_polynomial_round_trip(fmt: ModuleType, domain: tuple[float, float] | None) -> None:
    """
    Ensure that a polynomial, including one with an infinite bound, round trips through a serialization format.

    @param fmt    The msgspec module of the serialization format
    @param domain The bounds of the domain, or `None` for the default (unbounded) domain
    """
    p = poly(domain, 1.0, -2.0, 0.5)
    decoded = fmt.decode(fmt.encode(p), type=Polynomial)
    assert decoded == p
    assert all(type(v) is float for v in (*decoded.domain, *decoded.coeffs))


@pytest.mark.parametrize("fmt", FORMATS)
def test_piecewise_round_trip(fmt: ModuleType) -> None:
    """
    Ensure that a piecewise polynomial with unbounded outer pieces survives a round trip through a serialization format.

    @param fmt The msgspec module of the serialization format
    """
    pp = piecewise(poly((-INF, 0.0), 1.0, -1.0), poly((0.0, 1.0), 1.0, -1.0, 0.5), poly((1.0, INF), 0.5))
    assert fmt.decode(fmt.encode(pp), type=PiecewisePolynomial) == pp


@pytest.mark.parametrize(
    ("data", "match"),
    [
        ({"coeffs": []}, "no coefficients"),
        ({"coeffs": [NAN]}, "non-finite coefficient"),
        ({"domain": [NAN, 1.0], "coeffs": [1.0]}, "x_min must be a number"),
        ({"domain": [1.0, 0.0], "coeffs": [1.0]}, "not properly ordered"),
    ],
    ids=["empty", "nan-coefficient", "nan-min", "unordered"],
)
def test_polynomial_decode_validates(data: dict[str, object], match: str) -> None:
    """
    Ensure that decoding an invalid polynomial raises a `msgspec.ValidationError`.

    @param data  The encoded fields of the polynomial
    @param match A pattern matching the expected error message
    """
    with pytest.raises(msgspec.ValidationError, match=match):
        _ = msgspec.msgpack.decode(msgspec.msgpack.encode(data), type=Polynomial)


@pytest.mark.parametrize(
    ("domain", "x", "expected"),
    [
        ((0.0, 1.0), 0.5, True),
        ((0.0, 1.0), 0.0, True),
        ((0.0, 1.0), 1.0, True),
        ((0.0, 1.0), -0.5, False),
        ((0.0, 1.0), 1.5, False),
        ((1.0, 1.0), 1.0, True),
        ((0.0, 1.0), NAN, False),
        (None, NAN, False),
        (None, INF, False),
        (None, -INF, False),
        (None, 1e300, True),
    ],
    ids=[
        "interior",
        "lower-bound",
        "upper-bound",
        "below",
        "above",
        "zero-width",
        "nan",
        "nan-unbounded",
        "inf-unbounded",
        "negative-inf-unbounded",
        "large-unbounded",
    ],
)
def test_in_domain(domain: tuple[float, float] | None, x: float, *, expected: bool) -> None:
    """
    Ensure that `in_domain` accepts finite values in the closed domain, and nothing else.

    @param domain   The bounds of the domain, or `None`
    @param x        The value to check
    @param expected Whether `x` is in the domain
    """
    assert poly(domain, 1.0).in_domain(x) is expected


@pytest.mark.parametrize(
    ("coeffs", "x", "expected"),
    [
        ([3.0], 2.0, 3.0),
        ([2.0, 1.0], 3.0, 5.0),
        ([1.0, -2.0, 1.0], 1.0, 0.0),
        ([0.0, 0.0, 0.0, 1.0], -2.0, -8.0),
    ],
    ids=["constant", "linear", "quadratic", "cubic"],
)
def test_call_evaluates_polynomial(coeffs: list[float], x: float, expected: float) -> None:
    """
    Ensure that calling a polynomial evaluates it.

    @param coeffs   The polynomial coefficients
    @param x        The point at which to evaluate the polynomial
    @param expected The expected value
    """
    value = poly(None, *coeffs)(x)
    assert type(value) is float
    assert value == expected


## Constructors of a `Polynomial` and a two-piece `PiecewisePolynomial`, both of which evaluate 1 + 2x + 3x**2
EVALUATORS = [
    pytest.param(lambda: poly(None, 1.0, 2.0, 3.0), id="polynomial"),
    pytest.param(
        lambda: piecewise(poly((-INF, 0.0), 1.0, 2.0, 3.0), poly((0.0, INF), 1.0, 2.0, 3.0)),
        id="piecewise",
    ),
]


@pytest.mark.parametrize("make", EVALUATORS)
@pytest.mark.parametrize(
    ("x", "expected_type"),
    [
        (2.0, float),
        (2, float),
        (np.float64(2.0), np.float64),
        (np.float32(2.0), np.float32),
        (np.float16(2.0), np.float16),
        (np.longdouble(2.0), np.longdouble),
    ],
    ids=["float", "int", "float64", "float32", "float16", "longdouble"],
)
def test_call_preserves_floating_type(
    make: Callable[[], Polynomial | PiecewisePolynomial],
    x: float | np.floating,
    expected_type: type,
) -> None:
    """
    Ensure that calling a polynomial returns the type of a numpy floating-point argument, and a `float` otherwise.

    @param make          Construct the polynomial or piecewise polynomial to evaluate
    @param x             The point at which to evaluate it
    @param expected_type The expected type of the value
    """
    value = make()(x)
    assert type(value) is expected_type
    assert value == 17.0


def test_call_does_not_overflow_integers() -> None:
    """Ensure that evaluating a polynomial at a Python `int` does not overflow `int64`."""
    p = poly(None, *([0.0] * 8), 1.0)
    assert p(1000) == p(1000.0) == pytest.approx(1e24)


def test_call_does_not_overflow_vanishing_terms() -> None:
    """Ensure that terms with zero coefficients do not overflow, even if the powers of `x` would."""
    assert poly(None, 1.0, 0.0, 0.0, 0.0)(1e200) == 1.0


@pytest.mark.parametrize(
    ("domain", "x", "match"),
    [
        ((0.0, 1.0), 2.0, r"\(2.0\) is not in the domain \[0.0, 1.0\]"),
        (None, INF, r"\(inf\) is not in the domain \(-inf, inf\)"),
        (None, NAN, r"\(nan\) is not in the domain \(-inf, inf\)"),
    ],
    ids=["outside", "inf", "nan"],
)
def test_call_rejects_value_outside_domain(domain: tuple[float, float] | None, x: float, match: str) -> None:
    """
    Ensure that calling a polynomial raises a `ValueError` for a value outside of its domain.

    @param domain The bounds of the domain, or `None`
    @param x      The value at which to evaluate the polynomial
    @param match  A pattern matching the expected error message
    """
    with pytest.raises(ValueError, match=match):
        _ = poly(domain, 1.0)(x)


@pytest.mark.parametrize(
    "x",
    [1e200, np.float64(1e200), np.float32(1e20)],
    ids=["float", "float64", "float32-narrowing"],
)
def test_call_rejects_non_finite_value(x: float | np.floating) -> None:
    """
    Ensure that calling a polynomial warns and raises a `ValueError` if its value overflows.

    For `np.float32(1e20)`, the value (1e40) is finite as an `np.float64` but
    overflows when converted back to `np.float32`.

    @param x The point at which to evaluate the polynomial
    """
    with pytest.raises(ValueError, match="did not evaluate to a finite number"), pytest.warns(RuntimeWarning):
        _ = poly(None, 0.0, 0.0, 1.0)(x)


@pytest.mark.parametrize(
    ("pieces", "match"),
    [
        ([], "no polynomial pieces"),
        ([poly((0.0, 1.0), 1.0), poly((2.0, 3.0), 1.0)], "polynomials 0 and 1 do not share a boundary"),
        ([poly((0.0, 2.0), 1.0), poly((1.0, 3.0), 1.0)], "polynomials 0 and 1 do not share a boundary"),
        (
            [poly((0.0, 1.0), 1.0), poly((1.0, 2.0), 1.0), poly((2.0, 3.0), 2.0)],
            "polynomials 1 and 2 do not agree",
        ),
        ([poly((0.0, INF), 1.0), poly((INF, INF), 1.0)], "not in the domain"),
    ],
    ids=["empty", "gap", "overlap", "discontinuous", "infinite-boundary"],
)
def test_piecewise_init_rejects_invalid_pieces(pieces: list[Polynomial], match: str) -> None:
    """
    Ensure that `PiecewisePolynomial` raises a `ValueError` for missing, non-contiguous or discontinuous pieces.

    @param pieces The polynomial pieces
    @param match  A pattern matching the expected error message
    """
    with pytest.raises(ValueError, match=match):
        _ = piecewise(*pieces)


def test_piecewise_init_sorts_pieces() -> None:
    """Ensure that the pieces are sorted by domain."""
    pp = piecewise(poly((2.0, 3.0), 3.0), poly((0.0, 1.0), 0.0, 1.0), poly((1.0, 2.0), -1.0, 2.0))
    assert [piece.domain for piece in pp.pieces] == [(0.0, 1.0), (1.0, 2.0), (2.0, 3.0)]


def test_piecewise_init_stores_pieces_as_tuple() -> None:
    """Ensure that pieces given as a `list` are stored, sorted, as a `tuple`."""
    left, right = poly((0.0, 1.0), 1.0), poly((1.0, 2.0), 1.0)
    # pyrefly: ignore[bad-argument-type]
    pp = PiecewisePolynomial(pieces=[right, left])
    assert type(pp.pieces) is tuple
    assert pp.pieces == (left, right)


def test_piecewise_is_frozen_and_hashable() -> None:
    """Ensure that the pieces cannot be reassigned, and that equal piecewise polynomials hash equally."""
    left, right = poly((0.0, 1.0), 1.0), poly((1.0, 2.0), 1.0)
    pp = piecewise(left, right)
    with pytest.raises(AttributeError):
        pp.pieces = (left,)  # pyrefly: ignore[read-only]
    assert hash(pp) == hash(piecewise(right, left))


def test_piecewise_decode_sorts_pieces() -> None:
    """Ensure that decoding a piecewise polynomial sorts its pieces."""
    left, right = poly((0.0, 1.0), 1.0), poly((1.0, 2.0), 1.0)
    encoded = msgspec.msgpack.encode({"pieces": [right, left]})
    assert msgspec.msgpack.decode(encoded, type=PiecewisePolynomial).pieces == (left, right)


def test_piecewise_decode_validates() -> None:
    """Ensure that decoding a discontinuous piecewise polynomial raises a `msgspec.ValidationError`."""
    encoded = msgspec.msgpack.encode({"pieces": [poly((0.0, 1.0), 1.0), poly((1.0, 2.0), 2.0)]})
    with pytest.raises(msgspec.ValidationError, match="do not agree"):
        _ = msgspec.msgpack.decode(encoded, type=PiecewisePolynomial)


def test_piecewise_init_accepts_zero_width_pieces() -> None:
    """Ensure that pieces with zero-width domains are accepted."""
    pp = piecewise(poly((0.0, 1.0), 1.0), poly((1.0, 1.0), 1.0), poly((1.0, 2.0), 1.0))
    assert pp.domain == (0.0, 2.0)
    assert pp(1.0) == 1.0


def test_piecewise_init_accepts_unbounded_pieces() -> None:
    """Ensure that the outermost pieces may be unbounded."""
    pp = piecewise(poly((0.0, INF), 0.0, 1.0), poly((-INF, 0.0), 0.0, -1.0))
    assert pp.domain == (-INF, INF)
    assert [pp(-2.0), pp(2.0)] == [2.0, 2.0]


@pytest.mark.parametrize(
    ("x", "expected"),
    [(-0.5, False), (0.0, True), (1.0, True), (1.5, True), (2.0, True), (2.5, False), (NAN, False)],
)
def test_piecewise_in_domain(x: float, *, expected: bool) -> None:
    """
    Ensure that `in_domain` determines whether a value lies in the domain of any piece.

    @param x        The value to check
    @param expected Whether `x` is in the domain
    """
    pp = piecewise(poly((0.0, 1.0), 1.0), poly((1.0, 2.0), 1.0))
    assert pp.in_domain(x) is expected


def test_piecewise_call_evaluates_containing_piece() -> None:
    """Ensure that calling a piecewise polynomial evaluates the piece whose domain contains the value."""
    pp = piecewise(poly((0.0, 1.0), 0.0, 1.0), poly((1.0, 2.0), 2.0, -1.0))
    assert [pp(0.5), pp(1.5)] == [0.5, 0.5]


def test_piecewise_call_uses_left_piece_at_boundary() -> None:
    """Ensure that the left piece is evaluated at a boundary shared by two pieces."""
    pp = piecewise(poly((0.0, 1.0), 1.0), poly((1.0, 2.0), 1.0 + 1e-9))
    assert pp(1.0) == 1.0


def test_piecewise_call_rejects_value_outside_domain() -> None:
    """Ensure that calling a piecewise polynomial raises a `ValueError` for a value outside of its domain."""
    pp = piecewise(poly((0.0, 1.0), 1.0), poly((1.0, 2.0), 1.0))
    with pytest.raises(ValueError, match=r"\(3.0\) is not in the domain \[0.0, 2.0\]"):
        _ = pp(3.0)


## Polynomial coefficients of moderate magnitude
COEFFICIENTS = st.lists(st.floats(min_value=-10.0, max_value=10.0), min_size=1, max_size=5)

## Points of moderate magnitude
POINTS = st.floats(min_value=-5.0, max_value=5.0)


@given(COEFFICIENTS, POINTS)
def test_call_matches_exact_evaluation(coeffs: list[float], x: float) -> None:
    """
    Ensure that calling a polynomial agrees with its exact value, computed with `fractions.Fraction`.

    @param coeffs The polynomial coefficients
    @param x      The point at which to evaluate the polynomial
    """
    scale = sum(abs(c) * abs(x) ** k for k, c in enumerate(coeffs))
    expected = float(sum(Fraction(c) * Fraction(x) ** k for k, c in enumerate(coeffs)))
    assert float(poly(None, *coeffs)(x)) == pytest.approx(expected, rel=0.0, abs=1e-12 * (1.0 + scale))


@given(COEFFICIENTS, POINTS)
def test_call_agrees_for_float_and_float64(coeffs: list[float], x: float) -> None:
    """
    Ensure that calling a polynomial at a `float` or the equal `np.float64` gives the same value, as the matching type.

    @param coeffs The polynomial coefficients
    @param x      The point at which to evaluate the polynomial
    """
    p = poly(None, *coeffs)
    value, value64 = p(x), p(np.float64(x))
    assert type(value) is float
    assert type(value64) is np.float64
    assert value == value64


@given(st.tuples(POINTS, POINTS).map(sorted), POINTS)
def test_call_is_defined_exactly_on_domain(bounds: list[float], x: float) -> None:
    """
    Ensure that a polynomial can be evaluated in its domain, and raises a `ValueError` outside of it.

    @param bounds The bounds of the domain
    @param x      The point at which to evaluate the polynomial
    """
    lower, upper = bounds
    p = poly((lower, upper), 1.0)
    assert p.in_domain(x) is (lower <= x <= upper)
    if lower <= x <= upper:
        assert p(x) == 1.0
    else:
        with pytest.raises(ValueError, match="not in the domain"):
            _ = p(x)


@st.composite
def piecewise_cases(draw: st.DrawFn) -> tuple[list[float], list[Polynomial]]:
    """
    Draw the breakpoints and pieces of a continuous piecewise polynomial.

    Each piece's coefficients are drawn freely, after which its constant term
    is shifted so that it agrees with the previous piece at their common bound.

    @param draw The Hypothesis draw function

    @return The sorted breakpoints, and the pieces in sorted order
    """
    breaks = sorted(draw(st.lists(POINTS, min_size=2, max_size=6, unique=True)))
    pieces: list[Polynomial] = []
    for lower, upper in pairwise(breaks):
        coeffs = draw(COEFFICIENTS)
        if pieces:
            shift = pieces[-1](lower) - poly((lower, upper), *coeffs)(lower)
            coeffs = [float(coeffs[0] + shift), *coeffs[1:]]
        pieces.append(poly((lower, upper), *coeffs))
    return breaks, pieces


@given(piecewise_cases(), st.randoms(use_true_random=False), POINTS)
def test_piecewise_evaluates_piece_containing_point(
    case: tuple[list[float], list[Polynomial]],
    rng: Random,
    x: float,
) -> None:
    """
    Ensure that a piecewise polynomial evaluates the piece containing a point, whatever the order of its pieces.

    The pieces are shuffled before construction, and at a bound shared by two
    pieces the left piece is expected.

    @param case   The breakpoints and pieces
    @param rng    A random number generator, used to shuffle the pieces
    @param x      The point at which to evaluate the piecewise polynomial
    """
    breaks, pieces = case
    shuffled = list(pieces)
    rng.shuffle(shuffled)
    pp = piecewise(*shuffled)

    assert pp.pieces == tuple(pieces)
    for fmt in (msgspec.msgpack, msgspec.yaml):
        assert fmt.decode(fmt.encode(pp), type=PiecewisePolynomial) == pp
    assert pp.domain == (breaks[0], breaks[-1])
    assert pp.in_domain(x) is (breaks[0] <= x <= breaks[-1])
    if pp.in_domain(x):
        piece = pieces[max(bisect_left(breaks, x) - 1, 0)]
        assert pp(x) == piece(x)
    else:
        with pytest.raises(ValueError, match="not in the domain"):
            _ = pp(x)
