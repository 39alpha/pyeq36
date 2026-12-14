"""
Test the Fortran number formatting used by the renderers, `eq36.inputs.fortran`.

The expected strings were produced by gfortran 16.2.1. Every `E` and `G` edit descriptor in the menu-format writers
(`wr3d8`, `wr6d8`) is preceded by a `1p` scale factor in the same format statement, so `format_e(x, w, d)` and
`format_g(x, w, d)` are compared with `1pEw.d` and `1pGw.d`.
"""

from __future__ import annotations

import math
import re
from typing import TYPE_CHECKING

import pytest
from hypothesis import given
from hypothesis import strategies as st

from eq36.inputs.fortran import format_e, format_g, format_i, format_l

if TYPE_CHECKING:
    from collections.abc import Callable

## A Fortran real: a mantissa followed by an exponent introduced by `E` or, for three-digit exponents, a bare sign
FORTRAN_REAL = re.compile(r"^\s*(?P<mantissa>-?\d+\.\d*)(?:E?(?P<exponent>[-+]\d+))?\s*$")

## Finite doubles whose rounded `1pE12.5` and `1pE22.15` forms have an exponent of at most three digits
FINITE_FLOATS = st.floats(allow_nan=False, allow_infinity=False, min_value=-1e300, max_value=1e300)


def parse_fortran_real(text: str) -> float:
    """
    Parse a real number as Fortran writes it, including exponents introduced by a bare sign.

    @param text The formatted number, such as `" 1.00000-100"`

    @return The value of the number

    @throws AssertionError if `text` is not a Fortran real
    """
    match = FORTRAN_REAL.match(text)
    assert match is not None, f"not a Fortran real: {text!r}"
    exponent = match["exponent"] or "0"
    return float(f"{match['mantissa']}e{exponent}")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.0, " 0.00000E+00"),
        (-0.0, "-0.00000E+00"),
        (25.0, " 2.50000E+01"),
        (-25.0, "-2.50000E+01"),
        (0.34, " 3.40000E-01"),
        (1.0 / 3.0, " 3.33333E-01"),
        (2.0 / 3.0, " 6.66667E-01"),
        (1e-12, " 1.00000E-12"),
        (1e-99, " 1.00000E-99"),
        (1e99, " 1.00000E+99"),
        (1e38, " 1.00000E+38"),
        (-1e38, "-1.00000E+38"),
        (1e-100, " 1.00000-100"),
        (-1e-100, "-1.00000-100"),
        (1e-101, " 1.00000-101"),
        (1.23456789e123, " 1.23457+123"),
        (9.999996e-100, " 1.00000E-99"),
        (9.999996e99, " 1.00000+100"),
        (1234.25, " 1.23425E+03"),
        (12.0625, " 1.20625E+01"),
        (99999.5, " 9.99995E+04"),
    ],
)
def test_format_e_12_5(value: float, expected: str) -> None:
    """
    Check that `format_e(value, 12, 5)` matches Fortran's `1pE12.5`.

    The cases include negative zero, three-digit exponents (written without the `E`), and values whose rounding
    changes the number of exponent digits.

    @param value    The value to format
    @param expected The output of gfortran
    """
    assert format_e(value, 12, 5) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.0, " 0.000000000000000E+00"),
        (-0.0, "-0.000000000000000E+00"),
        (25.0, " 2.500000000000000E+01"),
        (0.1, " 1.000000000000000E-01"),
        (1.0 / 3.0, " 3.333333333333333E-01"),
        (99999.4, " 9.999939999999999E+04"),
        (99999.6, " 9.999960000000001E+04"),
        (1e-100, " 1.000000000000000-100"),
        (-1e-100, "-1.000000000000000-100"),
        (9.999996e-100, " 9.999996000000000-100"),
        (1.23456789e123, " 1.234567890000000+123"),
        (9.999996e99, " 9.999996000000000E+99"),
    ],
)
def test_format_e_22_15(value: float, expected: str) -> None:
    """
    Check that `format_e(value, 22, 15)` matches Fortran's `1pE22.15`, the format of the EQ6 bottom half.

    @param value    The value to format
    @param expected The output of gfortran
    """
    assert format_e(value, 22, 15) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.0, "  0.0000    "),
        (-0.0, " -0.0000    "),
        (0.1, " 0.10000    "),
        (-0.1, "-0.10000    "),
        (0.34, " 0.34000    "),
        (1.0 / 3.0, " 0.33333    "),
        (2.0 / 3.0, " 0.66667    "),
        (0.99999, " 0.99999    "),
        (0.999996, "  1.0000    "),
        (1.5, "  1.5000    "),
        (9.99996, "  10.000    "),
        (25.0, "  25.000    "),
        (-25.0, " -25.000    "),
        (99999.4, "  99999.    "),
        (-99999.4, " -99999.    "),
        (0.0999994, " 9.99994E-02"),
        (0.0999996, " 0.10000    "),
        (99999.6, " 9.99996E+04"),
        (1e5, " 1.00000E+05"),
        (1e-12, " 1.00000E-12"),
        (1e38, " 1.00000E+38"),
        (-1e38, "-1.00000E+38"),
        (1e-100, " 1.00000-100"),
        (-1e-100, "-1.00000-100"),
        (1e-101, " 1.00000-101"),
        (1.23456789e123, " 1.23457+123"),
        (9.999996e-100, " 1.00000E-99"),
        (9.999996e99, " 1.00000+100"),
        (1234.25, "  1234.2    "),
        (1234.75, "  1234.8    "),
        (12.0625, "  12.062    "),
        (99999.5, " 9.99995E+04"),
    ],
)
def test_format_g_12_5(value: float, expected: str) -> None:
    """
    Check that `format_g(value, 12, 5)` matches Fortran's `1pG12.5`.

    Fortran writes values that round into [0.1, 1e5) in fixed-point form followed by four blanks (the scale factor
    is ignored), zero in fixed-point form, and everything else as `1pE12.5`. The choice is made after rounding to five
    significant digits, so values just below a boundary can round across it. Exact ties round half to even.

    @param value    The value to format
    @param expected The output of gfortran
    """
    assert format_g(value, 12, 5) == expected


@pytest.mark.parametrize("formatter", [format_e, format_g], ids=["e", "g"])
@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf], ids=["nan", "inf", "-inf"])
def test_format_rejects_non_finite(formatter: Callable[[float, int, int], str], value: float) -> None:
    """
    Check that `format_e` and `format_g` raise a `ValueError`, naming the value, for a value that is not finite.

    Fortran cannot write such a value in a form that EQ3/6 reads back: their number reader reads a field without
    digits as zero.

    @param formatter The function to format the value with
    @param value     The value to format
    """
    with pytest.raises(ValueError, match=re.escape(f"value ({value!r}) is not finite")):
        _ = formatter(value, 12, 5)


@pytest.mark.parametrize(
    ("value", "width", "expected"),
    [
        (0, 1, "0"),
        (0, 3, "  0"),
        (5, 2, " 5"),
        (7, 3, "  7"),
        (-12, 3, "-12"),
        (40, 5, "   40"),
        (123456789, 12, "   123456789"),
    ],
)
def test_format_i(value: int, width: int, expected: str) -> None:
    """
    Check that `format_i` matches Fortran's `Iw`, right-justifying the integer.

    @param value    The value to format
    @param width    The field width
    @param expected The output of gfortran
    """
    assert format_i(value, width) == expected


@pytest.mark.parametrize(
    ("value", "width", "expected"),
    [
        (True, 1, "T"),
        (False, 1, "F"),
        (False, 2, " F"),
        (True, 3, "  T"),
    ],
)
def test_format_l(value: bool, width: int, expected: str) -> None:
    """
    Check that `format_l` matches Fortran's `Lw`, right-justifying `T` or `F`.

    @param value    The value to format
    @param width    The field width
    @param expected The output of gfortran
    """
    assert format_l(value, width) == expected


@given(value=FINITE_FLOATS)
def test_format_e_12_5_properties(value: float) -> None:
    """
    Check that `format_e(value, 12, 5)` always fills its field and reads back as `value` to six significant digits.

    @param value The value to format
    """
    text = format_e(value, 12, 5)
    assert len(text) == 12
    assert text.startswith("-" if math.copysign(1.0, value) < 0 else " ")
    assert parse_fortran_real(text) == float(f"{value:.5e}")


@given(value=FINITE_FLOATS)
def test_format_e_22_15_properties(value: float) -> None:
    """
    Check that `format_e(value, 22, 15)` always fills its field and reads back as `value` to 16 significant digits.

    @param value The value to format
    """
    text = format_e(value, 22, 15)
    assert len(text) == 22
    assert parse_fortran_real(text) == float(f"{value:.15e}")


@given(value=FINITE_FLOATS)
def test_format_g_12_5_properties(value: float) -> None:
    """
    Check that `format_g(value, 12, 5)` fills its field and reads back as `value` to five or six significant digits.

    Fixed-point output carries five significant digits and exponential output carries six.

    @param value The value to format
    """
    text = format_g(value, 12, 5)
    assert len(text) == 12
    parsed = parse_fortran_real(text)
    if text.endswith("    "):
        assert parsed == float(f"{value:.4e}")
    else:
        assert parsed == float(f"{value:.5e}")
