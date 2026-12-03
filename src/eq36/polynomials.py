"""Provide a basic piecewise polynomial curve type."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from itertools import pairwise
from typing import TYPE_CHECKING, TypeAlias, TypeVar, overload

import numpy as np
import numpy.typing as npt
from numpy.polynomial.polynomial import polyval

if TYPE_CHECKING:
    from collections.abc import Sequence

## A numpy floating-point type
FloatT = TypeVar("FloatT", bound=np.floating)

## A closed interval `(lower, upper)`
FloatRange: TypeAlias = tuple[float, float]


def _format_interval(interval: FloatRange) -> str:
    """
    Format an interval for use in error messages.

    A finite bound is enclosed by a square bracket and an infinite bound by a
    parenthesis, e.g. `[0.0, inf)`.

    @private

    @param interval The lower and upper bounds of the interval

    @return The formatted interval
    """
    left, right = interval
    left_bracket = "[" if np.isfinite(left) else "("
    right_bracket = "]" if np.isfinite(right) else ")"
    return f"{left_bracket}{left}, {right}{right_bracket}"


@dataclass(init=False)
class Polynomial:
    """
    A polynomial restricted to a domain.

    The domain is a closed interval, `[x_min, x_max]`, whose bounds may be
    infinite. The polynomial cannot be evaluated outside of its domain, nor at
    an infinite value even if the domain is unbounded.
    """

    ## The bounds of the domain, `(x_min, x_max)`
    _domain: FloatRange
    ## The polynomial coefficients, in increasing order of degree
    coeffs: tuple[float, ...]

    def __init__(
        self,
        domain: tuple[float | np.floating, float | np.floating] | None,
        coeffs: Sequence[float | np.floating] | npt.NDArray[np.floating],
    ) -> None:
        """
        Construct a polynomial from its domain and coefficients.

        The bounds are stored as Python `float`s, and the coefficients as a
        `tuple` of Python `float`s.

        @param domain The bounds of the domain, `(x_min, x_max)`, or `None` for
                      an unbounded domain, `(-inf, inf)`
        @param coeffs The polynomial coefficients, in increasing order of
                      degree

        @throws ValueError    if `coeffs` is empty
        @throws ValueError    if any coefficient is not finite
        @throws ValueError    if either bound of `domain` is NaN
        @throws ValueError    if the bounds of `domain` are not ordered, that
                              is if `x_min > x_max`
        @throws TypeError     if a coefficient is an `int` too large to
                              convert to a `float`
        @throws OverflowError if a bound of `domain` is an `int` too large to
                              convert to a `float`
        """
        if len(coeffs) == 0:
            msg = "polynomial has no coefficients"
            raise ValueError(msg)
        if any(not np.isfinite(c) for c in coeffs):
            msg = "polynomial has a non-finite coefficient"
            raise ValueError(msg)

        self._domain = (-float("inf"), float("inf"))
        if domain is not None:
            self.domain = (float(domain[0]), float(domain[1]))
        self.coeffs = tuple(float(c) for c in coeffs)

    @property
    def domain(self) -> FloatRange:
        """
        Get the domain.

        @return The bounds of the domain, `(x_min, x_max)`
        """
        return self._domain

    @domain.setter
    def domain(self, domain: tuple[float, float]) -> None:
        """
        Set the domain.

        The bounds are stored as Python `float`s. The domain is left unchanged
        if the bounds are invalid.

        @param domain The bounds of the domain, `(x_min, x_max)`, which may be
                      infinite

        @throws ValueError if either bound is NaN
        @throws ValueError if the bounds are not ordered, that is if
                `x_min > x_max`
        @throws TypeError  if either bound is an `int` too large to convert to
                a `float`
        """
        x_min, x_max = domain

        if np.isnan(x_min):
            msg = "x_min must be a number"
            raise ValueError(msg)
        if np.isnan(x_max):
            msg = "x_max must be a number"
            raise ValueError(msg)
        if x_min > x_max:
            msg = "bounds on the independent variable are not properly ordered (x_min > x_max)"
            raise ValueError(msg)

        self._domain = (float(x_min), float(x_max))

    def in_domain(self, x: float | np.floating) -> bool:
        """
        Determine whether a value is in the polynomial's domain.

        @param x The value to check

        @return Whether `x` is finite and lies in the (closed) domain

        @throws TypeError if `x` is an `int` too large to convert to a `float`
        """
        return bool(np.isfinite(x) and self.domain[0] <= x <= self.domain[1])

    @overload
    def __call__(self, x: FloatT) -> FloatT: ...

    @overload
    def __call__(self, x: float) -> float: ...

    def __call__(self, x: float | np.floating) -> float | np.floating:
        """
        Evaluate the polynomial at a point in its domain.

        The polynomial is evaluated in `np.float64`, and the value is converted
        to the type of `x` if `x` is a numpy floating-point type, or to a
        Python `float` otherwise.

        @param x The point at which to evaluate the polynomial

        @return The value of the polynomial at `x`, of the same type as `x` if
                `x` is a numpy floating-point type, and a `float` otherwise

        @throws ValueError if `x` is not in the domain (see `in_domain`)
        @throws ValueError if the value is not finite, for example if it
                overflows, including when it is converted to the type of `x`
        @throws TypeError  if `x` is an `int` too large to convert to a
                `float`

        @note A value of a type more precise than `np.float64`, such as
              `np.longdouble`, is evaluated at `np.float64` precision.
        """
        if not self.in_domain(x):
            msg = f"the provided value ({x}) is not in the domain {_format_interval(self.domain)}"
            raise ValueError(msg)

        value = np.float64(polyval(np.float64(x), self.coeffs))
        result = type(x)(value) if isinstance(x, np.floating) else float(value)
        if not np.isfinite(result):
            msg = f"the polynomial did not evaluate to a finite number at {x}"
            raise ValueError(msg)

        return result


@dataclass(init=False)
class PiecewisePolynomial:
    """
    A continuous piecewise polynomial.

    The pieces are polynomials whose domains are contiguous, i.e. each piece's
    domain ends where the next begins, and which agree where they meet.
    """

    ## The pieces, sorted by domain
    pieces: list[Polynomial]

    def __init__(self, pieces: Sequence[Polynomial]) -> None:
        """
        Construct a piecewise polynomial from its pieces.

        The pieces are copied (with `deepcopy`) and sorted by domain, so they
        may be given in any order. Pieces with zero-width domains are allowed.

        @param pieces The polynomial pieces

        @throws ValueError if `pieces` is empty
        @throws ValueError if the upper bound of a piece's domain is not equal
                to the lower bound of the next, i.e. if the domains have a gap
                or overlap
        @throws ValueError if two consecutive pieces are not close
                (`np.isclose`, with its default tolerances) at their common
                bound
        @throws ValueError if a piece cannot be evaluated at a common bound
                (see `Polynomial.__call__`), e.g. if the bound is infinite
        """
        if not pieces:
            msg = "no polynomial pieces provided"
            raise ValueError(msg)

        self.pieces = sorted(deepcopy(pieces), key=lambda p: p.domain)

        for i, (left, right) in enumerate(pairwise(self.pieces)):
            if left.domain[1] != right.domain[0]:
                msg = f"polynomials {i} and {i + 1} do not share a boundary"
                raise ValueError(msg)

            y_left, y_right = left(left.domain[1]), right(right.domain[0])
            if not np.isclose(y_left, y_right):
                msg = f"polynomials {i} and {i + 1} do not agree at their boundary"
                raise ValueError(msg)

    @property
    def domain(self) -> FloatRange:
        """
        Get the domain.

        @return The bounds of the domain, from the lower bound of the first
                piece to the upper bound of the last
        """
        return (self.pieces[0].domain[0], self.pieces[-1].domain[1])

    def in_domain(self, x: float | np.floating) -> bool:
        """
        Determine whether a value is in the piecewise polynomial's domain.

        @param x The value to check

        @return Whether `x` is in the domain of any piece (see
                `Polynomial.in_domain`)

        @throws TypeError if `x` is an `int` too large to convert to a `float`
        """
        return any(piece.in_domain(x) for piece in self.pieces)

    @overload
    def __call__(self, x: FloatT) -> FloatT: ...

    @overload
    def __call__(self, x: float) -> float: ...

    def __call__(self, x: float | np.floating) -> float | np.floating:
        """
        Evaluate the piecewise polynomial at a point in its domain.

        The first piece whose domain contains `x` is evaluated, so at a bound
        shared by two pieces the left piece is used. The value has the type
        described in `Polynomial.__call__`.

        @param x The point at which to evaluate the piecewise polynomial

        @return The value of the piecewise polynomial at `x`, of the same type
                as `x` if `x` is a numpy floating-point type, and a `float`
                otherwise

        @throws ValueError if `x` is not in the domain (see `in_domain`)
        @throws ValueError if the value is not finite (see
                `Polynomial.__call__`)
        @throws TypeError  if `x` is an `int` too large to convert to a
                `float`

        @note A value of a type more precise than `np.float64`, such as
              `np.longdouble`, is evaluated at `np.float64` precision.
        """
        for piece in self.pieces:
            if piece.in_domain(x):
                return piece(x)

        msg = f"the provided value ({x}) is not in the domain {_format_interval(self.domain)}"
        raise ValueError(msg)
