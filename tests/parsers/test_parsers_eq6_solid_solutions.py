"""Test the solid solution product phases handler of the section-based EQ6 output parser, `eq36.parsers.eq6`."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from eq36.parsers.eq6 import Eq6Data, read_solid_solution_product_phases
from eq36.parsers.models import EndMemberSaturation, SaturationState, SolidSolutionProductPhase
from tests.parsers.common import (
    assert_solid_solutions_match,
    make_section,
    read_solid_solutions_table,
)
from tests.parsers.test_parsers_eq6 import OUTPUTS, step_lines

if TYPE_CHECKING:
    from eq36.parsers.sections import Section

## The header of the solid solution product phases
PRODUCT_PHASES_HEADER = "Solid Solution Product Phases"


## A solid solution product phase, as `prtsso` writes it, from `cmp/heatswfl.6o`
PRODUCT_PHASE_LINES = [
    "\n",
    "\n",
    "                --- Saponite-tri ---\n",
    "\n",
    "   Ideal solution\n",
    "\n",
    "    Component                    x           Log x   Log lambda  Log activity\n",
    "\n",
    " Saponite-Ca                 1.0825E-01     -0.9656      0.6469     -0.3186\n",
    " Saponite-H                  4.1824E-05     -4.3786      2.9336     -1.4449\n",
    "\n",
    "\n",
    "    Mineral                       Log Q/K         Aff, kcal    State\n",
    "\n",
    " Saponite-tri                        0.0000          0.0000   SATD\n",
    "   Saponite-Ca                       0.0000          0.0000   SATD\n",
    "   Saponite-H                        0.0000          0.0000   SATD\n",
    "\n",
    "\n",
]


## The narrative after a step, which `dumpdp` interrupts with a header of its own (format 1000)
NARRATIVE_LINES = [
    " - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -\n",
    "\n",
    " Steps completed=     1, iter=   8, ncorr= 0\n",
    "\n",
    " --- Saponite-tri is no longer precipitating ---\n",
    "       Shifted: Saponite-tri\n",
    "\n",
]


## The solid solution in `PRODUCT_PHASE_LINES`
PRODUCT_PHASE = SolidSolutionProductPhase(
    name="Saponite-tri",
    model="Ideal solution",
    log_qk=0.0,
    affinity=0.0,
    saturation_state=SaturationState.SATURATED,
    end_members=[
        EndMemberSaturation(
            name="Saponite-Ca",
            x=1.0825e-01,
            log_x=-0.9656,
            log_lambda=0.6469,
            log_activity=-0.3186,
            log_qk=0.0,
            affinity=0.0,
            saturation_state=SaturationState.SATURATED,
        ),
        EndMemberSaturation(
            name="Saponite-H",
            x=4.1824e-05,
            log_x=-4.3786,
            log_lambda=2.9336,
            log_activity=-1.4449,
            log_qk=0.0,
            affinity=0.0,
            saturation_state=SaturationState.SATURATED,
        ),
    ],
)


def product_phases_section(*lines: str) -> Section[Eq6Data]:
    """
    Build a section of the solid solution product phases, starting at index 100, from the lines after its header.

    @param lines The lines of the section after its header

    @return The section
    """
    return make_section(PRODUCT_PHASES_HEADER, *lines)


@pytest.mark.parametrize("narrative", [NARRATIVE_LINES, []], ids=["with-narrative", "at-section-end"])
def test_read_solid_solution_product_phases(narrative: list[str]) -> None:
    """
    Ensure that `read_solid_solution_product_phases` reads each solid solution, and not the narrative after the step.

    The header with which `dumpdp` reports a phase that is no longer precipitating is not a solid solution.

    @param narrative The lines that follow the solid solutions in the section
    """
    output = read_solid_solution_product_phases(product_phases_section(*PRODUCT_PHASE_LINES, *narrative))
    assert output == {"solid_solution_product_phases": [PRODUCT_PHASE]}


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_solid_solution_product_phases(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the solid solution product phases of each step, and none for a step without them.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for step, lines in step_lines(output):
        expected = read_solid_solutions_table(lines, PRODUCT_PHASES_HEADER)
        phases = step.solid_solution_product_phases
        if expected is None:
            assert phases is None
        else:
            assert phases is not None
            assert_solid_solutions_match(phases, expected)
