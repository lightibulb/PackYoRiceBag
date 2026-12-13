"""System measurement catalogue (P2.3). Pure constants; no ORM, no HTTP.

Dimensions are code-owned (TEXT+CHECK precedent). The standard unit catalogue
is materialized per organization by an explicit provisioning command; nothing
here is seeded globally. MAUND is deliberately ABSENT: its kilogram factor is
an [O] business decision (P0.1 rule 26) each organization records explicitly.
The historical derivation (576/7 lb x 0.45359237 kg/lb = 37.32417216 kg exact)
is documented in docs, never coded here.

Every factor is an exact terminating Decimal with scale <= 12.
"""

from __future__ import annotations

from typing import Final

DIM_MASS: Final = "mass"
DIM_LENGTH: Final = "length"
DIM_AREA: Final = "area"
DIM_VOLUME: Final = "volume"
DIM_COUNT: Final = "count"
DIM_TIME: Final = "time"
DIMENSION_CODES: Final = frozenset(
    {DIM_MASS, DIM_LENGTH, DIM_AREA, DIM_VOLUME, DIM_COUNT, DIM_TIME}
)

CANONICAL_BY_DIMENSION: Final[dict[str, str]] = {
    DIM_MASS: "KG",
    DIM_LENGTH: "M",
    DIM_AREA: "M2",
    DIM_VOLUME: "L",
    DIM_COUNT: "PC",
    DIM_TIME: "S",
}

# (code, name, symbol, dimension, factor_to_canonical, is_canonical)
STANDARD_UNITS: Final[tuple[tuple[str, str, str, str, str, bool], ...]] = (
    ("MG", "Milligram", "mg", DIM_MASS, "0.000001", False),
    ("G", "Gram", "g", DIM_MASS, "0.001", False),
    ("KG", "Kilogram", "kg", DIM_MASS, "1", True),
    ("TONNE", "Metric tonne", "t", DIM_MASS, "1000", False),
    ("QUINTAL", "Metric quintal", "q", DIM_MASS, "100", False),
    ("CM", "Centimetre", "cm", DIM_LENGTH, "0.01", False),
    ("M", "Metre", "m", DIM_LENGTH, "1", True),
    ("M2", "Square metre", "m²", DIM_AREA, "1", True),
    ("ML", "Millilitre", "ml", DIM_VOLUME, "0.001", False),
    ("L", "Litre", "L", DIM_VOLUME, "1", True),
    ("M3", "Cubic metre", "m³", DIM_VOLUME, "1000", False),
    ("PC", "Piece", "pc", DIM_COUNT, "1", True),
    ("S", "Second", "s", DIM_TIME, "1", True),
    ("MIN", "Minute", "min", DIM_TIME, "60", False),
    ("HR", "Hour", "h", DIM_TIME, "3600", False),
)

RESERVED_CODES: Final = frozenset(code for code, *_ in STANDARD_UNITS)
