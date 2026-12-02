"""
Test the composition handlers of the section-based EQ6 output parser.

The handlers are in `eq36.outputs.common` and `eq36.outputs.eq6`.
"""

from __future__ import annotations

import pytest

from eq36.outputs.eq6 import Eq6Data, read_eq6_sensible_composition
from eq36.outputs.models import Element
from eq36.outputs.sections import Header, Section
from tests.outputs.helpers import (
    COMPOSITION_HEADERS,
    assert_elements_match,
    header_text,
    read_composition_table,
)
from tests.outputs.test_eq6 import OUTPUTS, step_lines


@pytest.mark.parametrize("key", list(COMPOSITION_HEADERS))
@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_compositions(output: str, key: str) -> None:
    """
    Ensure that `parse_eq6` reads the elemental, numerical and sensible compositions of each step.

    A step that does not print a composition, e.g. a flow-through print after a discontinuity, has none.

    @param output The path of the output file, relative to `DATA_DIR`
    @param key    The key of the composition
    """
    header = COMPOSITION_HEADERS[key]
    for step, lines in step_lines(output):
        elements = getattr(step, key)
        if not any(f"--- {header} ---" in line for line in lines):
            assert elements is None
            continue
        assert_elements_match(elements, read_composition_table(lines, header))


## The header of the sensible composition
SENSIBLE_HEADER = "Sensible Composition of the Aqueous Solution"


## A sensible composition, as EQ6 writes it, without the oxygen fugacity and aqueous properties that EQ3NR writes after
## it
SENSIBLE_LINES = [
    "\n",
    "   Species                    mg/L       mg/kg.sol    Molarity     Molality\n",
    "\n",
    " Ca++                      6.45921E+01  6.45158E+01  1.61166E-03  1.61032E-03\n",
    " SO4--                     1.32515E-03  1.32359E-03  1.37945E-08  1.37830E-08\n",
    "\n",
    "   The above data have physical significance, but some may be\n",
    "   inconsistent with certain analytical methods or reporting schemes.\n",
    "\n",
]


def test_read_eq6_sensible_composition() -> None:
    """Ensure that `read_eq6_sensible_composition` reads the table of the sensible composition, and nothing after it."""
    header: Header[Eq6Data] = Header(pattern=SENSIBLE_HEADER)
    section = Section(header, 100, [header_text(SENSIBLE_HEADER), *SENSIBLE_LINES], SENSIBLE_HEADER, None)
    assert read_eq6_sensible_composition(section) == {
        "sensible_composition": [
            Element(
                name="Ca++", concentration=64.5921, mass_fraction=64.5158, molarity=1.61166e-03, molality=1.61032e-03
            ),
            Element(
                name="SO4--",
                concentration=1.32515e-03,
                mass_fraction=1.32359e-03,
                molarity=1.37945e-08,
                molality=1.37830e-08,
            ),
        ]
    }
