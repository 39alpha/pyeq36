# Running EQ3/6 from Python

The `run_eqpt`, `run_eq3nr` and `run_eq6` functions run the bundled `eqpt`,
`eq3nr` and `eq6` binaries (or your own; see
[Using Your Own Binaries](../README.md#using-your-own-binaries)):

```python
from eq36 import run_eq3nr, run_eq6, run_eqpt

run_eqpt("cmp.d0")              # writes cmp.d1, cmp.d1f, cmp.po and cmp.s
run_eq3nr("cmp.d1", "nacl.3i")  # writes nacl.3o and nacl.3p
run_eq6("cmp.d1", "nacl.6i")    # writes nacl.6o, nacl.6p and other files
```

Each binary writes its output files to the current working directory, named
after its input file.

## Results

Each function returns a result holding the `stdout` and `stderr` of the binary
as bytes, and the absolute paths of the main files it writes:

| Function    | Result       | `output_path`      | `pickup_path` |
|-------------|--------------|--------------------|---------------|
| `run_eqpt`  | `EqptResult` | data1 file (`.d1`) | (none)        |
| `run_eq3nr` | `Eq3Result`  | `.3o`              | `.3p`         |
| `run_eq6`   | `Eq6Result`  | `.6o`              | `.6p`         |

The paths can be passed straight to `read_data1`, `parse_eq3` and `parse_eq6`
in `eq36.outputs`:

```python
from eq36 import run_eq3nr
from eq36.outputs import parse_eq3

result = run_eq3nr("cmp.d1", "nacl.3i")
speciation = parse_eq3(result.output_path)
```

The paths are worked out from the name of the input file. If the binary
reports no error but its data1 or output file does not exist, the function
raises a `FileNotFoundError`. The pickup file is not checked, since the input
file can turn it off, so `pickup_path` may name a file that was never written.
With `error_check=False`, no file is checked.
The results are frozen `msgspec.Struct`s, so they can be encoded with `msgspec`,
for example as JSON.

## Working Directory

Pass `cwd` to run a binary in another directory, which is where it writes its
output files. Relative input paths are still read from the current working
directory, not from `cwd`. For example, to run EQ3NR in a temporary directory
and parse its output before the directory is removed:

```python
from tempfile import TemporaryDirectory

from eq36 import run_eq3nr
from eq36.outputs import parse_eq3

with TemporaryDirectory() as tmpdir:
    result = run_eq3nr("cmp.d1", "nacl.3i", cwd=tmpdir)  # reads ./cmp.d1 and ./nacl.3i
    speciation = parse_eq3(result.output_path)            # reads tmpdir/nacl.3o
```

The paths in the result point into `cwd`. Here they no longer exist once the
`with` block ends, so parse the files inside it.

Running each problem in its own directory also keeps runs from overwriting
each other's output files, since the files are named after the input file.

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
