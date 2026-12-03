"""Components shared by the EQ3 and EQ6 input renderers and readers."""

from __future__ import annotations

from typing import Annotated, TypeAlias

from msgspec import Meta, Struct

from eq36.inputs.enums import EnthalpyUnits, ExchangeModel, LogKUnits, VolumeUnits

## A name of at most 8 characters, such as an exchange site or element name; the length is checked when decoding
Name8: TypeAlias = Annotated[str, Meta(max_length=8)]
## A name of at most 24 characters, such as a species, phase or exchanger name; the length is checked when decoding
Name24: TypeAlias = Annotated[str, Meta(max_length=24)]
## A species name, optionally followed by its phase in columns 25-48; the length is checked when decoding
Name48: TypeAlias = Annotated[str, Meta(max_length=48)]
## A string of at most 56 characters, such as an exchange reaction; the length is checked when decoding
Str56: TypeAlias = Annotated[str, Meta(max_length=56)]

## A name of at most 24 characters, the usual width of a name in the input files
Name: TypeAlias = Name24


class AugmentG(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """An option to augment a species' Gibbs energy of formation, `kxmod`."""

    ## The species to alter, `uxmod`
    species: Name48
    ## The amount in kcal/mol to add to the Gibbs energy of formation, `xlkmod`
    value: float


class AugmentLogK(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """An option to augment a species' log K, `kxmod`."""

    ## The species to alter, `uxmod`
    species: Name48
    ## The amount to add to the log K, `xlkmod`
    value: float


class BasisSwitch(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """A special or ordinary basis switch, `usbsw` or `uobsw`."""

    ## The basis species to replace, `usbsw(1,n)` or `uobsw(1,n)`
    original: Name48
    ## The species that replaces it, `usbsw(2,n)` or `uobsw(2,n)`
    replacement: Name48


class ComponentFraction(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """The mole or equivalent fraction of an end member or exchanger species."""

    ## The end member or exchanger species, `umemi`, `ucxri`, `ugexsi` or `ugersi`
    name: Name
    ## The mole or equivalent fraction, `xbari`, `rxbari`, `egexsi` or `egersi`
    fraction: float


class ConstantPressure(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """A constant pressure, `jpres3 = 2` or `jpress = 2`."""

    ## The pressure in bars, `press` or `pressb`
    bars: float


class DataFileCurve(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """The data file's reference pressure curve, `jpres3 = 0` or `jpress = 0`."""


class ExchangeReaction(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """An exchange reaction on an ion exchange site, with its thermodynamic data."""

    ## The reaction, such as `Ca++ = Na+`, `ugexr(i,j,n)`
    reaction: Str56
    ## The value of the equilibrium constant function, in `log_k_units`, `xlkgex(i,j,n)`
    log_k: float
    ## The units of `log_k`, `uxkgex(i,j,n)`
    log_k_units: LogKUnits
    ## The enthalpy of reaction, in `delta_h_units`, `xhfgex(i,j,n)`
    delta_h: float
    ## The units of `delta_h`, `uhfgex(i,j,n)`
    delta_h_units: EnthalpyUnits
    ## The volume of reaction, in `delta_v_units`, `xvfgex(i,j,n)`
    delta_v: float
    ## The units of `delta_v`, `uvfgex(i,j,n)`
    delta_v_units: VolumeUnits


class ExchangeSite(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """A site of an ion exchanger, with its exchange reactions."""

    ## The name of the site, `ugexj(j,n)`
    name: Name8
    ## The stoichiometric number of the site, `cgexj(j,n)`
    stoichiometry: float
    ## The electrical charge of the site, `zgexj(j,n)`
    charge: float
    ## The exchange reactions on the site, `ngexrt(j,n)` rows
    reactions: tuple[ExchangeReaction, ...]


class ExchangerComposition(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """The composition of an ion exchanger in EQ3NR, `ugexpi(n)`."""

    ## The name of the exchanger, `ugexpi(n)`
    exchanger: Name
    ## The concentration of the exchanger in moles per kg of water, `cgexpi(n)`
    moles_per_kg_water: float
    ## The composition of each of its sites
    sites: tuple[SiteComposition, ...]


class IonExchanger(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """An ion exchanger creation block, `ugexp(n)`."""

    ## The name of the exchanger, `ugexp(n)`
    name: Name
    ## The molecular weight in g/mol, `mwtges(n)`
    molecular_weight: float
    ## The exchange model, `ugexmo(n)`
    model: ExchangeModel
    ## The reference temperature in degrees Celsius, `tgexp(n)`
    reference_temperature: float
    ## The exchange sites, `jgext(n)` rows
    sites: tuple[ExchangeSite, ...]


class ReplaceLogK(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """An option to replace a species' log K, `kxmod`."""

    ## The species to alter, `uxmod`
    species: Name48
    ## The new log K, `xlkmod`
    value: float


class SiteComposition(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """The composition of an ion exchange site, as equivalent fractions."""

    ## The name of the site, `ugexji(j,n)` or `ugerji(j,n)`
    site: Name8
    ## The equivalent fractions of the species on the site
    species: tuple[ComponentFraction, ...]


class SolidSolutionComposition(Struct, frozen=True, kw_only=True, omit_defaults=True):
    """The composition of a solid solution, as mole fractions of its end members."""

    ## The name of the solid solution, `usoli(n)`
    solid_solution: Name
    ## The mole fractions of its end members, `umemi` and `xbari`
    end_members: tuple[ComponentFraction, ...]


class SteamSaturationCurve(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """The 1.013-bar/steam-saturation curve, `jpres3 = 1` or `jpress = 1`."""


class Suppress(Struct, frozen=True, kw_only=True, tag=True, omit_defaults=True):
    """An option to suppress a species, `kxmod`."""

    ## The species to suppress, `uxmod`
    species: Name48


## An alter/suppress option, `kxmod`
AlterSuppress: TypeAlias = Suppress | ReplaceLogK | AugmentLogK | AugmentG


## The pressure options of EQ3NR, `jpres3`, which EQ6 extends
Eq3Pressure: TypeAlias = DataFileCurve | SteamSaturationCurve | ConstantPressure


__all__ = [
    "AlterSuppress",
    "AugmentG",
    "AugmentLogK",
    "BasisSwitch",
    "ComponentFraction",
    "ConstantPressure",
    "DataFileCurve",
    "Eq3Pressure",
    "ExchangeReaction",
    "ExchangeSite",
    "ExchangerComposition",
    "IonExchanger",
    "ReplaceLogK",
    "SiteComposition",
    "SolidSolutionComposition",
    "SteamSaturationCurve",
    "Suppress",
]
