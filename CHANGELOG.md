# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [v0.6.0]

### Fixed

- **Infinite values** in EQ3/6 outputs, printed as `9999999.`, `-9999999.` or
  `-99999.`, are read as `inf` or `-inf`, for example the log Xi of the first
  EQ6 step and the log moles of absent solid phases.
- **Undefined pH and pe-** are read as `nan` (or `None` for the pe- in
  `RedoxProperties`), rather than as the sentinel `-99999`.

## [v0.5.0]

### Added

- **`overall_affinity`** of `Eq6Step`, the affinity (in kcal) of the overall
  irreversible reaction from the reactant summary; zero if there are no
  reactants, and `inf` if EQ6 reports it as infinite.
- **`affinity` and `relative_rate`** of `Reactant`, read from the reactant
  summary of EQ6 outputs, along with `rate_mol_per_s`, `rate_mol_per_s_cm2` and
  `surface_area` in reaction progress/time mode.

### Changed

- **`Reactant`** requires an `affinity` and a `relative_rate`.
- **`eq36.lib.Data`** is renamed `RawData`, the raw contents of a data1 file as
  `read_raw_data1` returns them.
- **`RawBottomHalf.from_pickup`** reads PICKUP files several times faster, by
  scanning for line starts rather than splitting with regular expressions.

### Fixed

- **Writing input files** with a value that is not finite, such as `nan` or
  `inf`, raises a `ValueError` naming the value, rather than an unrelated error.

## [v0.4.0]

### Added

- **`cwd`** argument to `eqpt`, `eq3nr` and `eq6`, the directory in which to run
  the binary and write its outputs; relative input paths are still resolved
  against the current working directory.
- **`standardize_path`** in `eq36.paths`, to prepare a file path to be passed to
  a binary run in another working directory.
- **`check_filepath`** in `eq36.paths`, to check that a path exists and,
  optionally, is a directory.
- **`as_posix`** in `eq36.paths`, to separate the directories of a path with `/`
  on Windows, as the binaries expect.
- **`EqptResult`, `Eq3Result` and `Eq6Result`** in `eq36.commands`, also
  exported from `eq36`, holding the `stdout` and `stderr` of a binary and the
  absolute paths of the files it writes; the pickup path is `None` if there is
  no pickup.
- **`eq36.runners`** module, whose `eqpt`, `eq3nr` and `eq6` write the input
  file (for EQ3NR and EQ6), run the binary and parse what it writes, returning
  an `EqptOutput`, `Eq3Output` or `Eq6Output`.
- **`chain`** in `eq36.runners`, to run a sequence of EQ3NR and EQ6 problems,
  starting each EQ6 problem from the pickup file of the problem before it.
- **`eq36.async_commands`** module, with asynchronous `eqpt`, `eq3nr` and `eq6`
  that take the same arguments, and return the same results, as the commands.
- **`eq36.async_runners`** module, with asynchronous versions of the functions
  in `eq36.runners`, which parse the files the binaries write in threads.
- **Free-threaded Python** (3.14t and later) is supported and tested in CI.

### Changed

- **`eqpt`, `eq3nr` and `eq6`** return an `EqptResult`, `Eq3Result` or
  `Eq6Result` rather than a `(stdout, stderr)` tuple.
- **`eqpt`, `eq3nr` and `eq6`** raise `FileNotFoundError` if the binary does not
  write its data1 or output file, unless `error_check=False`.
- **`timeout` and `error_check`** arguments of `eqpt`, `eq3nr` and `eq6` are
  keyword-only, as is the new `cwd`.
- **`libpyeq36`** is loaded when a data1 file is first read, by the new `Lib` in
  `eq36.lib`, rather than when `eq36.lib` is imported, and a failure to load it
  raises a `RuntimeError` rather than an `ImportError`.
- **`RawBottomHalf.from_pickup`** reads EQ6 PICKUP files, and EQ3NR PICKUP files
  written with `iopt(19)` set, dropping the top halves (menu format only).
- **`get_bin` and `get_lib`** raise `NotADirectoryError` with `errno.ENOTDIR`
  and the path, rather than with a message alone.

### Fixed

- **`eqpt`, `eq3nr` and `eq6`** on Windows pass file paths to the binaries with
  `/` separators, so the binaries write their outputs to their working
  directory.
- **Reading Output Files** guide named `Data1.from_file`, removed in v0.3.0,
  rather than `read_data1`.

## [v0.3.0]

### Added

- **`check_filepath_compatibility` and `MAX_FILEPATH_BYTES`** in `eq36.paths`,
  to check that a file path can be passed to the EQ3/6 binaries.
- **`Polynomial` and `PiecewisePolynomial`** in `eq36.polynomials`: a polynomial
  on a domain, and a continuous piecewise polynomial built from them.
- **`parse_eq3` and `parse_eq6`** in the new `eq36.outputs` package, to parse
  EQ3 and EQ6 output files into an `Output` of `Eq3Step`s or `Eq6Step`s.
- **`eq36.inputs`** package, with `dumps_eq3`, `dump_eq3`, `dumps_eq6` and
  `dump_eq6` to write EQ3NR and EQ6 input files in menu format, modeled by
  `Eq3Input` in `eq36.inputs.eq3` and `Eq6Input` in `eq36.inputs.eq6`.
- **`RawBottomHalf`** in the new `eq36.outputs.pickup`, whose `from_pickup`
  reads the EQ6 bottom halves from an EQ3NR PICKUP file.
- **`InputFormat`** in the new `eq36.format`, the menu or compact format of an
  input or PICKUP file.
- **`msgspec`** runtime dependency.
- **`Data1.activity_model`**, the activity coefficient model of the data file,
  `SEDH` or `Pitzer`.
- **`Data1.strict_basis_species`, `auxiliary_basis_species` and
  `non_basis_species`**, which split the aqueous species by their role in the
  basis set, and `Data1.get_auxiliary_basis_species`.
- **`BasisType`** and `AqueousSpecies.basis`, which mark an aqueous species as
  a strict or auxiliary basis species.
- **`Species.composition`** for every species, with fractional counts for
  minerals, and `AqueousSpecies.charge` for every aqueous species.
- **`IntegralSpecies`**, the base of the species types whose compositions have
  only whole-number counts.
- **`reaction_ranges`, `reaction_species_indices`, `basis_species_indices` and
  `num_basis_species`** on `eq36.lib.Data`.
- **`EqptError`, `Eq3Error`, `Eq6Error` and `Eq36TimeoutError`**, subclasses
  of `Eq36Error`; `Eq36TimeoutError` records the `cmd` and its `timeout`.
- **`error_check`** parameter of `eq3nr` and `eq6`, as for `eqpt`.
- **`ParserError`** in `eq36.outputs`, raised with the file and line number
  when an output file cannot be parsed.
- **`Data1Error`** in `eq36.lib`, raised when a data1 file is invalid.
- **Guides** to running the binaries, writing input files and reading output
  files, in `docs/`.

### Changed

- **`eq36.curves`** renamed to `eq36.polynomials`.
- **`eq36.libpyeq36`** renamed to `eq36.lib`, and its `read_data1` to
  `read_raw_data1`.
- **`Data1.from_file`** replaced by `read_data1` in `eq36.outputs.data1`, also
  exported from `eq36.outputs`.
- **`eq36.data1`** moved to `eq36.outputs.data1`, with `Data1` also exported
  from `eq36.outputs`.
- **`typing_extensions`** minimum version raised from 4.6 to 4.12.
- **`eqpt`, `eq3nr`, `eq6` and their shims** reject filenames that the Windows
  ANSI code page cannot represent, rather than letting Windows silently
  substitute a different filename.
- **`eqpt`, `eq3nr`, `eq6` and their shims** reject file paths longer than
  `MAX_FILEPATH_BYTES` bytes, which the binaries would silently truncate.
- **`Data1`, its species and `SolidSolution`** are frozen `msgspec.Struct`s that
  hold only Python values, so they can be serialized with `msgspec`.
- **Molar masses and atomic weights** in `eq36.outputs.data1` are `float`s
  rather than `np.float64`s, as are the values its methods return.
- **`Data1.get_basis_species`** renamed to `get_strict_basis_species`.
- **`Data1.tp_curve`** is a required `PiecewisePolynomial` with one piece per
  temperature range, rather than an optional `TPCurve` built from the first
  two ranges.
- **`read_data1`** raises `Data1Error`, naming the file, if a name in the
  file is not ASCII, rather than `UnicodeDecodeError`.
- **`read_data1`** raises `Data1Error`, naming the file, if the curve, a
  species or a solid solution it constructs is invalid.
- **`Species` and `SolidSolution`** reject non-finite molar masses.
- **`SolidSolution.molar_mass`** raises `ValueError`, rather than `KeyError`, if
  the mole fractions name an unknown end member or omit one.
- **`eqpt`, `eq3nr` and `eq6`** raise `EqptError`, `Eq3Error` or `Eq6Error`,
  or `Eq36TimeoutError` on timeout, rather than `Eq36Error`.
- **`eqpt`, `eq3nr`, `eq6` and their shims** exit with a message on `stderr`,
  rather than raising an exception, if the binary cannot be run.
- **`eq36.paths`** functions raise `FileNotFoundError` or `NotADirectoryError`
  rather than `RuntimeError`.
- **`eq36.lib`** raises `ImportError`, rather than `RuntimeError`, on import if
  the library cannot be found or loaded.
- **`read_raw_data1`** raises `FileNotFoundError`, `OSError` or `Data1Error`
  rather than `RuntimeError`.
- **CI** runs the tests in parallel on fewer macOS Python versions, cancels
  superseded pull request runs and no longer runs a separate install job.
- **`just check`** passes extra arguments on to `just coverage`.

### Removed

- **`TPCurve`**, replaced by `PiecewisePolynomial`, along with its domain
  restriction and sampling.
- **`CartesianCoord`** type alias from `eq36.typing`.
- **`FloatRange`** type alias from `eq36.typing`.
- **`Data1.filename`**, the path of the parsed file.
- **`BasisSpecies`**, merged into `AqueousSpecies`, and `Data1.basis_species`,
  replaced by the `strict_basis_species` property.
- **Molar volumes** (`BasisSpecies.volume` and `eq36.lib.Data.volumes`), which
  were never read from the data1 file and so were always zero.

### Fixed

- **Non-ASCII filenames in `Eq36Error` messages** are decoded correctly on
  Windows, rather than shown as `�`.
- **`eqpt`, `eq3nr` and `eq6`** kill the binary if interrupted, rather than
  leaving it running.
- **Source distributions** exclude local build directories.

## [v0.2.0]

### Added

- **`eqpt`, `eq3nr` and `eq6`** functions to run the binaries from Python,
  returning their `stdout` and `stderr`.
- **`Eq36Error`** exception, raised when a binary reports an error, exits with a
  non-zero code or times out.
- **`RunCode`** enum of the error codes carried by `Eq36Error`.
- **`EQ36_BIN`** environment variable to use EQ3/6 binaries installed outside of
  the package.
- **`eq36.data1`** module with the `Data1` class, a structured representation of
  a data1 file, and its species and solid solution types.
- **`eq36.libpyeq36`** module, a thin `ctypes` wrapper around the new
  `libpyeq36` Fortran library, which reads data1 files.
- **`eq36.curves`** module with the `TPCurve` class, a pressure-temperature
  curve made of polynomial pieces.
- **`eq36.typing`** module of type aliases.
- **`get_lib` and `get_libpath`** in `eq36.paths` to locate bundled libraries.
- **Type information**, with a `py.typed` marker.
- **`numpy` and `typing_extensions`** runtime dependencies.
- **Doxygen documentation**, built with `just docs`, served with
  `just docs-serve` and deployed to GitHub Pages on release.
- **Code coverage** reports with `just coverage` and `just coverage-serve`.
- **Test suite** covering the full `eq36` package, including Hypothesis tests
  run with `just hypothesis`.
- **Workflow auditing** with `just audit-workflows`, and a Dependabot
  configuration.
- **Project metadata**, including license, classifiers and project URLs.
- **AI agents policy** in `AGENTS.md`, summarized in `README.md`.

### Changed

- **`eq36.paths`** functions raise `RuntimeError` rather than `Exception`.
- **`get_execpath`** checks for the `.exe` extension case-insensitively.
- **Wheels** are tagged `py3-none-<platform>`, so one wheel per platform serves
  every Python version.
- **CI** runs tests on feature branches; releases are tested, installed and
  wheel-tested before deploying. Actions are pinned to commit hashes.
- **`just check`** also runs the spellcheck and reports coverage.
- **`just spellcheck`** also checks the Markdown documents with `aspell`.
- **Ruff and Pyrefly** target Python 3.10, the minimum supported version.

### Removed

- **Windows on ARM** support, until a native ARM64 Fortran compiler is
  available. The `win_arm64` wheels contained x86-64 binaries.

## [v0.1.0]

### Added

- **EQ3/6** build and binaries.
- **`eq36`** package with the `eq36.paths` submodule to provide absolute paths
  to installed binaries.
