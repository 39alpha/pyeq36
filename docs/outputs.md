# Reading Output Files

The `eq36.outputs` package parses the output files of EQ3NR and EQ6 (`.3o` and
`.6o`), in either the menu or the compact format, into Python objects.

```python
from eq36.outputs import parse_eq3, parse_eq6

speciation = parse_eq3("nacl.3o")
print(speciation.problems[0].steps[0].aqueous_properties.ionic_strength)

for step in parse_eq6("nacl.6o").problems[0].steps:
    print(step.conditions.xi, step.aqueous_properties.ionic_strength)
```

Each function takes a path to the output file, an open text file, or the lines
of the output.

## Structure

The result is an `Output`, which holds one `Problem` for each problem in the
file. Each problem holds a list of steps:

- for EQ3NR, one `Eq3Step`, with the conditions, the composition of the
  solution, its aqueous properties, the distribution of its species, and more;
- for EQ6, one `Eq6Step` for each point that EQ6 printed, with the reaction
  progress and time, the reactants, the composition and properties of the
  solution, and the solid phases.

A step that EQ3NR or EQ6 could not complete is a `ReportedError` in place of an
`Eq3Step` or `Eq6Step`, holding the error message and the line where it
appears. Fields that a file does not report, for example because of the options
it was run with, are `None`.

The models are `msgspec.Struct` classes, so a parsed output can be saved and
loaded with `msgspec`. Save outputs as MessagePack or YAML:

```python
import msgspec
from eq36.outputs import Eq6Step, Output, parse_eq6

output = parse_eq6("nacl.6o")
data = msgspec.msgpack.encode(output)
loaded = msgspec.msgpack.decode(data, type=Output[Eq6Step])
```

The loaded output holds the same values, but may not compare equal to the
original, because `nan` is never equal to itself.

`msgspec.yaml` works the same way, but needs PyYAML to be installed.

Avoid JSON. Outputs often contain infinite and undefined values (see below),
which JSON cannot represent: `msgspec.json` writes `inf`, `-inf` and `nan` as
`null`, so the values are lost and the saved output cannot be loaded back into
the models.

## Infinite and Undefined Values

EQ3NR and EQ6 print sentinel numbers in place of infinite values, which the
parsers read as infinities:

- `9999999.` is read as `inf`, for example the affinity of a reactant without
  thermodynamic data;
- `-9999999.` is read as `-inf`, for example the log Q/K and affinity of a solid
  solution end member whose log K is unknown;
- `-99999.`, the logarithm of zero, is read as `-inf`, for example the log Xi at
  the start of an EQ6 run, or the log moles of a solid phase that has none.

Some values cannot be computed at all, and are read as undefined instead. A
field too narrow for its value, which EQ3/6 fills with `*`, and a value printed
as `N/A`, are read as `nan`. The pe- that EQ3/6 prints as `-9.9999E+04` when it
is undefined is read as `None` in the pH table (`RedoxProperties`) and as `nan`
in the redox reactions (`RedoxReaction`).

## Errors

Output that cannot be parsed raises a `ParserError`, which names the file and
the line where parsing failed.

## Other Files

`read_data1` reads a data file produced by `eqpt` (`.d1`) into a `Data1`: its
elements, species, minerals, liquids, gases, solid solutions and
temperature-pressure curve. The file is read by the `libpyeq36` shared library,
which cannot open the same file from two threads at once, so read a data file
from one thread at a time.

`RawBottomHalf.from_pickup`, in `eq36.outputs.pickup`, reads the bottom halves
of EQ6 input files from an EQ3NR PICKUP file (`.3p`) or an EQ6 one (`.6p`), as
described in [Writing Input Files](inputs.md#eq6-problems).
