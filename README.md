# PyEQ36

[![Deploy](https://github.com/39alpha/pyeq36/actions/workflows/deploy.yaml/badge.svg)](https://github.com/39alpha/pyeq36/actions/workflows/deploy.yaml)

This package provides both compiled binaries of EQ3/6 and a thin Python wrapper
for running those utilities, writing their input files and reading their output
files. The documentation is at <https://39alpha.github.io/pyeq36/>.

## AI Use Statement

This project uses AI agents for general quality assurance and automation,
e.g. code review, documentation, development tooling and test improvements.
Agents are strictly prohibited from modifying the logic of non-test sources,
and changes to tests should be targeted and reviewed by a human before commit.

For more information, see [`AGENTS.md`](AGENTS.md).

## Installation

```sh
$ pip install --user eq36
```
or
```sh
$ uv tool install eq36
```

## Usage

You should have the primary EQ3/6 commands on your `PATH`, i.e.

```sh
$ eqpt
 usage: eqpt <data0>
```

### Python Shims
The commands that are on you `PATH` are actually python shims in order to make
the bundled wheels self-contained. However, this introduces a small runtime
penalty (`~30ms` for the command above compared to `~500us` when executing the
binary directly). For everyday usage, this shouldn't really affect you. However,
if you cannot stand paying that penalty, you can explicitly add the path to the
binaries to your `PATH`. For example:

```bash
$ export PATH="$(python -c 'import eq36.paths; print(eq36.paths.get_bin())'):$PATH"
```

### Using Your Own Binaries
You may want to use EQ3/6 binaries other than those bundled with `pyeq36`, for
example to run a legacy version of EQ3/6 or your own fork. If you have built and
installed the binaries yourself, you can tell `pyeq36` to use them by setting
the `EQ36_BIN` environment variable to the directory containing them. For
example:

```bash
$ export EQ36_BIN="/usr/local/bin"
```

The directory must contain the `eqpt`, `eq3nr` and `eq6` binaries (with an
`.exe` suffix on Windows). Both the commands on your `PATH` and the Python
functions will then run your binaries. A leading `~` is expanded, relative
paths are resolved against the current working directory, and an empty value
is ignored.

Don't install your binaries into the same directory as the `pyeq36` commands,
e.g. `~/.local/bin` when using `pip install --user`. The two have the same
names, so one will overwrite the other.

## Python API

Besides the commands, `pyeq36` provides Python functions to run EQ3/6, to write
its input files, and to read its output files. For example, to describe a
solution, run EQ3NR on it, and read its ionic strength:

```python
from eq36 import eq3nr
from eq36.inputs import dump_eq3
from eq36.inputs.enums import ValueConstraint
from eq36.inputs.eq3 import BalanceOn, BasisConstraint, Eq3Input, Eq3Problem, LogFO2, Valued
from eq36.outputs import parse_eq3

molality = ValueConstraint.MOLALITY
solution = Eq3Problem(
    title="A 0.1 molal sodium chloride solution",
    temperature=25.0,
    electrical_balance=BalanceOn(species="Cl-"),
    redox=LogFO2(log_bars=-0.7),
    basis_species=(
        BasisConstraint(species="Na+", constraint=Valued(kind=molality, value=0.1)),
        BasisConstraint(species="Cl-", constraint=Valued(kind=molality, value=0.1)),
        BasisConstraint(species="H+", constraint=Valued(kind=ValueConstraint.PH, value=7.0)),
    ),
)

with open("nacl.3i", "w") as fp:
    dump_eq3(Eq3Input(problems=(solution,)), fp)

eq3nr("cmp.d1", "nacl.3i")
print(parse_eq3("nacl.3o").problems[0].steps[0].aqueous_properties.ionic_strength)
```

For more, see:

- [Running EQ3/6 from Python](docs/running.md): the `eqpt`, `eq3nr` and `eq6`
  functions and their errors, the runners that write input files and parse
  output files, and their asynchronous versions;
- [Writing Input Files](docs/inputs.md): EQ3NR and EQ6 problems, and starting
  EQ6 from the PICKUP file that EQ3NR writes;
- [Reading Output Files](docs/outputs.md): parsing EQ3NR and EQ6 output files
  and data files.

## Development

The EQ3/6 sources are a Git submodule, so clone with `--recurse-submodules`.
Building the package compiles them, which needs a Fortran compiler such as
`gfortran`. The development tasks are [`just`](https://just.systems/) targets
that run through [`uv`](https://docs.astral.sh/uv/); `just` lists them all. The
most common are:

```sh
$ just test    # run the test suite
$ just check   # run the linter, typechecker, spellcheck and tests
$ just docs    # build the documentation into docs/_site
```

## Licensing

This project is released under the [MIT License](LICENSE) which applies to the
Python code in this project. EQ3/6, including the bundled binaries and our
modifications, is distributed under the
[BSD 3-Clause License](https://github.com/39alpha/eq36/blob/main/LICENSE).

This package includes compiled binaries of a modified version of
[EQ3/6 v8.0a](https://www-gs.llnl.gov/energy-homeland-security/geochemistry),
a software package for geochemical modeling originally developed by Thomas
Wolery at Lawrence Livermore National Laboratory. Copyright for the original
sources is held by The Regents of the University of California, Lawrence
Livermore National Laboratory. Our version, maintained at
[`39alpha/eq36`](https://github.com/39alpha/eq36), includes bug fixes and a port
from FORTRAN 77 to Fortran 2008, though more changes are planned for the future.

## References

- Wolery, T. J., and USDOE. EQ3/6 A Software Package for Geochemical Modeling.
  Computer software. December 13, 2010.
  https://www.osti.gov//servlets/purl/1231666.
  doi:https://doi.org/10.11578/dc.20210416.44.
- Wolery, T. J. and R. L. Jarek. Software User's Manual EQ36, Version 8.0. U.S.
  Tech. Rep. 2003. Department of Energy, Office of Civilian Radioactive Waste
  Management, Office of Repository Development. 10813-UM-8.0-00.
