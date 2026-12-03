"""
Provide hand-built models of problems from the test corpus, for the golden-file tests of the renderers.

Each model reproduces a corpus file exactly when rendered in that file's format. Titles are free text with their
lines separated by newlines and trailing blanks removed; a title that ends with a blank line ends with a newline.
"""

from __future__ import annotations

from eq36.inputs.common import BasisSwitch
from eq36.inputs.enums import (
    ActivityModel,
    ActivityOptions,
    Eq3AdvancedPickup,
    Eq3ModelOptions,
    PrintOptions,
    ValueConstraint,
)
from eq36.inputs.eq3 import (
    BalanceOn,
    BasisConstraint,
    Eh,
    Eq3Input,
    Eq3Problem,
    HeterogeneousEquilibrium,
    LogFO2,
    NoBalance,
    Valued,
)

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


## The title of `eq3nr/hmw/calnacl.3i`
CALNACL_TITLE = """\
EQ3NR input file name= calnacl.3i
Description= "Calcite saturated water, PHRQPITZ test case 5a"
Version level= 8.0
Revised 02/14/97    Revisor= T.J. Wolery
This is part of the EQ3/6 Test Case Library

  Calcite saturated water, with a trace of sodium chloride. The log fCO2
is set to -2.0.

  Purpose: to initialize the EQ6 input file calhal.6i and to provide a
special reactant composition to EQ6 input file fwbrmix.6i (which is
initialized by calhal.6i). These input files represent test problem 5
from the PHRQPITZ manual (Plummer et al., 1988). This test case, although
involving a dilute water, uses Pitzer's equations. In the EQ6 test case
calhal.6i (PHRQPITZ test case 5b), this water will be equilibrated with
halite at a constant log fCO2 = -2.0 to create a brine. In the EQ6 test
case fwbrmix.6i (PHRQPITZ test case 5c), this brine will be mixed with the
original fluid (also at the same fixed value of log fCO2). For comparison
with the results of PHRQPITZ (Plummer et al., 1988, p. 102-119), the
Harvie-Moller-Weare model (Harvie, Moller, and Weare, 1984) should be
employed.

  Note: this problem was solved by Plummer et al. (1988) by adding calcite
to pure water at fixed log fCO2. This could be done in like manner with
EQ3/6, first using EQ3NR to make up the starting fluid, then using EQ6 to
add calcite to saturation at fixed log fCO2. In general terms, that is the
safest procedure. The problem is here solved just using EQ3NR. Convergence
for such problems (i.e., ones employing solubility constraints in
conjunction with electrical balancing) can be sensitive to exactly how the
problem is set up and what initial value is supplied for the species to be
adjusted for electrical balance.

  The print option switch iopr(9) is set to 1 to direct the code to print
a table of mean ionic properties.

  The option switch iopt(19) is set to 3 to have the code write a pickup
file which is a full EQ6 input file, with the present fluid set up as a
special reactant to mix with itself. The lines defining the special reactant
will be copied into fwbrmix.6i file. The bottom half of the pickup file will
be used to construct the calhal.6i file in the usual manner.

  Charge balance is achieved by adjusting the concentration of Ca2+
("uebal= Ca++"). It is critical to charge balance any fluid which is to be
used as a special reactant in a fluid-mixing calculation. See additional
comments in the title of EQ6 test case input file fwbrmix.6i.


                            References

Harvie, C.E., Moller, N., and Weare, J.H., 1984, The prediction of mineral
  solubilities in natural waters: The Na-K-Mg-Ca-H-Cl-SO4-OH-HCO3-CO3-CO2-
  H2O system to high ionic strengths at 25C: Geochimica et Cosmochimica
  Acta, v. 48, p. 723-751.

Plummer, L.N., Parkhurst, D.L., Fleming, G.W., and Dunkle, S.A., 1988,
  A Computer Program Incorporating Pitzer's Equations for Calculation of
  Geochemical Reactions in Brines: Water Resources Investigations Report
  88-4153, U.S. Geological Survey, Reston, Virginia, 310 p.
"""

## `eq3nr/hmw/calnacl.3i`: one problem balanced on Ca++, with no special basis switches, a log fO2 redox constraint,
## heterogeneous equilibrium constraints, and non-default `iopt(19)`, `iopg(1)` and `iopr(9)` choices
CALNACL = Eq3Input(
    problems=(
        Eq3Problem(
            title=CALNACL_TITLE,
            temperature=25.0,
            electrical_balance=BalanceOn(species="Ca++"),
            redox=LogFO2(log_bars=0.0),
            basis_species=(
                BasisConstraint(species="H+", constraint=HeterogeneousEquilibrium(phase="Calcite", value=0.0)),
                BasisConstraint(species="Ca++", constraint=Valued(kind=ValueConstraint.MOLALITY, value=1e-3)),
                BasisConstraint(species="HCO3-", constraint=HeterogeneousEquilibrium(phase="CO2(g)", value=-2.0)),
                BasisConstraint(species="Na+", constraint=Valued(kind=ValueConstraint.MOLALITY, value=1e-10)),
                BasisConstraint(species="Cl-", constraint=Valued(kind=ValueConstraint.MOLALITY, value=1e-10)),
            ),
            model_options=Eq3ModelOptions(advanced_pickup=Eq3AdvancedPickup.FLUID_MIXING),
            activity_options=ActivityOptions(model=ActivityModel.PITZER),
            print_options=PrintOptions(mean_activity_coefficients=True),
        ),
    ),
)

## The title of the first problem of `eq3nr/cmp/bo3bufs.3i`
BO3BUFS_TITLE = """\
EQ3NR input file name= bo3bufs.3i
Description= "Three borate pH buffers (pH 8, 9, and 10 at 25C)"
Version level= 8.0
Revised 02/14/97    Revisor= T.J. Wolery
This is part of the EQ3/6 Test Case Library

  Compute the pH values of the following buffers at 25C:

    "pH 8"  buffer: 0.05 m H3BO3 + 0.004 m NaOH
    "pH 9"  buffer: 0.05 m H3BO3 + 0.021 m NaOH
    "pH 10" buffer: 0.05 m H3BO3 + 0.044 m NaOH

In Knauss and Wolery (1986, Table 5), the respective calculated 25C pH
values were 8.06, 9.07, and 10.06.

  Purpose: to test the code's ability to compute pH from electrical
balance, and to test the code's ability to run stacked inputs on a single
input file. This input file also provides a test of the thermodynamic data
file that is employed, normally the "com" file.

                            References

Knauss, K.G., and Wolery, T.J., 1986, Dependence of albite dissolution
  kinetics on pH and time at 25C and 70C: Geochimica et Cosmochimica Acta,
  v. 50, p. 2481-2497.
"""


def bo3bufs_problem(title: str, ph: float, sodium: float) -> Eq3Problem:
    """
    Build a problem of `eq3nr/cmp/bo3bufs.3i`, a borate buffer of 0.05 molal B(OH)3(aq) balanced on H+.

    @param title  The title of the problem
    @param ph     The initial pH, adjusted by electrical balancing
    @param sodium The molality of Na+

    @return The problem
    """
    return Eq3Problem(
        title=title,
        temperature=25.0,
        electrical_balance=BalanceOn(species="H+"),
        redox=LogFO2(log_bars=-0.7),
        basis_species=(
            BasisConstraint(species="H+", constraint=Valued(kind=ValueConstraint.PH, value=ph)),
            BasisConstraint(species="Na+", constraint=Valued(kind=ValueConstraint.MOLALITY, value=sodium)),
            BasisConstraint(species="B(OH)3(aq)", constraint=Valued(kind=ValueConstraint.MOLALITY, value=0.05)),
        ),
    )


## `eq3nr/cmp/bo3bufs.3i`: three stacked borate buffer problems that differ only in title, pH and Na+ molality
BO3BUFS = Eq3Input(
    problems=(
        bo3bufs_problem(BO3BUFS_TITLE, 8.0, 0.004),
        bo3bufs_problem(
            """\
Version level= 8.0
EQ3NR input file name= bo3bufs.3i (cont.)

    "pH 9" buffer: 0.05 m H3BO3 + 0.021 m NaOH
""",
            9.0,
            0.021,
        ),
        bo3bufs_problem(
            """\
Version level= 8.0
EQ3NR input file name= bo3bufs.3i (cont.)

    "pH 10" buffer: 0.05 m H3BO3 + 0.044 m NaOH
""",
            10.0,
            0.044,
        ),
    ),
)
