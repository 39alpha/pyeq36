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
after its input file, and each function returns the `stdout` and `stderr` of
the binary as bytes.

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
functions reject such paths with a `ValueError`. On Windows, they also reject
file names that the ANSI code page cannot represent, which Windows would
otherwise silently replace with a different name.
