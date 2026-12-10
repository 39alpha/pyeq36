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

The models are `msgspec.Struct` classes, so a parsed output can be saved with
`msgspec`, for example as JSON.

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
