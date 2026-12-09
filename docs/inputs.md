# Writing Input Files

The `eq36.inputs` package describes EQ3NR and EQ6 input files as Python objects
and writes them as text that EQ3NR and EQ6 can read.

An input file is an `Eq3Input` or an `Eq6Input`, each a stack of one or more
problems (`Eq3Problem` or `Eq6Problem`). The models follow the input files
described in the EQ3/6 manual, and each field's documentation names the Fortran
variable it sets, so the manual can be used alongside them. The models are in:

- `eq36.inputs.eq3`: `Eq3Input`, `Eq3Problem` and the EQ3NR options, such as the
  basis species constraints;
- `eq36.inputs.eq6`: `Eq6Input`, `Eq6Problem`, reactants, rate laws and the
  other EQ6 options;
- `eq36.inputs.common`: the parts shared by both, such as the ion exchange and
  alter/suppress options;
- `eq36.inputs.enums`: the option switches (`iopt`, `iopg`, `iopr`, `iodb`).

Mutually exclusive options are separate classes, so that only valid
combinations can be built. For example, the `redox` constraint of an EQ3NR
problem is one of `O2Line`, `Pe`, `Eh`, `LogFO2` or `Couple`, and the rate law
of an EQ6 reactant is one of `Relative`, `Tst`, `Linear` and a few others. Most
settings have defaults, which are the default choices of EQ3NR and EQ6 or the
values most commonly used.

The models are immutable, so a variant of a problem is made with
`msgspec.structs.replace`.

## Writing a File

`dumps_eq3` and `dumps_eq6` return the text of an input file, and `dump_eq3` and
`dump_eq6` write it to a text file object:

```python
from eq36.inputs import dump_eq3, dumps_eq3
from eq36.inputs.enums import ValueConstraint
from eq36.inputs.eq3 import BalanceOn, BasisConstraint, Eq3Input, Eq3Problem, LogFO2, Valued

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
```

Only the menu ("D") format is supported so far; the compact ("W") format will
follow. The file is written in full or not at all. On Windows, open the file
with `newline=""` to write the text exactly, rather than with carriage returns.

Title lines are written as they are given, so keep them to 78 characters.

## EQ6 Problems

An EQ6 problem has two halves. The top half, which `Eq6Problem` describes, sets
up the run: the temperature and pressure, the reactants, the run parameters and
the options. The bottom half describes the starting system. EQ3NR writes it to
its PICKUP file (`.3p`), and EQ6 writes the system at the end of its run to its
own (`.6p`). `RawBottomHalf.from_pickup` reads the bottom halves back from
either, one per problem, to be written unchanged:

```python
from eq36.inputs import dump_eq6
from eq36.inputs.eq6 import ConstantTemperature, Eq6Input, Eq6Problem, PureMineral, Reactant, RunParameters
from eq36.outputs.pickup import RawBottomHalf

(bottom_half,) = RawBottomHalf.from_pickup("nacl.3p")
reaction = Eq6Problem(
    title="Dissolve halite in the sodium chloride solution",
    temperature=ConstantTemperature(celsius=25.0),
    reactants=(Reactant(name="Halite", kind=PureMineral(), moles_remaining=1.0),),
    run=RunParameters(xi_max=1.0),
    bottom_half=bottom_half,
)

with open("nacl.6i", "w") as fp:
    dump_eq6(Eq6Input(problems=(reaction,)), fp)
```

An EQ3NR PICKUP file holds bottom halves alone, unless `iopt(19)` is greater
than 0, when it is a complete EQ6 input file; an EQ6 PICKUP file is always a
complete EQ6 input file. `from_pickup` drops the top halves of a complete input
file, but only in menu format; compact complete input files are rejected with a
`ParserError`. A bottom half must be in the format the EQ6 input file is
written in; writing a compact bottom half in menu format raises a `ValueError`.

## Saving Problems

The models are `msgspec.Struct` classes, so a problem can be saved and loaded
with `msgspec`, for example as JSON:

```python
import msgspec

text = msgspec.json.encode(solution)
assert msgspec.json.decode(text, type=Eq3Problem) == solution
```
