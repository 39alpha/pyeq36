"""
Format numbers as Fortran's edit descriptors write them.

The renderers use these to reproduce the output of the Fortran writers
(`wr3d8`, `wr6d8`) exactly.
"""

import math


def format_e(value: float, w: int, d: int) -> str:
    """
    Format a value in 1pEw.d format.

    @param value The value to format
    @param w     The field width
    @param d     The number of digits after the decimal point

    @return The formatted value, right-justified in `w` columns

    @throws ValueError if `value` is not finite, since EQ3/6 cannot read it back

    @todo Fill the field with `*` when the value does not fit, as Fortran does.
    """
    if not math.isfinite(value):
        msg = f"value ({value!r}) is not finite"
        raise ValueError(msg)

    formatted = f"{value:.{d}E}"
    if len(formatted) > formatted.index("E") + 4:
        formatted = formatted.replace("E", "")
    return formatted.rjust(w)


def format_g(value: float, w: int, d: int) -> str:
    """
    Format a value in 1pGw.d format.

    @param value The value to format
    @param w     The field width
    @param d     The number of significant digits in fixed-point form, and of
                 digits after the decimal point in exponential form

    @return The formatted value, right-justified in `w` columns

    @throws ValueError if `value` is not finite, since EQ3/6 cannot read it back

    @todo Fill the field with `*` when the value does not fit, as Fortran does.
    """
    if not math.isfinite(value):
        msg = f"value ({value!r}) is not finite"
        raise ValueError(msg)

    if value == 0.0:
        decimals = d - 1
    else:
        magnitude = abs(float(f"{value:.{d - 1}e}"))
        if not 0.1 <= magnitude < 10**d:  # noqa: PLR2004
            return format_e(value, w, d)
        decimals = d - (len(str(int(magnitude))) if magnitude >= 1.0 else 0)

    formatted = f"{value:.{decimals}f}"
    if decimals == 0:
        formatted += "."
    return formatted.rjust(w - 4) + "    "


def format_i(value: int, w: int) -> str:
    """
    Format a value in Iw format.

    @param value The value to format
    @param w     The field width

    @return The formatted value, right-justified in `w` columns

    @todo Fill the field with `*` when the value does not fit, as Fortran does.
    """
    return str(value).rjust(w)


def format_l(value: bool, w: int) -> str:
    """
    Format a value in Lw format.

    @param value The value to format
    @param w     The field width

    @return `"T"` or `"F"`, right-justified in `w` columns
    """
    return ("T" if value else "F").rjust(w)


__all__ = [
    "format_e",
    "format_g",
    "format_i",
    "format_l",
]
