"""
Provide hand-built models of problems from the test corpus, for the golden-file tests of the renderers.

Each model reproduces a corpus file exactly when rendered in that file's format. Titles are free text with their
lines separated by newlines and trailing blanks removed; a title that ends with a blank line ends with a newline.
"""

from __future__ import annotations

from eq36.inputs.common import BasisSwitch
from eq36.inputs.enums import ValueConstraint
from eq36.inputs.eq3 import BasisConstraint, Eh, Eq3Input, Eq3Problem, NoBalance, Valued

## The title of `eq3nr/cmp/j13wsf.3i`
J13WSF_TITLE = """\
EQ3NR input file name= j13wsf.3i
Description= "J-13 well water, with traces of spent fuel components"
Version level= 8.0
Revised 02/14/97    Revisor= T.J. Wolery
This is part of the EQ3/6 Test Case Library

  Water from well J-13 at the Nevada Test Site, spiked with trace amounts of
spent nuclear fuel components. The composition is otherwise identical to that
in the EQ3NR test case input file j13w.3i, which is based on data reported
by Harrar et al. (1990). Water from this well is commonly used to represent
the groundwater at the proposed high-level nuclear waste repository at Yucca
Mountain, Nevada.

  The solution contains NO3-, but not other forms of nitrogen. The strict
basis species on the input file is presumed to be NH3(aq). A special basis
switch is made to make NO3- the strict basis species for nitrogen. The basis
species NH3(aq), N2(aq), and N3- (azide), and the the master organic basis
species, Acetic_acid(aq), are not suppressed here, as they may be formed by
reactions involving the highly reducing spent fuel which appears in the
EQ6 simulation which this EQ3NR problem is designed to initialize.

  Purpose: to initialize the EQ6 test case input file j13wsf.6i, which
simulates the interaction of J-13 well water with spent nuclear fuel. The
present input file also tests the ability of EQ3NR to handle a system
containing a large number of components.


                            References

Harrar, J.E., Carley, J.F., Isherwood, W.F., and Raber, E., 1990, Report of
  the Committee to Review the Use of J-13 Well Water in Nevada Nuclear Waste
  Storage Investigations: UCID-21867, Lawrence Livermore National Laboratory,
  Livermore, California.
"""

## The trace spent fuel components of `eq3nr/cmp/j13wsf.3i`, each at 1e-12 molal
J13WSF_TRACES = (
    "Am+++",
    "Cs+",
    "Cu++",
    "I-",
    "Np++++",
    "Ni++",
    "Pb++",
    "Pu++++",
    "Ra++",
    "SeO3--",
    "Sn++",
    "TcO4-",
    "Th++++",
    "UO2++",
)

## `eq3nr/cmp/j13wsf.3i`: one problem with a special basis switch, an Eh redox constraint, and constraints in mg/L,
## pH and molality; everything else takes its default
J13WSF = Eq3Input(
    problems=(
        Eq3Problem(
            title=J13WSF_TITLE,
            special_basis_switches=(BasisSwitch(original="NH3(aq)", replacement="NO3-"),),
            temperature=25.0,
            electrical_balance=NoBalance(),
            redox=Eh(volts=0.34),
            basis_species=(
                *(
                    BasisConstraint(species=species, constraint=Valued(kind=ValueConstraint.MG_PER_L, value=value))
                    for species, value in (
                        ("Na+", 45.8),
                        ("SiO2(aq)", 60.97),
                        ("Ca++", 13.0),
                        ("K+", 5.04),
                        ("Mg++", 2.01),
                        ("Li+", 0.048),
                    )
                ),
                BasisConstraint(species="H+", constraint=Valued(kind=ValueConstraint.PH, value=7.41)),
                *(
                    BasisConstraint(species=species, constraint=Valued(kind=ValueConstraint.MG_PER_L, value=value))
                    for species, value in (
                        ("HCO3-", 140.4),
                        ("O2(aq)", 5.6),
                        ("F-", 2.18),
                        ("Cl-", 7.14),
                        ("NO3-", 8.78),
                        ("SO4--", 18.4),
                        ("B(OH)3(aq)", 0.766),
                        ("Al+++", 0.008),
                        ("Mn++", 0.012),
                        ("Fe++", 0.04),
                        ("Sr++", 0.04),
                        ("HPO4--", 0.12),
                    )
                ),
                *(
                    BasisConstraint(species=species, constraint=Valued(kind=ValueConstraint.MOLALITY, value=1e-12))
                    for species in J13WSF_TRACES
                ),
            ),
        ),
    ),
)
