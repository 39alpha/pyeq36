"""
Test the menu-format renderer, `eq36.inputs.menu`.

Each hand-built model in `tests.inputs.problems` is rendered in menu format and compared byte for byte with its file in
the menu-format test corpus. Options that those models do not use are checked by rendering a variant of a model with the
option, and comparing the block that it affects with the same block in a corpus file that uses it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import msgspec
import pytest

from eq36.format import InputFormat
from eq36.inputs.common import (
    ComponentFraction,
    ExchangerComposition,
    ExchangeReaction,
    ExchangeSite,
    IonExchanger,
    SiteComposition,
)
from eq36.inputs.enums import EnthalpyUnits, ExchangeModel, IonPairKind, LogKUnits, VolumeUnits
from eq36.inputs.eq3 import (
    BasisConstraint,
    Couple,
    Eq3Input,
    HeterogeneousEquilibrium,
    HomogeneousEquilibrium,
    IonPairActivity,
    MakeNonBasis,
    O2Line,
    Suppressed,
    TdsPerLiter,
)
from eq36.inputs.eq6 import Eq6Input, Reactant, SolidSolutionReactant
from eq36.inputs.menu import render_eq3, render_eq6
from eq36.outputs.pickup import RawBottomHalf
from tests.inputs.problems import BO3BUFS, CALNACL, CRISQTZ, HEATSWFL_6I, J13WSF, J13WSF_6I, SWXRCA_6I
from tests.outputs.helpers import DATA_DIR

if TYPE_CHECKING:
    from eq36.inputs.eq3 import Constraint, Eq3Problem
    from eq36.inputs.eq6 import Eq6Problem

## The menu-format test corpus
MENU_DIR = DATA_DIR / "menu"

## The EQ3NR models and the corpus files they reproduce, relative to `MENU_DIR`
EQ3_GOLDEN = [
    pytest.param(J13WSF, "eq3nr/cmp/j13wsf.3i", id="j13wsf"),
    pytest.param(CALNACL, "eq3nr/hmw/calnacl.3i", id="calnacl"),
    pytest.param(BO3BUFS, "eq3nr/cmp/bo3bufs.3i", id="bo3bufs"),
]


## The EQ6 models and the corpus files they reproduce, relative to `MENU_DIR`
EQ6_GOLDEN = [
    pytest.param(CRISQTZ, "eq6/cmp/crisqtz.6i", id="crisqtz"),
    pytest.param(HEATSWFL_6I, "eq6/cmp/heatswfl.6i", id="heatswfl"),
    pytest.param(J13WSF_6I, "eq6/cmp/j13wsf.6i", id="j13wsf.6i"),
    pytest.param(SWXRCA_6I, "eq6/cmp/swxrca.6i", id="swxrca"),
]


@pytest.mark.parametrize(("eq3", "path"), EQ3_GOLDEN)
def test_render_eq3_matches_corpus(eq3: Eq3Input, path: str) -> None:
    """
    Check that rendering an EQ3NR model in menu format reproduces its corpus file exactly.

    @param eq3  The model
    @param path The path of the corpus file, relative to the menu-format corpus
    """
    expected = (MENU_DIR / path).read_text()
    actual = render_eq3(eq3)
    assert actual.splitlines() == expected.splitlines()
    assert actual == expected


@pytest.mark.parametrize(("eq6", "path"), EQ6_GOLDEN)
def test_render_eq6_matches_corpus(eq6: Eq6Input, path: str) -> None:
    """
    Check that rendering an EQ6 model in menu format reproduces its corpus file exactly.

    The model's bottom half is taken from the corpus file itself, so this checks the top half and that the bottom half
    is written verbatim.

    @param eq6  The model
    @param path The path of the corpus file, relative to the menu-format corpus
    """
    expected = (MENU_DIR / path).read_text()
    actual = render_eq6(eq6)
    assert actual.splitlines() == expected.splitlines()
    assert actual == expected


def with_compact_bottom_half(problem: Eq6Problem) -> Eq6Problem:
    """
    Copy a problem, marking its bottom half as compact format.

    @param problem The problem

    @return The copy, whose bottom half has the same text but compact format
    """
    return msgspec.structs.replace(
        problem,
        bottom_half=RawBottomHalf(text=problem.bottom_half.text, format=InputFormat.COMPACT),
    )


def test_render_eq6_rejects_compact_bottom_half() -> None:
    """Check that rendering an EQ6 problem whose bottom half is compact format raises `ValueError`, naming it."""
    eq6 = Eq6Input(problems=(with_compact_bottom_half(CRISQTZ.problems[0]),))
    with pytest.raises(ValueError, match="problem 1: a compact bottom half cannot be written in menu format"):
        _ = render_eq6(eq6)


def test_render_eq6_rejects_compact_bottom_half_in_stack() -> None:
    """Check that a compact bottom half in the second of two stacked problems is caught and named."""
    problem = CRISQTZ.problems[0]
    eq6 = Eq6Input(problems=(problem, with_compact_bottom_half(problem)))
    with pytest.raises(ValueError, match="problem 2: a compact bottom half"):
        _ = render_eq6(eq6)


def block(lines: list[str], first: str, stop: str) -> list[str]:
    """
    Extract a block of lines, from the first line that starts with `first` up to the next line that starts with `stop`.

    @param lines The lines to search
    @param first The start of the first line of the block
    @param stop  The start of the line after the block

    @return The lines of the block, without the line that starts with `stop`
    """
    start = next((i for i, line in enumerate(lines) if line.startswith(first)), None)
    assert start is not None, f"no line starts with {first!r}"
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith(stop)), None)
    assert end is not None, f"no line after {first!r} starts with {stop!r}"
    return lines[start:end]


def j13wsf_with(**changes: object) -> Eq3Input:
    """
    Build a variant of the EQ3NR problem of `J13WSF`.

    @param changes The fields of the problem to change, by name

    @return An input file holding the variant alone
    """
    problem: Eq3Problem = msgspec.structs.replace(J13WSF.problems[0], **changes)
    return Eq3Input(problems=(problem,))


def exchange_site(name: str, log_k: float) -> ExchangeSite:
    """
    Build an exchange site of `eq3nr/cmp/sw2vxch.3i`, with one Ca++/Na+ exchange reaction.

    @param name  The name of the site
    @param log_k The log K of the exchange reaction, per equivalent

    @return The site
    """
    reaction = ExchangeReaction(
        reaction="Ca++ = Na+",
        log_k=log_k,
        log_k_units=LogKUnits.LOG_K,
        delta_h=0.0,
        delta_h_units=EnthalpyUnits.KCAL,
        delta_v=0.0,
        delta_v_units=VolumeUnits.CM3,
    )
    return ExchangeSite(name=name, stoichiometry=1.0, charge=-1.0, reactions=(reaction,))


def exchanger_composition(name: str, sites: tuple[str, ...]) -> ExchangerComposition:
    """
    Build the composition of an ion exchanger of `eq3nr/cmp/sw2vxch.3i`, with no Na+ or Ca++ on any site.

    @param name  The name of the exchanger
    @param sites The names of its sites

    @return The composition
    """
    species = (ComponentFraction(name="Na+", fraction=0.0), ComponentFraction(name="Ca++", fraction=0.0))
    return ExchangerComposition(
        exchanger=name,
        moles_per_kg_water=0.1,
        sites=tuple(SiteComposition(site=site, species=species) for site in sites),
    )


## The ion exchangers of `eq3nr/cmp/sw2vxch.3i`: two Vanselow exchangers, the first with two sites
SW2VXCH_EXCHANGERS = (
    IonExchanger(
        name="Exchanger 1",
        molecular_weight=100.0,
        model=ExchangeModel.VANSELOW,
        reference_temperature=25.0,
        sites=(exchange_site("Site A", 3.0), exchange_site("Site B", -1.5)),
    ),
    IonExchanger(
        name="Exchanger 2",
        molecular_weight=100.0,
        model=ExchangeModel.VANSELOW,
        reference_temperature=25.0,
        sites=(exchange_site("Site A", -4.0),),
    ),
)


## The ion exchanger compositions of `eq3nr/cmp/sw2vxch.3i`
SW2VXCH_COMPOSITIONS = (
    exchanger_composition("Exchanger 1", ("Site A", "Site B")),
    exchanger_composition("Exchanger 2", ("Site A",)),
)


## The EQ3NR options that the golden models do not use: the variant, the corpus file that uses the option, relative to
## `MENU_DIR`, and the starts of the first line of the block that the option affects and of the line after it
EQ3_OPTION_BLOCKS = [
    pytest.param(
        j13wsf_with(tds=TdsPerLiter(mg_per_l=3.54016e5)),
        "eq3nr/fmt/c4pgwbN2.3i",
        "|Total dissolved solutes option",
        "|Electrical balancing option",
        id="tds-per-liter",
    ),
    pytest.param(
        j13wsf_with(redox=O2Line()),
        "eq3nr/cmp/fo2mineq.3i",
        "|Default redox constraint",
        "|Aqueous Basis Species",
        id="o2-line",
    ),
    pytest.param(
        j13wsf_with(redox=Couple(species="NO3-")),
        "eq3nr/cmp/swrdxcp.3i",
        "|Default redox constraint",
        "|Aqueous Basis Species",
        id="couple",
    ),
    pytest.param(
        j13wsf_with(ion_exchangers=SW2VXCH_EXCHANGERS, exchanger_compositions=SW2VXCH_COMPOSITIONS),
        "eq3nr/cmp/sw2vxch.3i",
        "|Create Ion Exchangers",
        "|Solid Solution Compositions",
        id="ion-exchangers",
    ),
]


@pytest.mark.parametrize(("eq3", "path", "first", "stop"), EQ3_OPTION_BLOCKS)
def test_render_eq3_option_matches_corpus(eq3: Eq3Input, path: str, first: str, stop: str) -> None:
    """
    Check that rendering an EQ3NR option reproduces its block in a corpus file that uses it.

    @param eq3   A variant of a golden model that uses the option
    @param path  The path of the corpus file, relative to the menu-format corpus
    @param first The start of the first line of the block
    @param stop  The start of the line after the block
    """
    expected = (MENU_DIR / path).read_text().splitlines()
    actual = render_eq3(eq3).splitlines()
    assert block(actual, first, stop) == block(expected, first, stop)


def basis_rows(lines: list[str], species: str) -> list[str]:
    """
    Extract the rows of a basis species from the aqueous basis species block of an EQ3NR input file.

    @param lines   The lines of the file
    @param species The name of the basis species

    @return The row of the species, and the row naming its phase or counter-ion if there is one
    """
    rows = block(lines, "|Aqueous Basis Species", "* Valid jflag strings")
    start = next(i for i, line in enumerate(rows) if line.startswith(f"|{species.ljust(48)}|"))
    return rows[start : start + 2] if rows[start + 1].startswith("|->|") else rows[start : start + 1]


## The basis species constraints that the golden models do not use: the constraint, the basis species, and the corpus
## file that constrains that species in that way, relative to `MENU_DIR`
EQ3_BASIS_CONSTRAINTS = [
    pytest.param(Suppressed(), "O2(aq)", "eq3nr/cmp/cahco3.3i", id="suppressed"),
    pytest.param(HomogeneousEquilibrium(), "O2(aq)", "eq3nr/cmp/deionw.3i", id="homogeneous"),
    pytest.param(
        HeterogeneousEquilibrium(phase="CO2(g)", value=-1.5421), "HCO3-", "eq3nr/cmp/cahco3.3i", id="heterogeneous"
    ),
    pytest.param(
        IonPairActivity(kind=IonPairKind.LOG_MEAN_ACTIVITY, value=-4.3361, counter_ion="Cl-"),
        "H+",
        "eq3nr/hmw/swlmahcl.3i",
        id="log-mean-activity",
    ),
    pytest.param(MakeNonBasis(), "O2(aq)", "eq3nr/cmp/h2so4p02.3i", id="make-non-basis"),
]


@pytest.mark.parametrize(("constraint", "species", "path"), EQ3_BASIS_CONSTRAINTS)
def test_render_eq3_basis_constraint_matches_corpus(constraint: Constraint, species: str, path: str) -> None:
    """
    Check that rendering a basis species constraint reproduces its rows in a corpus file that uses it.

    The constraint replaces that of the same species in `J13WSF`.

    @param constraint The constraint
    @param species    The basis species that it constrains
    @param path       The path of the corpus file, relative to the menu-format corpus
    """
    basis_species = tuple(
        BasisConstraint(species=species, constraint=constraint) if basis.species == species else basis
        for basis in J13WSF.problems[0].basis_species
    )
    assert any(basis.species == species for basis in basis_species)
    expected = (MENU_DIR / path).read_text().splitlines()
    actual = render_eq3(j13wsf_with(basis_species=basis_species)).splitlines()
    assert basis_rows(actual, species) == basis_rows(expected, species)


def test_render_eq6_solid_solution_reactant_matches_corpus() -> None:
    """
    Check that rendering a solid solution reactant reproduces its composition in `eq6/cmp/j13wtuff.6i`.

    The reactant replaces the first reactant of `CRISQTZ`, and is the first solid solution reactant of the corpus file.
    """
    problem: Eq6Problem = CRISQTZ.problems[0]
    end_members = (
        ComponentFraction(name="Sanidine_high", fraction=0.585),
        ComponentFraction(name="Albite_high", fraction=0.415),
    )
    reactant = Reactant(
        name="Sanidine-ss", kind=SolidSolutionReactant(end_members=end_members), moles_remaining=1.694e-2
    )
    problem = msgspec.structs.replace(problem, reactants=(reactant, *problem.reactants[1:]))
    expected = (MENU_DIR / "eq6/cmp/j13wtuff.6i").read_text().splitlines()
    actual = render_eq6(Eq6Input(problems=(problem,))).splitlines()
    first, stop = "|->|Composition", "|->|Surface area option"
    assert block(actual, first, stop) == block(expected, first, stop)
