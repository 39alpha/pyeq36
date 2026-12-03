"""
Provide hand-built models of problems from the test corpus, for the golden-file tests of the renderers.

Each model reproduces a corpus file exactly when rendered in that file's format. Titles are free text with their
lines separated by newlines and trailing blanks removed; a title that ends with a blank line ends with a newline. The
bottom half of an EQ6 model is taken from its own corpus file, as the corpus PICKUP files differ from it.
"""

from __future__ import annotations

from eq36.format import InputFormat
from eq36.inputs.common import BasisSwitch, ComponentFraction, SiteComposition
from eq36.inputs.enums import (
    ActivityModel,
    ActivityOptions,
    Eq3AdvancedPickup,
    Eq3ModelOptions,
    Eq6ModelOptions,
    ExchangeModel,
    KineticMode,
    PhysicalSystem,
    PrintOptions,
    SolidSolutions,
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
from eq36.inputs.eq6 import (
    ConstantTemperature,
    ElementAmount,
    Eq6Input,
    Eq6Problem,
    ExchangerReactant,
    FixedFugacity,
    Intervals,
    PureMineral,
    Reactant,
    ReactionCoefficient,
    RunParameters,
    SpecialReactant,
    SpecificArea,
    TemperatureLinearInXi,
    Tst,
    TstMechanism,
    UseForward,
)
from eq36.outputs.pickup import RawBottomHalf
from tests.outputs.helpers import DATA_DIR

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


def corpus_bottom_half(path: str) -> RawBottomHalf:
    """
    Read the bottom half of a menu-format corpus EQ6 input file, from its marker comment to the end of the file.

    @param path The path of the file, relative to the menu-format corpus

    @return The bottom half
    """
    text = (DATA_DIR / "menu" / path).read_text()
    start = text.index("\n* Start of the bottom half of the") + 1
    return RawBottomHalf(text=text[start:], format=InputFormat.MENU)


## The main title of `eq6/cmp/crisqtz.6i`
CRISQTZ_TITLE = """\
EQ6 input file name= crisqtz.6i
Description= "Convert cristobalite to quartz at 250C"
Version level= 8.0
Revised 02/18/97    Revisor= T.J. Wolery
This is part of the EQ3/6 Test Case Library

  Convert cristobalite ("Cristobalite(alpha)") to quartz at 250C, using the
rate law models of Rimstidt and Barnes (1980). This is a kinetics problem
that extends over about 10 years of model time. The aqueous solution is
initially saturated with cristobalite (about 708 mg/L dissolved SiO2, or
322 mg/L dissolved Si). This is test problem 3 from Delany, Puigdomenech,
and Wolery (1986, p. 22-23, 38-40).

  Purpose: to test the kinetics mode of EQ6 in the case of simultaneous
dissolution and precipitation of a single component (SiO2). Results may be
compared with Figures 4 and 5 of Delany, Puigdomenech, and Wolery (1986).

  The problem beings with 1 g of cristobalite. The specific surface area is
fixed at 500 cm2/g. The total surface area thus decreases during the run.
A geometric model of the specific surface area would probably be more
realistic.

  The precipitation rate law for quartz is expressed in terms of a reversal
of the net rate form for dissolution, as the precipitation rate law code
nrk(2,nrc) is set to -1. Thus, the specified rate constant is k(+) (the
dissolution rate constant) instead of k(-) (the precipitation rate
constant).

  The option switch iopt(15) is set to 1 to indicate that this problem has
no redox aspect.

  Note that the silica polymorphs tridymite, chalcedony, and SiO2(am) have
been suppressed by means of nxmod options. These were set on the EQ3NR test
case input file cristoba.3i, which was used to initialize the present EQ6
test case.


                            References

Delany, J.M., Puigdomenech, I., and Wolery, T.J., 1986, Precipitation
  Kinetics Option for the EQ6 Geochemical Reaction Path Code: UCRL-53642,
  Lawrence Livermore National Laboratory, Livermore, California, 44 p.

Rimstidt, J.D., and Barnes, H.L., 1980, The kinetics of silica-water
  reactions: Geochimica et Cosmochimica Acta, v. 44, p. 1683-1699.
"""


def crisqtz_reactant(name: str, moles: float, rate_constant: float) -> Reactant:
    """
    Build a reactant of `eq6/cmp/crisqtz.6i`, a silica polymorph that dissolves or precipitates by a TST rate law.

    @param name          The name of the mineral
    @param moles         The moles of the mineral remaining
    @param rate_constant The dissolution rate constant in mol/cm2/s, at 250 C

    @return The reactant
    """
    return Reactant(
        name=name,
        kind=PureMineral(),
        moles_remaining=moles,
        surface_area=SpecificArea(cm2_per_g=500.0),
        forward_rate=Tst(mechanisms=(TstMechanism(rate_constant=rate_constant, reference_temperature=250.0),)),
        backward_rate=UseForward(),
    )


## `eq6/cmp/crisqtz.6i`: one kinetic problem at 250 C with two TST reactants, a maximum time, non-default `iopt(2)`,
## `iopt(15)` and `iopr(8)` choices, and its own bottom half
CRISQTZ = Eq6Input(
    problems=(
        Eq6Problem(
            title=CRISQTZ_TITLE,
            temperature=ConstantTemperature(celsius=250.0),
            reactants=(
                crisqtz_reactant("Cristobalite(alpha)", 1.664e-2, 3.6e-12),
                crisqtz_reactant("Quartz", 1e-5, 1.5e-12),
            ),
            run=RunParameters(xi_max=1.0, time_max=3.16e8, max_steps=500),
            print_intervals=Intervals(log_xi=1.0, steps=25),
            model_options=Eq6ModelOptions(kinetic_mode=KineticMode.TIME, suppress_redox=True),
            print_options=PrintOptions(fugacities=False),
            bottom_half=corpus_bottom_half("eq6/cmp/crisqtz.6i"),
        ),
    ),
)


## The main title of `eq6/cmp/heatswfl.6i`
HEATSWFL_6I_TITLE = """\
EQ6 input file name= heatswfl.6i
Description= "Heat seawater in a flowing system from 25C to 350C"
Version level= 8.0
Revised 02/18/97    Revisor= T.J. Wolery
This is part of the EQ3/6 Test Case Library

  *** NOTICE ***

    This test case may not produce the expected results, as the
  thermodynamic data of Janecky (1982) for Mg1.25SO4(OH)0.5:0.5H2O
  and Mg1.5SO4(OH) are consistent with an old version of SUPCRT.

  **************

  Heat sea water from 25C to 350C in a fluid-centered flow-through open
system. In such a system, precipitated minerals are left behind by the
flowing water and can not back-react with it later. This test case is
otherwise identical to that in the test case input file heatsw.6i.

  Precipitation of carbonate phases is prevented by means of nxmod suppress
options, following Janecky (1982). This is done on the EQ3NR test case input
file swgeo.3i, which initializes the present input file.

  Purpose: to test the ability of the code to compute the flow-through open
system mode.

  This process has been investigated experimentally in closed system by
Bischoff and Seyfried (1978) and by Janecky (1982).

  The expected major products are:

    Anhydrite (CaSO4)
    Mg1.25SO4(OH)0.5:0.5H2O
    Mg1.5SO4(OH)
    Brucite (Mg(OH)2)

  Note that unit change in the reaction progress variable corresponds to an
increase of 100C in the temperature.

  The option switch iopt(1) is set to 2 to direct the code to model a fluid-
centered flow-through open system.

  The option switch iopt(4) is set to 1 to direct the code to allow the
precipitation of solid solutions.


                            References

Bischoff, J. L., and Seyfried, W. E., 1978, Hydrothermal chemistry of
  seawater form 25 to 350C: American Journal of Science, v. 278, p. 838-860.

Janecky, D. R., 1982, Serpentinization of Peridotite within the Oceanic
  Crust: Experimental and Theoretical Investigations of Seawater-Peridotite
  Interaction at 200C and 300C, 500 bars: Ph. D. thesis, The University of
  Minnesota, Minneapolis, Minnesota, 244 p.
"""

## `eq6/cmp/heatswfl.6i`: one problem with a temperature that varies linearly with Xi, no reactants, and non-default
## `iopt` and `iopr` choices
HEATSWFL_6I = Eq6Input(
    problems=(
        Eq6Problem(
            title=HEATSWFL_6I_TITLE,
            temperature=TemperatureLinearInXi(base=25.0, derivative=100.0),
            bottom_half=corpus_bottom_half("eq6/cmp/heatswfl.6i"),
            run=RunParameters(xi_max=3.25),
            print_intervals=Intervals(xi=0.25, steps=100),
            model_options=Eq6ModelOptions(
                physical_system=PhysicalSystem.FLOW_THROUGH, solid_solutions=SolidSolutions.PERMIT
            ),
            print_options=PrintOptions(fugacities=False),
        ),
    )
)


## The main title of `eq6/cmp/j13wsf.6i`
J13WSF_6I_TITLE = """\
EQ6 input file name= j13wsf.6i
Description= "Reaction of J-13 well water with spent nuclear fuel"
Version level= 8.0
Revised 02/18/97    Revisor= T.J. Wolery
This is part of the EQ3/6 Test Case Library

  React spent nuclear fuel with J-13 well water. The O2 and CO2 fugacities
are fixed at atmospheric values using nffg options. The spent nuclear fuel
is treated as a special reactant. One "mole" is equivalent to 100 grams. The
spent fuel composition corresponds to average PWR spent fuel with burnup of
33,000 MWd/MTIHM at 1,000 years This was computed by Henry Shaw (LLNL,
1/12/89) as a correction to the data published in Table 2 of Bruton and Shaw
(1988).

  Purpose: to test the ability of the code to model reaction in a large,
complex system, whose components exhibit a variety of chemical behaviors.
Results may be roughly compared with those reported by Bruton and Shaw
(1988); changes in thermodynamic data preclude meaningful exact comparison.


                            References

Bruton, C.J., and Shaw, H.F., 1988, Geochemical simulation of reaction
  between spent fuel waste form and J-13 water at 25C and 90C: In Apted,
  M.J., and Westerman, R.E., editors, Scientific Basis for Nuclear Waste
  Management XI, Materials Research Society Symposium Proceedings, v. 112,
  Materials Research Society, Pittsburgh, Pennsylvania, p. 485-494.
"""

## `eq6/cmp/j13wsf.6i`: one problem with a special reactant, given by its composition and reaction, and two fixed
## fugacities
J13WSF_6I = Eq6Input(
    problems=(
        Eq6Problem(
            title=J13WSF_6I_TITLE,
            temperature=ConstantTemperature(celsius=25.0),
            bottom_half=corpus_bottom_half("eq6/cmp/j13wsf.6i"),
            reactants=(
                Reactant(
                    name="Spent Fuel",
                    kind=SpecialReactant(
                        molar_volume=0.0,
                        composition=(
                            ElementAmount(element="C", moles=0.0013122),
                            ElementAmount(element="Ca", moles=4.28e-09),
                            ElementAmount(element="Ni", moles=0.02094),
                            ElementAmount(element="Se", moles=2.415e-05),
                            ElementAmount(element="Tc", moles=0.000775),
                            ElementAmount(element="Sn", moles=0.0031736),
                            ElementAmount(element="I", moles=0.00015),
                            ElementAmount(element="Cs", moles=0.00114),
                            ElementAmount(element="Pb", moles=1.83e-11),
                            ElementAmount(element="Ra", moles=1.4e-09),
                            ElementAmount(element="Th", moles=3.71e-07),
                            ElementAmount(element="U", moles=0.40543),
                            ElementAmount(element="Np", moles=0.000598),
                            ElementAmount(element="Pu", moles=0.003142),
                            ElementAmount(element="Am", moles=0.0001402),
                            ElementAmount(element="O", moles=0.85186),
                        ),
                        reaction=(
                            ReactionCoefficient(species="Spent Fuel", coefficient=-1.0),
                            ReactionCoefficient(species="HCO3-", coefficient=0.0013122),
                            ReactionCoefficient(species="Ca++", coefficient=4.28e-09),
                            ReactionCoefficient(species="Ni++", coefficient=0.02094),
                            ReactionCoefficient(species="SeO3--", coefficient=2.415e-05),
                            ReactionCoefficient(species="TcO4-", coefficient=0.000775),
                            ReactionCoefficient(species="Sn++", coefficient=0.0031736),
                            ReactionCoefficient(species="I-", coefficient=0.00015),
                            ReactionCoefficient(species="Cs+", coefficient=0.00114),
                            ReactionCoefficient(species="Pb++", coefficient=1.83e-11),
                            ReactionCoefficient(species="Ra++", coefficient=1.4e-09),
                            ReactionCoefficient(species="Th++++", coefficient=3.71e-07),
                            ReactionCoefficient(species="UO2++", coefficient=0.40543),
                            ReactionCoefficient(species="Np++++", coefficient=0.000598),
                            ReactionCoefficient(species="Pu++++", coefficient=0.003142),
                            ReactionCoefficient(species="Am+++", coefficient=0.0001402),
                            ReactionCoefficient(species="H+", coefficient=-0.8733237953966),
                            ReactionCoefficient(species="H2O", coefficient=0.4360057976983),
                            ReactionCoefficient(species="O2(g)", coefficient=-0.20105742384915),
                        ),
                    ),
                    moles_remaining=1.0,
                    surface_area_factor=0.0,
                ),
            ),
            run=RunParameters(max_steps=10),
            print_intervals=Intervals(xi=0.1, steps=100),
            fixed_fugacities=(
                FixedFugacity(gas="O2(g)", moles_to_add=0.5, log_fugacity=-0.7),
                FixedFugacity(gas="CO2(g)", moles_to_add=0.5, log_fugacity=-3.5),
            ),
        ),
    )
)


## The main title of `eq6/cmp/swxrca.6i`
SWXRCA_6I_TITLE = """\
EQ6 input file name= swxrca.6i
Description= "React a Ca/Na ion exchanger with seawater"
Version level= 8.0
Revised 08/04/97    Revisor= T.J. Wolery
This is part of the EQ3/6 Test Case Library

  React a Ca/Na ion exchanger with seawater in closed system. The trace
amount of exchanger initially present and in equilibrium with the seawater
is nearly saturated with Na. The reactant exchanger is nearly saturated
with Ca.

  Purpose: to test the generic ion exchange modeling capability in the case
of an exchanger reactant.

  This problem has no actual redox aspect. The oxygen fugacity was set to
the atmospheric value in the initializing EQ3NR run, and O2(aq) and H2(aq)
are present on the data file used (com), so this provides redox poising.


                            References

None
"""

## `eq6/cmp/swxrca.6i`: one problem with a generic ion exchanger reactant
SWXRCA_6I = Eq6Input(
    problems=(
        Eq6Problem(
            title=SWXRCA_6I_TITLE,
            temperature=ConstantTemperature(celsius=25.0),
            bottom_half=corpus_bottom_half("eq6/cmp/swxrca.6i"),
            reactants=(
                Reactant(
                    name="Exchanger 1",
                    kind=ExchangerReactant(
                        model=ExchangeModel.VANSELOW,
                        sites=(
                            SiteComposition(
                                site="Site A",
                                species=(
                                    ComponentFraction(name="Na+", fraction=0.01),
                                    ComponentFraction(name="Ca++", fraction=0.99),
                                ),
                            ),
                        ),
                    ),
                    moles_remaining=1.0,
                    surface_area_factor=0.0,
                ),
            ),
            run=RunParameters(xi_max=1.1),
            print_intervals=Intervals(xi=0.1, steps=100),
            print_options=PrintOptions(fugacities=False),
        ),
    )
)
