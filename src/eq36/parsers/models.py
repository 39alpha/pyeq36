"""Data models produced by the parsers."""

from dataclasses import dataclass, field

import numpy as np
from typing_extensions import TypedDict

from eq36.parsers.utils import require_phase_field


class Element(TypedDict, closed=True, total=True):
    """An element."""

    name: str
    log_molality: np.float64
    mass_fraction: np.float64


class AqueousSpecies(TypedDict, closed=True, total=True):
    """An aqueous species."""

    name: str
    log_molality: np.float64
    log_activity: np.float64
    log_gamma: np.float64


class Gas(TypedDict, closed=True, total=True):
    """A gas."""

    name: str
    log_fugacity: np.float64


class PureSolid(TypedDict, closed=True, total=True):
    """A pure solid."""

    name: str
    log_qk: np.float64
    affinity: np.float64
    log_moles: np.float64 | None
    log_mass: np.float64 | None
    log_volume: np.float64 | None


@dataclass
class PureSolidAccum:
    """An accumulator for a pure solid."""

    name: str
    log_qk: np.float64 | None = None
    affinity: np.float64 | None = None
    log_moles: np.float64 | None = None
    log_mass: np.float64 | None = None
    log_volume: np.float64 | None = None

    def freeze(self) -> PureSolid:
        """Freeze the solid."""
        return {
            "name": self.name,
            "log_qk": require_phase_field(self.log_qk, "log_qk", f"pure solid {self.name}"),
            "affinity": require_phase_field(self.affinity, "affinity", f"pure solid {self.name}"),
            "log_moles": self.log_moles,
            "log_mass": self.log_mass,
            "log_volume": self.log_volume,
        }


class EndMember(TypedDict, closed=True, total=True):
    """An end member."""

    name: str
    log_qk: np.float64 | None
    affinity: np.float64 | None
    x: np.float64 | None
    log_x: np.float64 | None
    log_lambda: np.float64 | None
    log_activity: np.float64 | None
    log_moles: np.float64 | None
    log_mass: np.float64 | None
    log_volume: np.float64 | None


@dataclass
class EndMemberAccum:
    """An accumulator for end members."""

    name: str
    log_qk: np.float64 | None = None
    affinity: np.float64 | None = None
    x: np.float64 | None = None
    log_x: np.float64 | None = None
    log_lambda: np.float64 | None = None
    log_activity: np.float64 | None = None
    log_moles: np.float64 | None = None
    log_mass: np.float64 | None = None
    log_volume: np.float64 | None = None

    def freeze(self) -> EndMember:
        """Freeze the end member."""
        return {
            "name": self.name,
            "log_qk": require_phase_field(self.log_qk, "log_qk", f"end member {self.name}"),
            "affinity": require_phase_field(self.affinity, "affinity", f"end member {self.name}"),
            "x": self.x,
            "log_x": self.log_x,
            "log_lambda": self.log_lambda,
            "log_activity": self.log_activity,
            "log_moles": self.log_moles,
            "log_mass": self.log_mass,
            "log_volume": self.log_volume,
        }


class SolidSolution(TypedDict, closed=True, total=True):
    """A solid solution."""

    name: str
    log_qk: np.float64 | None
    affinity: np.float64 | None
    log_moles: np.float64 | None
    log_mass: np.float64 | None
    log_volume: np.float64 | None
    end_members: list[EndMember]


@dataclass
class SolidSolutionAccum:
    """An accumulator for solid solutions."""

    name: str
    log_qk: np.float64 | None = None
    affinity: np.float64 | None = None
    log_moles: np.float64 | None = None
    log_mass: np.float64 | None = None
    log_volume: np.float64 | None = None
    end_members: dict[str, EndMemberAccum] = field(default_factory=dict)

    def freeze(self) -> SolidSolution:
        """Freeze the solid solution."""
        return {
            "name": self.name,
            "log_qk": require_phase_field(self.log_qk, "log_qk", f"solid solution {self.name}"),
            "affinity": require_phase_field(self.affinity, "affinity", f"solid solution {self.name}"),
            "log_moles": self.log_moles,
            "log_mass": self.log_mass,
            "log_volume": self.log_volume,
            "end_members": [em.freeze() for em in self.end_members.values()],
        }


class Reactant(TypedDict, closed=True, total=True):
    """A reactant."""

    name: str
    affinity: np.float64
    relative_rate: np.float64
    log_moles_reacted: np.float64
    log_moles_remaining: np.float64
    log_mass_reacted: np.float64
    log_mass_remaining: np.float64


class RedoxReaction(TypedDict, closed=True, total=True):
    """A redox reaction."""

    couple: str
    eh: np.float64
    pe: np.float64
    log_fo2: np.float64
    ah: np.float64


__all__ = [
    "AqueousSpecies",
    "Element",
    "EndMember",
    "EndMemberAccum",
    "Gas",
    "PureSolid",
    "PureSolidAccum",
    "Reactant",
    "RedoxReaction",
    "SolidSolution",
    "SolidSolutionAccum",
]
