# ruff: noqa: PLR0915
"""
Provide a thin wrapper around libpyeq36.

The shared library is located with `eq36.paths.get_libpath` and loaded when
it is first used, rather than when this module is imported. The Fortran
subroutines are called through `ctypes` using their gfortran-mangled module
symbol names.

If the library cannot be found or loaded, or lacks one of the subroutines,
using it raises a `RuntimeError` caused by the original error.
"""

from __future__ import annotations

import errno
import os
import sys
from ctypes import CDLL, POINTER, byref, c_bool, c_char_p, c_double, c_int, c_size_t, create_string_buffer
from dataclasses import dataclass
from functools import cached_property
from typing import TYPE_CHECKING

import numpy as np

from eq36.paths import get_libpath

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

    from eq36.typing import Array1D, Array2D


class Lib:
    """
    The `libpyeq36` shared library, loaded when it is first used.

    The library and each subroutine are loaded the first time they are
    accessed, and kept for later use. A failure to load is not kept, so the
    next access tries again.
    """

    def load_symbol(self, name: str, argtypes: Sequence[type], restype: type | None) -> Callable[..., None]:
        """
        Look up a subroutine in the library and set its argument and return types.

        The library is loaded first, if it has not been already.

        @param name     The (mangled) symbol name of the subroutine
        @param argtypes The `ctypes` types of the subroutine's arguments
        @param restype  The `ctypes` type of the subroutine's return value, or
                        `None` for a subroutine

        @return The subroutine, with `argtypes` and `restype` set

        @throws RuntimeError if the library cannot be loaded (see `handle`)
        @throws RuntimeError if the library has no symbol `name`, for example
                because it was built with different name mangling, caused by
                the `AttributeError` from the lookup
        """
        try:
            symbol = self.handle[name]
        except AttributeError as err:
            msg = f"libpyeq36 has no symbol {name!r}"
            raise RuntimeError(msg) from err

        symbol.argtypes = argtypes
        symbol.restype = restype

        return symbol

    @cached_property
    def handle(self) -> CDLL:
        """
        The loaded library, located with `eq36.paths.get_libpath`.

        @return The loaded library

        @throws RuntimeError if the library cannot be found, caused by the
                `FileNotFoundError` or `NotADirectoryError` from `get_libpath`
        @throws RuntimeError if the library cannot be loaded, for example
                because a dependency such as `libgfortran` is missing, caused
                by the `OSError` from `CDLL`
        """
        try:
            return CDLL(str(get_libpath("pyeq36")))
        except OSError as err:
            msg = "could not load libpyeq36"
            raise RuntimeError(msg) from err

    @cached_property
    def open_data1(self) -> Callable[..., None]:
        """
        The `openin` subroutine, which opens a data1 file and returns its logical unit.

        @return The subroutine

        @throws RuntimeError if it cannot be loaded (see `load_symbol`)
        """
        return self.load_symbol(
            name="__pyeq36_data1_MOD_openin",
            argtypes=[c_char_p, POINTER(c_int), POINTER(c_int), c_size_t],
            restype=None,
        )

    @cached_property
    def close_data1(self) -> Callable[..., None]:
        """
        The `closein` subroutine, which closes a logical unit.

        @return The subroutine

        @throws RuntimeError if it cannot be loaded (see `load_symbol`)
        """
        return self.load_symbol(
            name="__pyeq36_data1_MOD_closein",
            argtypes=[POINTER(c_int)],
            restype=None,
        )

    @cached_property
    def read_header(self) -> Callable[..., None]:
        """
        The `indath` subroutine, which reads the header (array allocation sizes) of a data1 file.

        @return The subroutine

        @throws RuntimeError if it cannot be loaded (see `load_symbol`)
        """
        return self.load_symbol(
            name="__pyeq36_data1_MOD_indath",
            argtypes=[
                POINTER(c_int),  # data1,
                POINTER(c_int),  # ikta_asv,
                POINTER(c_int),  # ipbt_asv,
                POINTER(c_int),  # ipch_asv,
                POINTER(c_int),  # ipcv_asv,
                POINTER(c_int),  # jpfc_asv,
                POINTER(c_int),  # napa_asv,
                POINTER(c_int),  # narx_asv,
                POINTER(c_int),  # nata_asv,
                POINTER(c_int),  # nbta_asv,
                POINTER(c_int),  # ncta_asv,
                POINTER(c_int),  # ngta_asv,
                POINTER(c_int),  # nlta_asv,
                POINTER(c_int),  # nmta_asv,
                POINTER(c_int),  # npta_asv,
                POINTER(c_int),  # nmuta_asv,
                POINTER(c_int),  # nslta_asv,
                POINTER(c_int),  # nsta_asv,
                POINTER(c_int),  # ntid_asv,
                POINTER(c_int),  # ntpr_asv,
                POINTER(c_int),  # nxta_asv,
                c_char_p,  # udakey,
                POINTER(c_int),  # errno,
            ],
            restype=None,
        )

    @cached_property
    def read_body(self) -> Callable[..., None]:
        """
        The `indata` subroutine, which reads the body of a data1 file.

        @return The subroutine

        @throws RuntimeError if it cannot be loaded (see `load_symbol`)
        """
        return self.load_symbol(
            name="__pyeq36_data1_MOD_indata",
            argtypes=[
                POINTER(c_int),  # byref(data1),
                POINTER(c_double),  # aadh.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # aadhh.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # aadhv.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # aaphi.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # abdh.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # abdhh.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # abdhv.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # abdot.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # abdoth.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # abdotv.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # adadhh.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # adadhv.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # adbdhh.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # adbdhv.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # adbdth.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # adbdtv.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # adhfe.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # adhfsa.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # advfe.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # advfsa.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # amua.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # aprehw.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # apresg.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # apxa.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # aslma.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # atwta.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # axhfe.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # axhfsa.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # axlke.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # axlksa.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # axvfe.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # axvfsa.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # azeroa.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # bpxa.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # cco2.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # cdrsa.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # cessa.ctypes.data_as(POINTER(c_double))
                POINTER(c_int),  # byref(iapxa_asv)
                POINTER(c_int),  # iapxta.ctypes.data_as(POINTER(c_int))
                POINTER(c_int),  # byref(iaqsla)
                POINTER(c_int),  # byref(ibpxa_asv)
                POINTER(c_int),  # ibpxta.ctypes.data_as(POINTER(c_int))
                POINTER(c_int),  # byref(ielam)
                POINTER(c_int),  # byref(igas)
                POINTER(c_int),  # byref(ikta_asv)
                POINTER(c_int),  # insgfa.ctypes.data_as(POINTER(c_int))
                POINTER(c_int),  # byref(ipbt_asv)
                POINTER(c_int),  # byref(ipch)
                POINTER(c_int),  # byref(ipch_asv)
                POINTER(c_int),  # byref(ipcv)
                POINTER(c_int),  # byref(ipcv_asv)
                POINTER(c_int),  # byref(ixrn1a)
                POINTER(c_int),  # byref(ixrn2a)
                POINTER(c_int),  # byref(jpdblo)
                POINTER(c_int),  # byref(jpfc_asv)
                POINTER(c_int),  # byref(jptffl)
                POINTER(c_int),  # jsola.ctypes.data_as(POINTER(c_int))
                POINTER(c_double),  # mwtspa.ctypes.data_as(POINTER(c_double))
                POINTER(c_int),  # nalpaa.ctypes.data_as(POINTER(c_int))
                POINTER(c_int),  # byref(napa_asv)
                POINTER(c_int),  # byref(napta)
                POINTER(c_int),  # byref(narn1a)
                POINTER(c_int),  # byref(narn2a)
                POINTER(c_int),  # byref(narx_asv)
                POINTER(c_int),  # narxt.ctypes.data_as(POINTER(c_int))
                POINTER(c_int),  # byref(nata)
                POINTER(c_int),  # byref(nata_asv)
                POINTER(c_int),  # nbaspa.ctypes.data_as(POINTER(c_int))
                POINTER(c_int),  # byref(nbta)
                POINTER(c_int),  # byref(nbta_asv)
                POINTER(c_int),  # byref(nbtafd)
                POINTER(c_int),  # byref(nbta1_asv)
                POINTER(c_int),  # ncmpra.ctypes.data_as(POINTER(c_int))
                POINTER(c_int),  # byref(ncta)
                POINTER(c_int),  # byref(ncta_asv)
                POINTER(c_int),  # ndrsa.ctypes.data_as(POINTER(c_int))
                POINTER(c_int),  # byref(ndrsa_asv)
                POINTER(c_int),  # ndrsra.ctypes.data_as(POINTER(c_int))
                POINTER(c_int),  # nessa.ctypes.data_as(POINTER(c_int))
                POINTER(c_int),  # byref(nessa_asv)
                POINTER(c_int),  # nessra.ctypes.data_as(POINTER(c_int))
                POINTER(c_int),  # byref(ngrn1a)
                POINTER(c_int),  # byref(ngrn2a)
                POINTER(c_int),  # byref(ngta)
                POINTER(c_int),  # byref(nlrn1a)
                POINTER(c_int),  # byref(nlrn2a)
                POINTER(c_int),  # byref(nlta)
                POINTER(c_int),  # byref(nmrn1a)
                POINTER(c_int),  # byref(nmrn2a)
                POINTER(c_int),  # byref(nmta)
                POINTER(c_int),  # byref(nmuta)
                POINTER(c_int),  # byref(nmuta_asv)
                POINTER(c_int),  # nmuxa.ctypes.data_as(POINTER(c_int))
                POINTER(c_int),  # byref(npta)
                POINTER(c_int),  # byref(npta_asv)
                POINTER(c_int),  # byref(nslta)
                POINTER(c_int),  # byref(nslta_asv)
                POINTER(c_int),  # nslxa.ctypes.data_as(POINTER(c_int))
                POINTER(c_int),  # byref(nsta)
                POINTER(c_int),  # byref(nsta_asv)
                POINTER(c_int),  # byref(ntid_asv)
                POINTER(c_int),  # byref(ntitld)
                POINTER(c_int),  # byref(ntpr_asv)
                POINTER(c_int),  # byref(ntprt)
                POINTER(c_int),  # byref(nxrn1a)
                POINTER(c_int),  # byref(nxrn2a)
                POINTER(c_int),  # byref(nxta)
                POINTER(c_int),  # byref(nxta_asv)
                POINTER(c_bool),  # qclnsa.ctypes.data_as(POINTER(c_bool))
                POINTER(c_double),  # palpaa.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # byref(tdamax)
                POINTER(c_double),  # byref(tdamin)
                POINTER(c_double),  # tempcu.ctypes.data_as(POINTER(c_double))
                POINTER(c_char_p),  # ubasp.ctypes.data_as(POINTER(c_char_p))
                c_char_p,  # udakey
                c_char_p,  # udatfi
                POINTER(c_char_p),  # uelema.ctypes.data_as(POINTER(c_char_p))
                POINTER(c_char_p),  # uspeca.ctypes.data_as(POINTER(c_char_p))
                POINTER(c_char_p),  # uphasa.ctypes.data_as(POINTER(c_char_p))
                POINTER(c_char_p),  # uptypa.ctypes.data_as(POINTER(c_char_p))
                POINTER(c_char_p),  # utitld.ctypes.data_as(POINTER(c_char_p))
                POINTER(c_double),  # vosp0a.ctypes.data_as(POINTER(c_double))
                POINTER(c_double),  # zchara.ctypes.data_as(POINTER(c_double))
                POINTER(c_int),  # byref(errno)
            ],
            restype=None,
        )


## The `libpyeq36` shared library, loaded when a data1 file is first read
_libeq36 = Lib()


class Data1Error(ValueError):
    """
    An error indicating that the contents of a data1 file are invalid.

    It is a `ValueError`: the file exists and can be opened, but is not a
    valid data1 file.
    """


@dataclass
class Data:
    """
    Provide a loosely structured datatype representing the contents of a data1 file.

    This holds a subset of the arrays read by `indata`, largely unprocessed.
    Arrays are sized by the allocation sizes read from the header rather than
    by the number of entries actually read, so they may have trailing
    zero/blank entries. Index fields are 1-based, as in Fortran.

    @todo Rename this to something more descriptive.
    """

    ## The activity coefficient model keystring, blank-padded to 8 bytes (`udakey`), such as
    ## `b"SEDH    "` or `b"Pitzer  "`
    activity_model: bytes
    ## The nominal minimum temperature (Celsius) of the data file (`tdamin`)
    min_temperature: np.float64
    ## The maximum temperature (Celsius) of each temperature range (`tempcu`)
    max_temperature_range: Array1D[np.float64]
    ## The polynomial coefficients for the standard grid pressure (bars) as a
    ## function of temperature, one column per temperature range (`apresg`)
    pressure_coefficients: Array2D[np.float64]
    ## The chemical element names as 8-byte strings (`uelema`)
    element_names: Array1D[np.bytes_]
    ## The atomic weights of the elements (`atwta`)
    atomic_weights: Array1D[np.float64]
    ## The species names as 48-byte strings; the first 24 bytes are the species
    ## name and the last 24 are the name of its phase (`uspeca`)
    species_names: Array1D[np.bytes_]
    ## The molecular weights of the species (`mwtspa`)
    species_molar_weights: Array1D[np.float64]
    ## The flattened reaction coefficients of all species (`cdrsa`)
    reaction_coefficients: Array1D[np.float64]
    ## The electrical charges of the species (`zchara`)
    charges: Array1D[np.float64]
    ## The 1-based start and end indices into `composition_element_indices`
    ## and `composition_counts` for each species' elemental composition
    ## (`nessra`)
    composition_ranges: Array2D[np.int32]
    ## The 1-based element indices of the species' compositions (`nessa`)
    composition_element_indices: Array1D[np.int32]
    ## The element counts of the species' compositions (`cessa`)
    composition_counts: Array1D[np.float64]
    ## The 1-based start and end indices into `reaction_coefficients` and
    ## `reaction_species_indices` for each species' reaction (`ndrsra`)
    reaction_ranges: Array2D[np.int32]
    ## The 1-based species index of each reaction coefficient; 0 for the null
    ## species of a strict basis species (`ndrsa`)
    reaction_species_indices: Array1D[np.int32]
    ## The 1-based species index of each basis species, strict and auxiliary; 0
    ## if its name matched no species (`nbaspa`)
    basis_species_indices: Array1D[np.int32]
    ## The number of basis species, strict and auxiliary, which is the number of
    ## valid entries in `basis_species_indices` (`nbta`)
    num_basis_species: np.int32
    ## The 1-based index of the first aqueous species (`narn1a`)
    first_aqueous_index: np.int32
    ## The 1-based index of the last aqueous species (`narn2a`)
    last_aqueous_index: np.int32
    ## The 1-based index of the first pure mineral (`nmrn1a`)
    first_mineral_index: np.int32
    ## The 1-based index of the last pure mineral (`nmrn2a`)
    last_mineral_index: np.int32
    ## The 1-based index of the first pure liquid (`nlrn1a`)
    first_liquid_index: np.int32
    ## The 1-based index of the last pure liquid (`nlrn2a`)
    last_liquid_index: np.int32
    ## The 1-based index of the first gas species (`ngrn1a`)
    first_gas_index: np.int32
    ## The 1-based index of the last gas species (`ngrn2a`)
    last_gas_index: np.int32
    ## The 1-based index of the first solid-solution end member (`nxrn1a`)
    first_solid_solution_index: np.int32
    ## The 1-based index of the last solid-solution end member (`nxrn2a`)
    last_solid_solution_index: np.int32


def read_raw_data1(filename: str | Path) -> Data:
    """
    Read a data1 file.

    The file is opened with `openin`, its header is read with `indath` to
    determine the array allocation sizes, the arrays are allocated
    (Fortran-ordered) and the body is read with `indata`. Once the file has
    been opened, it is closed after reading, whether or not an error occurred.
    Most of the data read is discarded; only the subset described by `Data` is
    returned.

    @param filename The path to the data1 file

    @return The parsed data

    @throws UnicodeEncodeError if the filename cannot be encoded
    @throws RuntimeError if the library cannot be loaded, or lacks one of the
            subroutines (see `Lib`)
    @throws FileNotFoundError if the file does not exist
    @throws OSError    if the file exists but cannot be opened, with
            `errno.EIO`
    @throws Data1Error if the header cannot be read, i.e. the file is not a
            data1 file
    @throws Data1Error if errors are encountered while reading the body
    @throws ctypes.ArgumentError if a native subroutine is called with an
            invalid argument, which indicates a bug in this module

    @note Different files can be read from several threads at once, but the
          same file cannot: Fortran cannot open a file that is already open
          on another unit, so a read of a file that another thread is reading
          raises an `OSError` with `errno.EIO`, as though the file could not be
          opened.

    @todo This function is long enough to need `noqa: PLR0915`; consider
          splitting allocation and the `indata` call into helpers.
    """
    fname = str(filename).encode("mbcs") if sys.platform.startswith("win") else os.fsencode(filename)
    data1 = c_int(0)
    errnum = c_int(0)

    _libeq36.open_data1(fname, byref(data1), byref(errnum), len(fname))

    if errnum.value != 0:
        msg = "failed to open data1 file"
        if errnum.value == 404:  # noqa: PLR2004
            raise FileNotFoundError(errno.ENOENT, msg, os.fspath(filename))
        raise OSError(errno.EIO, msg, os.fspath(filename))

    try:
        ikta_asv = c_int(-1)
        ipbt_asv = c_int(-1)
        ipch_asv = c_int(-1)
        ipcv_asv = c_int(-1)
        jpfc_asv = c_int(-1)
        napa_asv = c_int(-1)
        narx_asv = c_int(-1)
        nata_asv = c_int(-1)
        nbta_asv = c_int(-1)
        ncta_asv = c_int(-1)
        ngta_asv = c_int(-1)
        nlta_asv = c_int(-1)
        nmta_asv = c_int(-1)
        npta_asv = c_int(-1)
        nmuta_asv = c_int(-1)
        nslta_asv = c_int(-1)
        nsta_asv = c_int(-1)
        ntid_asv = c_int(-1)
        ntpr_asv = c_int(-1)
        nxta_asv = c_int(-1)
        udakey = create_string_buffer(8)

        tdamin = c_double(0.0)
        tdamax = c_double(0.0)
        nxta = c_int(-1)
        nxrn2a = c_int(-1)
        nxrn1a = c_int(-1)
        ntprt = c_int(-1)
        ntitld = c_int(-1)
        nsta = c_int(-1)
        nslta = c_int(-1)
        npta = c_int(-1)
        nmuta = c_int(-1)
        nmta = c_int(-1)
        nmrn1a = c_int(-1)
        nmrn2a = c_int(-1)
        nlta = c_int(-1)
        nlrn1a = c_int(-1)
        nlrn2a = c_int(-1)
        ngta = c_int(-1)
        ngrn1a = c_int(-1)
        ngrn2a = c_int(-1)
        ncta = c_int(-1)
        nbta = c_int(-1)
        nata = c_int(-1)
        narn1a = c_int(-1)
        narn2a = c_int(-1)
        napta = c_int(-1)
        jpdblo = c_int(-1)
        jptffl = c_int(-1)
        ixrn2a = c_int(-1)
        ixrn1a = c_int(-1)
        ipcv = c_int(-1)
        ipch = c_int(-1)
        igas = c_int(-1)
        ielam = c_int(-1)
        iaqsla = c_int(-1)
        udatfi = create_string_buffer(8)

        _libeq36.read_header(
            data1,
            byref(ikta_asv),
            byref(ipbt_asv),
            byref(ipch_asv),
            byref(ipcv_asv),
            byref(jpfc_asv),
            byref(napa_asv),
            byref(narx_asv),
            byref(nata_asv),
            byref(nbta_asv),
            byref(ncta_asv),
            byref(ngta_asv),
            byref(nlta_asv),
            byref(nmta_asv),
            byref(npta_asv),
            byref(nmuta_asv),
            byref(nslta_asv),
            byref(nsta_asv),
            byref(ntid_asv),
            byref(ntpr_asv),
            byref(nxta_asv),
            udakey,
            byref(errnum),
        )

        if errnum.value != 0:
            msg = f"not a data1 file: {os.fspath(filename)}"
            raise Data1Error(msg)

        # These are hardcoded values taken from EQ3/6
        iapxa_asv = c_int(30)
        ibpxa_asv = c_int(10)

        nbtafd = c_int(nbta_asv.value)

        nbta1_asv = c_int(nbta_asv.value + 1)
        ndrsa_asv = c_int(7 * nsta_asv.value)
        nessa_asv = c_int(5 * nsta_asv.value)

        iapxta = np.zeros(nxta_asv.value, dtype=np.int32, order="F")
        ibpxta = np.zeros(nxta_asv.value, dtype=np.int32, order="F")
        jsola = np.zeros(nxta_asv.value, dtype=np.int32, order="F")
        narxt = np.zeros(ntpr_asv.value, dtype=np.int32, order="F")
        nbaspa = np.zeros(nbta_asv.value, dtype=np.int32, order="F")
        ndrsa = np.zeros(ndrsa_asv.value, dtype=np.int32, order="F")
        nessa = np.zeros(nessa_asv.value, dtype=np.int32, order="F")
        ncmpra = np.zeros((2, npta_asv.value), dtype=np.int32, order="F")
        ndrsra = np.zeros((2, nsta_asv.value), dtype=np.int32, order="F")
        nessra = np.zeros((2, nsta_asv.value), dtype=np.int32, order="F")
        qclnsa = np.zeros(nsta_asv.value, dtype=c_int, order="F")
        utitld = np.zeros(ntid_asv.value, dtype="S80", order="F")
        uspeca = np.zeros(nsta_asv.value, dtype="S48", order="F")
        uphasa = np.zeros(npta_asv.value, dtype="S24", order="F")
        uptypa = np.zeros(npta_asv.value, dtype="S24", order="F")
        uelema = np.zeros(ncta_asv.value, dtype="S8", order="F")
        ubasp = np.zeros(nbta_asv.value, dtype="S48", order="F")
        tempcu = np.zeros(ntpr_asv.value, dtype=np.float64, order="F")
        aprehw = np.zeros((narx_asv.value, ntpr_asv.value), dtype=np.float64, order="F")
        apresg = np.zeros((narx_asv.value, ntpr_asv.value), dtype=np.float64, order="F")
        axhfe = np.zeros((narx_asv.value, ntpr_asv.value), dtype=np.float64, order="F")
        axlke = np.zeros((narx_asv.value, ntpr_asv.value), dtype=np.float64, order="F")
        axvfe = np.zeros((narx_asv.value, ntpr_asv.value), dtype=np.float64, order="F")
        aadh = np.zeros((narx_asv.value, ntpr_asv.value), dtype=np.float64, order="F")
        aadhh = np.zeros((narx_asv.value, ntpr_asv.value), dtype=np.float64, order="F")
        aadhv = np.zeros((narx_asv.value, ntpr_asv.value), dtype=np.float64, order="F")
        aaphi = np.zeros((narx_asv.value, ntpr_asv.value), dtype=np.float64, order="F")
        abdh = np.zeros((narx_asv.value, ntpr_asv.value), dtype=np.float64, order="F")
        abdhh = np.zeros((narx_asv.value, ntpr_asv.value), dtype=np.float64, order="F")
        abdhv = np.zeros((narx_asv.value, ntpr_asv.value), dtype=np.float64, order="F")
        abdot = np.zeros((narx_asv.value, ntpr_asv.value), dtype=np.float64, order="F")
        abdoth = np.zeros((narx_asv.value, ntpr_asv.value), dtype=np.float64, order="F")
        abdotv = np.zeros((narx_asv.value, ntpr_asv.value), dtype=np.float64, order="F")
        adadhh = np.zeros((narx_asv.value, ntpr_asv.value, ipch_asv.value), dtype=np.float64, order="F")
        adadhv = np.zeros((narx_asv.value, ntpr_asv.value, ipcv_asv.value), dtype=np.float64, order="F")
        adbdhh = np.zeros((narx_asv.value, ntpr_asv.value, ipch_asv.value), dtype=np.float64, order="F")
        adbdhv = np.zeros((narx_asv.value, ntpr_asv.value, ipcv_asv.value), dtype=np.float64, order="F")
        adbdth = np.zeros((narx_asv.value, ntpr_asv.value, ipch_asv.value), dtype=np.float64, order="F")
        adbdtv = np.zeros((narx_asv.value, ntpr_asv.value, ipcv_asv.value), dtype=np.float64, order="F")
        adhfe = np.zeros((narx_asv.value, ntpr_asv.value, ipch_asv.value), dtype=np.float64, order="F")
        advfe = np.zeros((narx_asv.value, ntpr_asv.value, ipcv_asv.value), dtype=np.float64, order="F")
        axhfsa = np.zeros((narx_asv.value, ntpr_asv.value, nsta_asv.value), dtype=np.float64, order="F")
        axlksa = np.zeros(
            (narx_asv.value, ntpr_asv.value, nsta_asv.value),
            dtype=np.float64,
            order="F",
        )
        axvfsa = np.zeros(
            (narx_asv.value, ntpr_asv.value, nsta_asv.value),
            dtype=np.float64,
            order="F",
        )
        adhfsa = np.zeros((narx_asv.value, ntpr_asv.value, ipch_asv.value, nsta_asv.value), dtype=np.float64, order="F")
        advfsa = np.zeros((narx_asv.value, ntpr_asv.value, ipcv_asv.value, nsta_asv.value), dtype=np.float64, order="F")
        atwta = np.zeros(ncta_asv.value, dtype=np.float64, order="F")
        cdrsa = np.zeros(ndrsa_asv.value, dtype=np.float64, order="F")
        cessa = np.zeros(nessa_asv.value, dtype=np.float64, order="F")
        mwtspa = np.zeros(nsta_asv.value, dtype=np.float64, order="F")
        vosp0a = np.zeros(nsta_asv.value, dtype=np.float64, order="F")
        zchara = np.zeros(nsta_asv.value, dtype=np.float64, order="F")
        apxa = np.zeros((iapxa_asv.value, nxta_asv.value), dtype=np.float64, order="F")
        bpxa = np.zeros((ibpxa_asv.value, nxta_asv.value), dtype=np.float64, order="F")
        azeroa = np.zeros(nata_asv.value, dtype=np.float64, order="F")
        insgfa = np.zeros(nata_asv.value, dtype=np.int32, order="F")
        nalpaa = np.zeros(nslta_asv.value, dtype=np.int32, order="F")
        nmuxa = np.zeros((3, nmuta_asv.value), dtype=np.int32, order="F")
        nslxa = np.zeros((2, nslta_asv.value), dtype=np.int32, order="F")
        amua = np.zeros((jpfc_asv.value, nmuta_asv.value), dtype=np.float64, order="F")
        aslma = np.zeros((jpfc_asv.value, ipbt_asv.value + 1, nslta_asv.value), dtype=np.float64, order="F")
        palpaa = np.zeros((ipbt_asv.value, napa_asv.value), dtype=np.float64, order="F")
        cco2 = np.zeros(5, dtype=np.float64, order="F")

        _libeq36.read_body(
            byref(data1),
            aadh.ctypes.data_as(POINTER(c_double)),
            aadhh.ctypes.data_as(POINTER(c_double)),
            aadhv.ctypes.data_as(POINTER(c_double)),
            aaphi.ctypes.data_as(POINTER(c_double)),
            abdh.ctypes.data_as(POINTER(c_double)),
            abdhh.ctypes.data_as(POINTER(c_double)),
            abdhv.ctypes.data_as(POINTER(c_double)),
            abdot.ctypes.data_as(POINTER(c_double)),
            abdoth.ctypes.data_as(POINTER(c_double)),
            abdotv.ctypes.data_as(POINTER(c_double)),
            adadhh.ctypes.data_as(POINTER(c_double)),
            adadhv.ctypes.data_as(POINTER(c_double)),
            adbdhh.ctypes.data_as(POINTER(c_double)),
            adbdhv.ctypes.data_as(POINTER(c_double)),
            adbdth.ctypes.data_as(POINTER(c_double)),
            adbdtv.ctypes.data_as(POINTER(c_double)),
            adhfe.ctypes.data_as(POINTER(c_double)),
            adhfsa.ctypes.data_as(POINTER(c_double)),
            advfe.ctypes.data_as(POINTER(c_double)),
            advfsa.ctypes.data_as(POINTER(c_double)),
            amua.ctypes.data_as(POINTER(c_double)),
            aprehw.ctypes.data_as(POINTER(c_double)),
            apresg.ctypes.data_as(POINTER(c_double)),
            apxa.ctypes.data_as(POINTER(c_double)),
            aslma.ctypes.data_as(POINTER(c_double)),
            atwta.ctypes.data_as(POINTER(c_double)),
            axhfe.ctypes.data_as(POINTER(c_double)),
            axhfsa.ctypes.data_as(POINTER(c_double)),
            axlke.ctypes.data_as(POINTER(c_double)),
            axlksa.ctypes.data_as(POINTER(c_double)),
            axvfe.ctypes.data_as(POINTER(c_double)),
            axvfsa.ctypes.data_as(POINTER(c_double)),
            azeroa.ctypes.data_as(POINTER(c_double)),
            bpxa.ctypes.data_as(POINTER(c_double)),
            cco2.ctypes.data_as(POINTER(c_double)),
            cdrsa.ctypes.data_as(POINTER(c_double)),
            cessa.ctypes.data_as(POINTER(c_double)),
            byref(iapxa_asv),
            iapxta.ctypes.data_as(POINTER(c_int)),
            byref(iaqsla),
            byref(ibpxa_asv),
            ibpxta.ctypes.data_as(POINTER(c_int)),
            byref(ielam),
            byref(igas),
            byref(ikta_asv),
            insgfa.ctypes.data_as(POINTER(c_int)),
            byref(ipbt_asv),
            byref(ipch),
            byref(ipch_asv),
            byref(ipcv),
            byref(ipcv_asv),
            byref(ixrn1a),
            byref(ixrn2a),
            byref(jpdblo),
            byref(jpfc_asv),
            byref(jptffl),
            jsola.ctypes.data_as(POINTER(c_int)),
            mwtspa.ctypes.data_as(POINTER(c_double)),
            nalpaa.ctypes.data_as(POINTER(c_int)),
            byref(napa_asv),
            byref(napta),
            byref(narn1a),
            byref(narn2a),
            byref(narx_asv),
            narxt.ctypes.data_as(POINTER(c_int)),
            byref(nata),
            byref(nata_asv),
            nbaspa.ctypes.data_as(POINTER(c_int)),
            byref(nbta),
            byref(nbta_asv),
            byref(nbtafd),
            byref(nbta1_asv),
            ncmpra.ctypes.data_as(POINTER(c_int)),
            byref(ncta),
            byref(ncta_asv),
            ndrsa.ctypes.data_as(POINTER(c_int)),
            byref(ndrsa_asv),
            ndrsra.ctypes.data_as(POINTER(c_int)),
            nessa.ctypes.data_as(POINTER(c_int)),
            byref(nessa_asv),
            nessra.ctypes.data_as(POINTER(c_int)),
            byref(ngrn1a),
            byref(ngrn2a),
            byref(ngta),
            byref(nlrn1a),
            byref(nlrn2a),
            byref(nlta),
            byref(nmrn1a),
            byref(nmrn2a),
            byref(nmta),
            byref(nmuta),
            byref(nmuta_asv),
            nmuxa.ctypes.data_as(POINTER(c_int)),
            byref(npta),
            byref(npta_asv),
            byref(nslta),
            byref(nslta_asv),
            nslxa.ctypes.data_as(POINTER(c_int)),
            byref(nsta),
            byref(nsta_asv),
            byref(ntid_asv),
            byref(ntitld),
            byref(ntpr_asv),
            byref(ntprt),
            byref(nxrn1a),
            byref(nxrn2a),
            byref(nxta),
            byref(nxta_asv),
            qclnsa.ctypes.data_as(POINTER(c_bool)),
            palpaa.ctypes.data_as(POINTER(c_double)),
            byref(tdamax),
            byref(tdamin),
            tempcu.ctypes.data_as(POINTER(c_double)),
            ubasp.ctypes.data_as(POINTER(c_char_p)),
            udakey,
            udatfi,
            uelema.ctypes.data_as(POINTER(c_char_p)),
            uspeca.ctypes.data_as(POINTER(c_char_p)),
            uphasa.ctypes.data_as(POINTER(c_char_p)),
            uptypa.ctypes.data_as(POINTER(c_char_p)),
            utitld.ctypes.data_as(POINTER(c_char_p)),
            vosp0a.ctypes.data_as(POINTER(c_double)),
            zchara.ctypes.data_as(POINTER(c_double)),
            byref(errnum),
        )

        if errnum.value != 0:
            msg = f"failed to read data1 body: {os.fspath(filename)}"
            raise Data1Error(msg)
    finally:
        _libeq36.close_data1(data1)

    return Data(
        activity_model=udakey.raw,
        min_temperature=np.float64(tdamin.value),
        max_temperature_range=tempcu,
        pressure_coefficients=apresg,
        element_names=uelema,
        atomic_weights=atwta,
        species_names=uspeca,
        species_molar_weights=mwtspa,
        reaction_coefficients=cdrsa,
        charges=zchara,
        composition_ranges=nessra,
        composition_element_indices=nessa,
        composition_counts=cessa,
        reaction_ranges=ndrsra,
        reaction_species_indices=ndrsa,
        basis_species_indices=nbaspa,
        num_basis_species=np.int32(nbta.value),
        first_aqueous_index=np.int32(narn1a.value),
        last_aqueous_index=np.int32(narn2a.value),
        first_mineral_index=np.int32(nmrn1a.value),
        last_mineral_index=np.int32(nmrn2a.value),
        first_liquid_index=np.int32(nlrn1a.value),
        last_liquid_index=np.int32(nlrn2a.value),
        first_gas_index=np.int32(ngrn1a.value),
        last_gas_index=np.int32(ngrn2a.value),
        first_solid_solution_index=np.int32(nxrn1a.value),
        last_solid_solution_index=np.int32(nxrn2a.value),
    )


__all__ = [
    "Data",
    "Data1Error",
    "read_raw_data1",
]
