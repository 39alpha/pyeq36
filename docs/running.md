# Running EQ3/6 from Python

The `eqpt`, `eq3nr` and `eq6` functions run the bundled binaries (or your own;
see [Using Your Own Binaries](../README.md#using-your-own-binaries)):

```python
from eq36 import eq3nr, eq6, eqpt

eqpt("cmp.d0")              # writes cmp.d1, cmp.d1f, cmp.po and cmp.s
eq3nr("cmp.d1", "nacl.3i")  # writes nacl.3o and nacl.3p
eq6("cmp.d1", "nacl.6i")    # writes nacl.6o, nacl.6p and other files
```

Each binary writes its output files to the current working directory, named
after its input file.

## Results

Each function returns a result holding the `stdout` and `stderr` of the binary
as bytes, and the absolute paths of the main files it writes:

| Function | Result       | `output_path`      | `pickup_path`   |
|----------|--------------|--------------------|-----------------|
| `eqpt`   | `EqptResult` | data1 file (`.d1`) | (none)          |
| `eq3nr`  | `Eq3Result`  | `.3o`              | `.3p` or `None` |
| `eq6`    | `Eq6Result`  | `.6o`              | `.6p` or `None` |

The paths can be passed straight to `read_data1`, `parse_eq3` and `parse_eq6`
in `eq36.outputs`:

```python
from eq36 import eq3nr
from eq36.outputs import parse_eq3

result = eq3nr("cmp.d1", "nacl.3i")
speciation = parse_eq3(result.output_path)
```

The paths are worked out from the name of the input file. If the binary
reports no error but its data1 or output file does not exist, the function
raises a `FileNotFoundError`; with `error_check=False`, it does not. The input
file can turn off the pickup file, so its absence is never an error, and
`pickup_path` is `None` if no pickup file exists once the binary completes. A
file left by an earlier run of the same name counts as existing, so run each
problem in its own directory, or under its own name, to be sure the files are
fresh. The results are frozen `msgspec.Struct`s, so they can be encoded with
`msgspec`, for example as JSON.

## Writing, Running and Parsing in One Step

The `eq36.runners` module has its own `eqpt`, `eq3nr` and `eq6`, which wrap the
functions above; they are not exported from `eq36`, so import them from
`eq36.runners`. Its `eq3nr` and `eq6` take an input, or a single problem,
rather than an input file: they write it to `{basename}.3i` or `{basename}.6i`
in `cwd` (`problem` by default, replacing any existing file of that name), run
the binary on it, and parse its output file. Its `eqpt` reads the data1 file.
Each returns the `stdout`, `stderr` and paths of the result above, along with
the parsed files:

| Function | Returns      | `output`          | `pickup`                          |
|----------|--------------|-------------------|-----------------------------------|
| `eqpt`   | `EqptOutput` | `Data1`           | (none)                            |
| `eq3nr`  | `Eq3Output`  | `Output[Eq3Step]` | `RawBottomHalf`s, one per problem |
| `eq6`    | `Eq6Output`  | `Output[Eq6Step]` | `RawBottomHalf`s, one per problem |

For example, to solve the `solution` from the
[Python API example](../README.md#python-api) in a temporary directory:

```python
from tempfile import TemporaryDirectory

from eq36.runners import eq3nr

with TemporaryDirectory() as tmpdir:
    result = eq3nr("cmp.d1", solution, cwd=tmpdir)  # writes tmpdir/problem.3i
    print(result.output.problems[0].steps[0].aqueous_properties.ionic_strength)
    bottom_halves = result.pickup                   # from tmpdir/problem.3p
```

The bottom halves describe the system at the end of each run, so they can
start an EQ6 problem: those from `eq3nr` start from the solution, and those
from `eq6` continue from where the run left off. The pickup file that EQ6
writes is a complete input file, so only its bottom halves are kept.

`chain`, also in `eq36.runners`, does this for a sequence of problems. It runs
each problem in turn, starting each EQ6 problem after the first from the bottom
half that the problem before it wrote, and names the files of problem `n`,
counting from 1, `{basename}_{n:02d}`.
For example, to solve the `solution`, dissolve halite in it with the `reaction`
from [Writing Input Files](inputs.md#eq6-problems), then continue the reaction
(its bottom half is replaced each time):

```python
from eq36.runners import chain

eq3_result, first, second = chain("cmp.d1", solution, reaction, reaction)
# problem_01.3o, problem_02.6o and problem_03.6o
```

Each problem is made to write a pickup file, whatever its `pickup_file` option.

Pass `read_pickup=False` to `eq3nr` or `eq6` to skip reading the pickup file;
`pickup` is also `None` if the problem turns the pickup file off. These
functions parse the output file even with `error_check=False`, so a run that
writes no output raises the error from the parser (an `OSError` from `eqpt`,
or a `ParserError` from `eq3nr` and `eq6`) rather than returning.

## Working Directory

Pass `cwd` to run a binary in another directory, which is where it writes its
output files. Relative input paths are still read from the current working
directory, not from `cwd`. For example, to run EQ3NR in a temporary directory
and parse its output before the directory is removed:

```python
from tempfile import TemporaryDirectory

from eq36 import eq3nr
from eq36.outputs import parse_eq3

with TemporaryDirectory() as tmpdir:
    result = eq3nr("cmp.d1", "nacl.3i", cwd=tmpdir)  # reads ./cmp.d1 and ./nacl.3i
    speciation = parse_eq3(result.output_path)        # reads tmpdir/nacl.3o
```

The paths in the result point into `cwd`. Here they no longer exist once the
`with` block ends, so parse the files inside it.

Running each problem in its own directory also keeps runs from overwriting
each other's output files, since the files are named after the input file.

## Running Asynchronously

The `eq36.async_commands` module has asynchronous versions of `eqpt`, `eq3nr`
and `eq6`, which take the same arguments, return the same results and raise the
same errors, but await the binary rather than blocking. They are not exported
from `eq36`, so import them from `eq36.async_commands`. For example, to run
several problems at once, each in its own directory:

```python
import asyncio
from pathlib import Path

from eq36.async_commands import eq3nr


async def main():
    inputs = ["nacl.3i", "kcl.3i", "cacl2.3i"]
    for name in inputs:
        Path(name).with_suffix("").mkdir(exist_ok=True)
    return await asyncio.gather(
        *(eq3nr("cmp.d1", name, cwd=Path(name).with_suffix("")) for name in inputs)
    )


results = asyncio.run(main())
```

Running each problem in its own directory keeps the binaries from writing to
the same files. If the task awaiting a binary is stopped with `Task.cancel`,
the binary is killed.

## Errors

If a binary reports an error, or exits with a non-zero exit code, the function
raises an `EqptError`, `Eq3Error` or `Eq6Error`, each a subclass of
`Eq36Error`. The `code` of the error is a `RunCode`, or the exit code of the
binary. Pass `error_check=False` to skip the check for reported errors, for
example to read a partial output; a non-zero exit code still raises.

Pass `timeout` (in seconds) to stop a binary that runs too long. It raises an
`Eq36TimeoutError`.

## File Paths

The binaries truncate file paths longer than `MAX_FILEPATH_BYTES` bytes, so the
functions reject such paths with a `ValueError`. If `cwd` is given, relative
paths are passed to the binary as absolute paths, so a short relative path can
still be rejected if the current working directory is deeply nested. On Windows,
they also reject file names that the ANSI code page cannot represent, which
Windows would otherwise silently replace with a different name.
