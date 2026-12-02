"""Test the aqueous solution charge balance handler of the section-based EQ6 output parser, `eq36.parsers.eq6`."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import msgspec
import pytest

from eq36.parsers.eq6 import Eq6Data, read_charge_balance
from eq36.parsers.exceptions import ParserError
from eq36.parsers.models import AqueousSolutionChargeBalance
from tests.parsers.common import (
    make_section,
)
from tests.parsers.test_parsers_eq6 import OUTPUTS, step_lines

if TYPE_CHECKING:
    from eq36.parsers.sections import Section

## The header of the aqueous solution charge balance
CHARGE_BALANCE_HEADER = "Aqueous Solution Charge Balance"


## The lines of the aqueous solution charge balance, after its header, as `scripz` writes them (format 1510)
CHARGE_BALANCE_LINES = [
    "\n",
    "          Actual Charge imbalance=  8.4756E-12 eq\n",
    "        Expected Charge imbalance=  8.4757E-12 eq\n",
    "               Charge discrepancy= -1.2038E-16 eq\n",
    "              Sigma |equivalents|=  4.2910E-02 eq\n",
    "\n",
    "          Actual Charge imbalance=  8.4592E-12 eq/kg.solu\n",
    "        Expected Charge imbalance=  8.4595E-12 eq/kg.solu\n",
    "               Charge discrepancy= -1.2015E-16 eq/kg.solu\n",
    "              Sigma |equivalents|=  4.2828E-02 eq/kg.solu\n",
    "\n",
    "      Relative charge discrepancy= -2.8054E-15\n",
    "\n",
    "\n",
]


## The aqueous solution charge balance in `CHARGE_BALANCE_LINES`
CHARGE_BALANCE = AqueousSolutionChargeBalance(
    actual_charge_imbalance_eq=8.4756e-12,
    expected_charge_imbalance_eq=8.4757e-12,
    charge_discrepancy_eq=-1.2038e-16,
    sigma_equivalents_eq=4.2910e-02,
    actual_charge_imbalance_eq_per_kg_sol=8.4592e-12,
    expected_charge_imbalance_eq_per_kg_sol=8.4595e-12,
    charge_discrepancy_eq_per_kg_sol=-1.2015e-16,
    sigma_equivalents_eq_per_kg_sol=4.2828e-02,
    relative_charge_discrepancy=-2.8054e-15,
)


## The keys of `AqueousSolutionChargeBalance`, in the order of the lines of `CHARGE_BALANCE_LINES` that hold them
CHARGE_BALANCE_KEYS = list(AqueousSolutionChargeBalance.__struct_fields__)


def charge_balance_section(*lines: str) -> Section[Eq6Data]:
    """
    Build a section of the aqueous solution charge balance, starting at index 100, from the lines after its header.

    @param lines The lines of the section after its header

    @return The section
    """
    return make_section(CHARGE_BALANCE_HEADER, *lines)


def test_read_charge_balance() -> None:
    """Ensure that `read_charge_balance` reads the charge balance in equivalents and per kilogram of solution."""
    output = read_charge_balance(charge_balance_section(*CHARGE_BALANCE_LINES))
    assert output == {"aqueous_solution_charge_balance": CHARGE_BALANCE}


@pytest.mark.parametrize(
    ("line", "missing"),
    list(zip([line for line in CHARGE_BALANCE_LINES if line.strip()], CHARGE_BALANCE_KEYS, strict=True)),
    ids=CHARGE_BALANCE_KEYS,
)
def test_read_charge_balance_rejects_missing_value(line: str, missing: str) -> None:
    """
    Ensure that `read_charge_balance` raises a `ParserError`, located at the section's header, without a value.

    Each value in equivalents is told apart from the one per kilogram of solution by its unit.

    @param line    The line of the value that is removed
    @param missing The key of the missing value
    """
    lines = [entry for entry in CHARGE_BALANCE_LINES if entry != line]
    message = f"failed to find aqueous charge balance properties: {[missing]!r} at line 101"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_charge_balance(charge_balance_section(*lines))


def test_read_charge_balance_rejects_unknown_units() -> None:
    """Ensure that `read_charge_balance` raises a `ParserError`, at its line, for a value in an unknown unit."""
    lines = [line.replace("8.4756E-12 eq", "8.4756E-12 meq") for line in CHARGE_BALANCE_LINES]
    message = "expected Actual Charge imbalance in ['eq', 'eq/kg.solu'] at line 103"
    with pytest.raises(ParserError, match=re.escape(message)):
        _ = read_charge_balance(charge_balance_section(*lines))


## The units of the values of the aqueous solution charge balance, by the suffix of the keys holding them
CHARGE_BALANCE_UNITS = {"eq": "_eq", "eq/kg.solu": "_eq_per_kg_sol", None: ""}


## The names of the values of the aqueous solution charge balance, by the stem of the keys holding them
CHARGE_BALANCE_NAMES = {
    "Actual Charge imbalance": "actual_charge_imbalance",
    "Expected Charge imbalance": "expected_charge_imbalance",
    "Charge discrepancy": "charge_discrepancy",
    "Sigma |equivalents|": "sigma_equivalents",
    "Relative charge discrepancy": "relative_charge_discrepancy",
}


def read_charge_balance_table(lines: list[str]) -> dict[str, float] | None:
    """
    Read the aqueous solution charge balance of a step of an EQ6 output independently of the parser.

    @param lines The lines of the step

    @return The values, by key, or `None` if the step does not print the charge balance
    """
    start = next((i for i, line in enumerate(lines) if f"--- {CHARGE_BALANCE_HEADER} ---" in line), None)
    if start is None:
        return None
    stop = next((i for i in range(start + 1, len(lines)) if "---" in lines[i]), len(lines))
    values: dict[str, float] = {}
    for line in lines[start + 1 : stop]:
        name, sep, rest = line.partition("=")
        if not sep:
            continue
        value, *unit = rest.split()
        key = CHARGE_BALANCE_NAMES[name.strip()] + CHARGE_BALANCE_UNITS[unit[0] if unit else None]
        values[key] = float(value)
    return values


@pytest.mark.parametrize("output", OUTPUTS)
def test_parse_eq6_reads_charge_balance(output: str) -> None:
    """
    Ensure that `parse_eq6` reads the aqueous solution charge balance of each step, and none for a step without it.

    @param output The path of the output file, relative to `DATA_DIR`
    """
    for step, lines in step_lines(output):
        expected = read_charge_balance_table(lines)
        balance = step.aqueous_solution_charge_balance
        if expected is None:
            assert balance is None
        else:
            assert balance is not None
            assert msgspec.structs.asdict(balance) == pytest.approx(expected, rel=1e-12)
