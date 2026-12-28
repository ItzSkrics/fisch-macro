"""Setting definitions. The UI is drawn from these, and every value is validated by them."""
from __future__ import annotations
import re
from dataclasses import dataclass, asdict
from typing import Any

from .explain import ABOUT


class InvalidValue(ValueError):
    """A value the user entered can't be used. The message is shown to them."""


@dataclass(frozen=True)
class Setting:
    key: str
    label: str
    help: str
    type: str                      # number | toggle | choice | key
    default: Any
    group: str = "General"
    min: float = 0
    max: float = 0
    step: float = 1
    unit: str = ""
    options: tuple = ()            # ((value, label), ...)
    when: tuple | None = None      # (other_key, value): only shown when it matches

    def clean(self, value):
        if self.type == "toggle":
            if not isinstance(value, bool):
                raise InvalidValue(f"{self.label} must be on or off.")
            return value
        if self.type == "number":
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
                raise InvalidValue(f"{self.label} must be a number.")
            if not self.min <= value <= self.max:
                raise InvalidValue(f"{self.label} must be between {self.min:g} and {self.max:g}.")
            return int(value) if isinstance(self.step, int) else round(float(value), 4)
        if self.type == "choice":
            if value not in [o[0] for o in self.options]:
                raise InvalidValue(f"{self.label}: that option doesn't exist.")
            return value
        if self.type == "skin":
            from .wardrobe import valid
            if not valid(value):
                raise InvalidValue("That skin doesn't exist.")
            return value
        if self.type == "key":
            from .keys import VK
            if value not in VK:
                raise InvalidValue(f"{self.label}: that key isn't supported.")
            return value
        raise InvalidValue(f"Unknown setting type {self.type}")

    def to_json(self):
        return {**asdict(self), "about": ABOUT.get(self.key)}


@dataclass(frozen=True)
class ColorDef:
    key: str
    label: str
    help: str
    default: str | None
    required: bool = True

    def clean(self, value):
        if value is None:
            return None
        if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise InvalidValue(f"{self.label} must be a colour like #434B5B.")
        return value.upper()

    def to_json(self):
        return asdict(self)


@dataclass(frozen=True)
class RegionDef:
    """A rectangle stored as fractions of the Roblox window, so it survives resizing."""
    key: str
    label: str
    help: str
    default: tuple                 # x0, y0, x1, y1

    def clean(self, value):
        try:
            x0, y0, x1, y1 = (float(v) for v in value)
        except (TypeError, ValueError):
            raise InvalidValue(f"{self.label} needs four numbers.") from None
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            raise InvalidValue(f"{self.label} must be inside the Roblox window.")
        if x1 - x0 < 0.02 or y1 - y0 < 0.004:
            raise InvalidValue(f"{self.label} is too small. Drag a larger box.")
        return [round(v, 5) for v in (x0, y0, x1, y1)]

    def to_json(self):
        return asdict(self)


def rgb(hex_colour: str | None):
    if not hex_colour:
        return None
    return tuple(int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))
