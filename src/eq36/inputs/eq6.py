"""
EQ6 input problems.

So far, the parts of the top half other than the reactants: the temperature
and pressure options, the run parameters, the print and plot intervals, the
mineral subset suppressions, the fixed fugacities and the numerical parameters.
"""

from msgspec import Struct

from eq36.inputs.common import Name


class ConstantTemperature(Struct, frozen=True, kw_only=True, tag=True):
    """A constant temperature, `jtemp = 0`."""

    ## The temperature in degrees Celsius, `tempcb`
    celsius: float


class Eq6Numerics(Struct, frozen=True, kw_only=True):
    """The EQ6 numerical parameters."""

    ## The maximum order of the finite difference equations, `nordmx`; EQ6 replaces 0 with 6 and clamps it to 1..8
    max_order: int = 6
    ## The beta convergence tolerance, `tolbt`; EQ6 replaces a value <= 0 with 1e-6 (1e-8 in time mode)
    beta_tolerance: float = 0.0
    ## The del convergence tolerance, `toldl`; EQ6 replaces a value <= 0 with 1e-6 (1e-8 in time mode)
    del_tolerance: float = 0.0
    ## The maximum number of Newton-Raphson iterations, `itermx`; EQ6 replaces 0 with 200
    max_iterations: int = 0
    ## The search tolerance, `tolxsf`; EQ6 replaces 0 with 1e-6
    search_tolerance: float = 0.0
    ## The saturation tolerance, `tolsat`; EQ6 replaces 0 with 5e-4 and clamps it to 5e-5..0.05
    saturation_tolerance: float = 0.0
    ## The maximum number of phase assemblage tries, `ntrymx`; EQ6 replaces 0 with 100
    max_assemblage_tries: int = 0
    ## The zero-order step size in Xi, `dlxmx0`; EQ6 replaces 0 with a value that depends on the run, at least 1e-12
    zero_order_step: float = 0.0
    ## The maximum interval in Xi between PRS transfers, `dlxdmp`
    max_prs_interval: float = 0.0


class FixedFugacity(Struct, frozen=True, kw_only=True):
    """A gas whose fugacity is held fixed, `uffg(n)`."""

    ## The gas, `uffg(n)`
    gas: Name
    ## The moles of the gas to add, `moffg(n)`
    moles_to_add: float
    ## The log fugacity to hold the gas at, `xlkffg(n)`
    log_fugacity: float


class FluidMixingTemperature(Struct, frozen=True, kw_only=True, tag=True):
    """
    A temperature that tracks the mixing of two fluids, `jtemp = 3`.

    Fluid 2 is a special reactant mixed into fluid 1.
    """

    ## The temperature of fluid 1 in degrees Celsius, `tempcb`
    fluid1: float
    ## The temperature of fluid 2 in degrees Celsius, `ttk(2)`
    fluid2: float
    ## The mass ratio factor, `ttk(1)`; for 0, EQ6 notes that it becomes 1.0 but leaves it at 0 (Fortran Issue 4)
    mass_ratio_factor: float


class Intervals(Struct, frozen=True, kw_only=True):
    """
    The intervals between the points that EQ6 prints or plots.

    The same struct holds the print intervals (`dlxprn`, `dlxprl`, `dltprn`,
    `dltprl`, `dlhprn`, `dleprn`, `dloprn`, `dlaprn` and `ksppmx`) and the plot
    intervals (`dlxplo`, `dlxpll`, `dltplo`, `dltpll`, `dlhplo`, `dleplo`,
    `dloplo`, `dlaplo` and `ksplmx`). An interval of `None` means never.
    """

    ## The interval in Xi, `dlxprn` or `dlxplo`
    xi: float | None = None
    ## The interval in log Xi, `dlxprl` or `dlxpll`
    log_xi: float | None = None
    ## The interval in time in seconds, `dltprn` or `dltplo`
    time: float | None = None
    ## The interval in log time, `dltprl` or `dltpll`
    log_time: float | None = None
    ## The interval in pH, `dlhprn` or `dlhplo`
    ph: float | None = None
    ## The interval in Eh in volts, `dleprn` or `dleplo`
    eh: float | None = None
    ## The interval in log fO2, `dloprn` or `dloplo`
    log_fo2: float | None = None
    ## The interval in the activity of water, `dlaprn` or `dlaplo`
    aw: float | None = None
    ## The interval in steps, `ksppmx` or `ksplmx`; EQ6 replaces a value <= 0 with 100 (print) or 10000 (plot)
    steps: int


class PressureLinearInTime(Struct, frozen=True, kw_only=True, tag=True):
    """
    A pressure that varies linearly with time, `jpress = 4`.

    EQ6 follows the data file reference curve instead if the derivative is 0,
    ignoring the base value.
    """

    ## The pressure in bars at the start of the run, `pressb`
    base: float
    ## The rate of change of the pressure in bars per second, `ptk(1)`
    derivative: float


class PressureLinearInXi(Struct, frozen=True, kw_only=True, tag=True):
    """
    A pressure that varies linearly with reaction progress, `jpress = 3`.

    EQ6 follows the data file reference curve instead if the derivative is 0,
    ignoring the base value.
    """

    ## The pressure in bars at the start of the run, `pressb`
    base: float
    ## The rate of change of the pressure in bars per unit of Xi, `ptk(1)`
    derivative: float


class RunParameters(Struct, frozen=True, kw_only=True):
    """
    The parameters that start and stop an EQ6 run.

    A limit of `None` means no limit. EQ6 sets the maximum Xi or time to no
    limit if it is less than the starting value.
    """

    ## The starting value of Xi, `xistti`
    xi_start: float = 0.0
    ## The maximum value of Xi, `ximaxi`
    xi_max: float = 1.0
    ## The starting time in seconds, `tistti`
    time_start: float = 0.0
    ## The maximum time in seconds, `timmxi`
    time_max: float | None = None
    ## The minimum pH, `phmini`
    ph_min: float | None = None
    ## The maximum pH, `phmaxi`
    ph_max: float | None = None
    ## The minimum Eh in volts, `ehmini`
    eh_min: float | None = None
    ## The maximum Eh in volts, `ehmaxi`
    eh_max: float | None = None
    ## The minimum log fO2, `o2mini`
    log_fo2_min: float | None = None
    ## The maximum log fO2, `o2maxi`
    log_fo2_max: float | None = None
    ## The minimum activity of water, `awmini`
    aw_min: float | None = None
    ## The maximum activity of water, `awmaxi`
    aw_max: float | None = None
    ## The maximum number of steps, `kstpmx`; EQ6 replaces a negative value with 0
    max_steps: int = 200


class SuppressAll(Struct, frozen=True, kw_only=True, tag=True):
    """Suppress all minerals, `uxopt = All`."""


class SuppressAllWith(Struct, frozen=True, kw_only=True, tag=True):
    """Suppress the subset of minerals defined by a species, `uxopt = Allwith`."""

    ## The species that defines the subset, `uxcat`
    species: Name


class TemperatureLinearInTime(Struct, frozen=True, kw_only=True, tag=True):
    """
    A temperature that varies linearly with time, `jtemp = 2`.

    EQ6 holds the temperature constant at the base value if the derivative is 0.
    """

    ## The temperature in degrees Celsius at the start of the run, `tempcb`
    base: float
    ## The rate of change of the temperature in degrees Celsius per second, `ttk(1)`
    derivative: float


class TemperatureLinearInXi(Struct, frozen=True, kw_only=True, tag=True):
    """
    A temperature that varies linearly with reaction progress, `jtemp = 1`.

    EQ6 holds the temperature constant at the base value if the derivative is 0.
    """

    ## The temperature in degrees Celsius at the start of the run, `tempcb`
    base: float
    ## The rate of change of the temperature in degrees Celsius per unit of Xi, `ttk(1)`
    derivative: float
