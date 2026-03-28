"""
VN Lattice - Vector Native phonon language for crystallographic agent coordination.

Agents vibrate, not talk. VN enables 85-95% token compression while eliminating semantic drift.
"""

from app.vn_lattice.symbol_lexicon import (
    SIGNAL,
    MEASURE,
    DETECT,
    TRAIL,
    EXEC,
    OMEGA,
    DELTA,
    ARROW,
    CLUSTER,
    CONSTRAINT,
)
from app.vn_lattice.compression_engine import VNCompressionEngine
from app.vn_lattice.phonon_schema import (
    PhononSignal,
    PhononMeasure,
    PhononDetect,
)
from app.vn_lattice.pheromone_trail import (
    PheromoneTrail,
    PheromoneTrailManager,
    get_pheromone_manager,
)
from app.vn_lattice.information_highway import (
    Route,
    InformationHighway,
    get_information_highway,
)

__all__ = [
    # Symbols
    "SIGNAL",
    "MEASURE",
    "DETECT",
    "TRAIL",
    "EXEC",
    "OMEGA",
    "DELTA",
    "ARROW",
    "CLUSTER",
    "CONSTRAINT",
    # Engine
    "VNCompressionEngine",
    # Schemas
    "PhononSignal",
    "PhononMeasure",
    "PhononDetect",
    # Pheromone Trails
    "PheromoneTrail",
    "PheromoneTrailManager",
    "get_pheromone_manager",
    # Information Highways
    "Route",
    "InformationHighway",
    "get_information_highway",
]

