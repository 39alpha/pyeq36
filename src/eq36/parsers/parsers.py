"""Provide a parsers for the EQ3 and EQ6 output files."""

from __future__ import annotations

import io
import re
import warnings
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, TypeAlias

import numpy as np
from typing_extensions import TypedDict

from eq36.parsers.exceptions import ParserError
from eq36.parsers.utils import field_as_float, safe_log10

if TYPE_CHECKING:
    from collections.abc import Callable

    from eq36.parsers.models import (
        AqueousSpecies,
        Element,
        Gas,
        PureSolid,
        RedoxReaction,
        SolidSolution,
    )

BLANK_LINE = re.compile(r"^\s*$")
CAPTURE_HEADER_PATTERN = re.compile(r"^\s*---\s*(.+)\s*---\s*$")


def read_key_value(line: str) -> tuple[str, np.float64]:
    """Read a key value pair."""
    key, value = line.strip().split("=")
    return key, field_as_float(value)


def read_key_value_unit(line: str) -> tuple[str, np.float64, str]:
    """Read a key value pair with a unit."""
    key, value = line.strip().split("=")
    value, unit, *_ = value.strip().split()
    return key, field_as_float(value), unit


def read_basic_property(line: str, name: str, units: list[str] | None = None) -> np.float64:
    """Read a basic property."""
    line = line.strip()
    if not line.startswith(f"{name}="):
        msg = f"expected {name} entry"
        raise ParserError(msg)
    if units is None or len(units) == 0:
        _default_key, value = read_key_value(line)
    else:
        _default_key, value, unit = read_key_value_unit(line)
        if unit.lower() not in units:
            msg = f"expected {name} in {units[0]}"
            raise ParserError(msg)
    return value


def read_basic_table(
    lines: list[str],
    line_num: int,
    *column_names: str,
    row_names: list[str] | None = None,
) -> dict[str, dict[str, np.float64]]:
    """Read a table of values."""
    table: dict[str, dict[str, np.float64]] = {}

    for i, line in enumerate(lines):
        if BLANK_LINE.match(line):
            break

        name, *columns = line.strip().split()
        if row_names is not None:
            if len(table) >= len(row_names):
                msg = f"expected {len(row_names)} rows, got more"
                raise ParserError(msg, linenum=line_num + i + 1)
            name = row_names[len(table)]
        if len(column_names) != len(columns):
            msg = f"expected {len(column_names)} columns, got {len(columns)}"
            raise ParserError(msg, linenum=line_num + i + 1)
        table[name] = dict(zip(column_names, map(field_as_float, columns), strict=True))

    if row_names is not None and len(table) != len(row_names):
        msg = f"expected {len(row_names)} rows, got {len(table)}"
        raise ParserError(msg, linenum=line_num + 1)

    return table


def read_log_property(
    lines: list[str],
    start: int,
    name: str,
    units: list[str] | None = None,
) -> tuple[np.float64, np.float64]:
    """Read a log-valued property."""
    if len(name) == 0:
        msg = "expected name to be a non-empty string"
        raise ParserError(msg)
    log_name = "Log " + name.lower()
    value = read_basic_property(lines[start], name, units=units)
    log_value = read_basic_property(lines[start + 1], log_name)
    return value, log_value


@dataclass(frozen=True, slots=True)
class Section:
    """A raw section from the file."""

    ## The section header
    header: Header
    ## The line number of the file at which the section starts, i.e. the line number of the section header
    start: int
    ## The newline terminated lines of the section
    lines: list[str]

    def parse(self) -> Eq3Output | None:
        """Parse the section with the header's handler if one exists."""
        if self.header.handler is not None:
            return self.header.handler(self)

        return None


def read_prolog(section: Section) -> Eq3Output:
    """Read the prolog."""
    return {
        "temperature": read_basic_property(section.lines[-8], "Temperature", units=["c"]),
        "pressure": read_basic_property(section.lines[-3], "Pressure", units=["bars"]),
    }


def read_elemental_composition(section: Section) -> Eq3Output:
    """Read elemental compositions."""
    table = read_basic_table(
        section.lines[4:],
        section.start + 4,
        "concentration",
        "mass_fraction",
        "molarity",
        "molality",
    )
    elements: list[Element] = []
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=RuntimeWarning)
        for name, props in table.items():
            elements.append(
                {
                    "name": name,
                    "log_molality": safe_log10(props["molality"]),
                    "mass_fraction": props["mass_fraction"] * np.float64(1e-6),
                }
            )
    return {"elements": elements}


def read_bulk_properties(section: Section) -> Eq3Output:
    """Read the bulk properties."""
    i = 0
    while not section.lines[i].strip().startswith("Oxygen fugacity"):
        i += 1

    _, log_fo2 = read_log_property(section.lines, i, "Oxygen fugacity", units=["bars", "bar"])
    _, log_activity_water = read_log_property(section.lines, i + 3, "Activity of water")
    mole_fraction_water, _ = read_log_property(section.lines, i + 6, "Mole fraction of water")

    return {
        "log_fo2": log_fo2,
        "log_activity_water": log_activity_water,
        "mole_fraction_water": mole_fraction_water,
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class Header:
    """A known header."""

    pattern: str | re.Pattern[str] | list[str] | list[re.Pattern[str]]
    required: bool = True
    is_container: bool = False
    handler: Callable[[Section], Eq3Output] | None = None

    @property
    def key(self) -> str:
        """Get a unique key for a the header."""
        pattern = self.pattern[0] if isinstance(self.pattern, list) else self.pattern
        return pattern if isinstance(pattern, str) else pattern.pattern

    def match(self, header: str) -> bool:
        """Match a string against the header pattern."""
        patterns = self.pattern if isinstance(self.pattern, list) else [self.pattern]
        for pattern in patterns:
            if (isinstance(pattern, str) and pattern == header) or (
                isinstance(pattern, re.Pattern) and pattern.match(header)
            ):
                return True
        return False


def split_sections(lines: list[str], headers: list[Header]) -> list[Section]:  # noqa: C901
    """Split the sections."""
    if not headers:
        msg = "headers must have a _prolog_ and _epilog_ header at least"
        raise ParserError(msg)
    if headers[0].pattern != "_prolog_":
        msg = 'the first header of the headers list must be a "_prolog_"'
        raise ParserError(msg)
    if headers[-1].pattern != "_epilog_":
        msg = 'the last header of the headers list must be an "_epilog_"'
        raise ParserError(msg)

    sections: list[Section] = []

    prolog_header = headers[0]
    epilog_header = headers[-1]
    headers = headers[1:-1]

    header = prolog_header
    section = Section(header, 0, [])
    for j, line in enumerate(lines):
        next_header = re.match(CAPTURE_HEADER_PATTERN, line)
        if next_header:
            next_header = next_header[1].strip()
            section_num = next((i for i, h in enumerate(headers) if h.match(next_header)), None)
            if section_num is not None:
                sections.append(replace(section, lines=lines[section.start : j]))
                header = headers[section_num]
                section = Section(header, j, [])
                headers = headers[section_num + 1 :]
            elif not header.is_container:
                msg = f"unexpected header {next_header!r}"
                raise ParserError(msg, linenum=j + 1)

    for k, line in enumerate(reversed(lines[section.start :])):
        if re.match(r"^(\s-)+$", line):
            sections.append(replace(section, lines=lines[section.start : -k - 1]))
            section = Section(epilog_header, section.start + len(sections[-1].lines), [])
            break

    sections.append(replace(section, lines=lines[section.start :]))

    if sections[-1].header.pattern != "_epilog_":
        msg = f'the final section must be an "_epilog_", found "{header.pattern!s}"'
        raise ParserError(msg)

    return sections


HEADERS = [
    Header(pattern="_prolog_", required=False, handler=read_prolog),
    Header(pattern="Pitzer Interaction Coefficient Summary", required=False),
    Header(pattern="Pitzer Interaction Coefficient Sets", required=False),
    Header(pattern="Generic Ion Exchange Phase Setup", required=False, is_container=True),
    Header(pattern="Numbers of Phases, Species, and Groups Thereof"),
    Header(pattern="Original Input Constraints"),
    Header(pattern="Input Solid Solution Compositions", required=False),
    Header(pattern="Modified Input Constraints"),
    Header(pattern="Inactive Species"),
    Header(pattern="Listing of Species and Reactions", required=False),
    Header(pattern="Elemental Composition of the Aqueous Solution", handler=read_elemental_composition),
    Header(pattern="Numerical Composition of the Aqueous Solution"),
    Header(pattern="Sensible Composition of the Aqueous Solution", handler=read_bulk_properties),
    Header(pattern=["The pH, Eh, pe-, and Ah on various pH scales", "The pH on various pH scales"]),
    Header(pattern="HCO3-CO3-OH Total Alkalinity", required=False),
    Header(pattern="Extended Total Alkalinity", required=False),
    Header(pattern="Input Total Alkalinity", required=False),
    Header(pattern="Electrical Balance Totals"),
    Header(pattern=re.compile(r"Electrical Balancing on (\S+)"), required=False),
    Header(
        pattern=[
            "Cation/H+ Activity Ratios",
            "Ion-H+ Activity Ratios",
            "Ion-H+ Activity Ratios and Neutral Species Activities",
        ],
        required=False,
    ),
    Header(pattern="Distribution of Aqueous Solute Species"),
    Header(pattern="Stoichiometric Mean Ionic Properties", required=False),
    Header(pattern="Mean Ionic Properties", required=False),
    Header(pattern=re.compile(r"(Major )?Species by Contribution to Aqueous Mass Balances"), required=False),
    Header(pattern="Aqueous Redox Reactions"),
    Header(pattern="Saturation States of Aqueous Reactions Not Fixed at Equilibrium"),
    Header(pattern="Saturation States of Pure Solids", required=False),
    Header(pattern="Saturation States of Pure Liquids", required=False),
    Header(pattern="Saturation States of Solid Solutions", required=False),
    Header(pattern="Saturation States of Generic Ion Exchangers", required=False),
    Header(pattern="Summary of Saturated and Supersaturated Phases", required=False),
    Header(pattern="Saturation States of Input Solid Solutions", required=False, is_container=True),
    Header(pattern="Saturation States of Hypothetical Solid Solutions", required=False, is_container=True),
    Header(pattern="Saturation States of Input Generic Ion Exchangers", required=False),
    Header(pattern="Generic Ion Exchangers", required=False, is_container=True),
    Header(pattern="Fugacities", required=False),
    Header(pattern="_epilog_", required=False),
]


class Eq3Output(TypedDict, closed=True, total=False):
    """The output of Eq3."""

    temperature: np.float64
    pressure: np.float64
    ph: np.float64
    log_fo2: np.float64
    log_activity_water: np.float64
    eh: np.float64
    log_ionic_strength: np.float64
    solute_mass: np.float64
    solvent_mass: np.float64
    solution_mass: np.float64
    tds: np.float64
    elements: list[Element]
    aqueous_species: list[AqueousSpecies]
    pure_solids: list[PureSolid]
    solid_solutions: list[SolidSolution]
    gases: list[Gas]
    redox_reactions: list[RedoxReaction]
    mole_fraction_water: np.float64
    log_gamma_water: np.float64
    pe: np.float64
    Ah: np.float64
    log_stoichiometric_ionic_strength: np.float64
    ionic_asymmetry: np.float64
    stoichiometric_ionic_asymmetry: np.float64
    osmotic_coefficient: np.float64
    stoichiometric_osmotic_coefficient: np.float64
    log_sum_molalities: np.float64
    log_sum_stoichiometric_molalities: np.float64
    charge_imbalance: np.float64
    solute_fraction: np.float64
    solvent_fraction: np.float64

    pcH: np.float64 | None
    pHCl: np.float64 | None
    anions: np.float64 | None
    cations: np.float64 | None
    total_charge: np.float64 | None
    mean_charge: np.float64 | None
    solution_volume: np.float64 | None
    extended_alkalinity: np.float64 | None


OutputType: TypeAlias = Eq3Output


def parse(
    file: str | Path | io.TextIOBase | list[str],
    headers: list[Header],
    output_type: type[OutputType],
    *,
    filename: str | Path | None = None,
) -> OutputType:
    """Parse an output file based on the headers provided."""
    try:
        if isinstance(file, (str, Path)):
            with Path(file).open("r") as handle:
                return parse(handle, headers, output_type, filename=filename if filename is not None else file)
        if isinstance(file, io.TextIOBase):
            return parse(file.readlines(), headers, output_type, filename=filename)
    except FileNotFoundError as e:
        msg = "failed to open 3o file"
        raise ParserError(msg) from e

    filename = str(filename) if isinstance(filename, Path) else filename

    sections = split_sections(file, headers)

    output: output_type = {}
    for section in sections:
        try:
            parsed_section = section.parse()
        except ParserError:
            raise
        except (IndexError, ValueError) as err:
            msg = f"failed to parse section {section.header.key!s}"
            raise ParserError(msg, filename=filename, linenum=section.start + 1) from err

        if parsed_section:
            output.update(parsed_section)

    return output


def parse_eq3(file: str | Path | io.TextIOBase | list[str], *, filename: str | Path | None = None) -> Eq3Output:
    """Parse an EQ3 output file."""
    return parse(file, HEADERS, Eq3Output, filename=filename)
