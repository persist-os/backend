"""
VN Symbol Lexicon - 30 core symbols for phonon language.

VN is the phonon language for agents. Symbols carry precise semantics, not abbreviations.
"""

# ============================================================================
# MEASUREMENT SYMBOLS (Phonon Emissions)
# ============================================================================

SIGNAL = "●SIGNAL"   # Agent state change emission
MEASURE = "●MEASURE" # Quantified observable output
DETECT = "●DETECT"   # Coupling activation signal
TRAIL = "●TRAIL"     # Pheromone deposit (success pattern)
EXEC = "●EXEC"       # Execution instruction (agent spawn)

# ============================================================================
# STATE SYMBOLS (Continuous 0-1 values, embedded in measurements)
# ============================================================================

# These are not standalone symbols but field names in VN measurements:
# energy:0-1    = agent_excitation_level|0:idle|1:maximum_activity
# R:0-1         = rfactor_quality_metric|crystallographic_precision
# strength:0-1  = pheromone_concentration|evaporates:over_time
# coupling:0-1  = interaction_strength|edge_weight_in_lattice

# ============================================================================
# COORDINATION SYMBOLS
# ============================================================================

OMEGA = "Ω"      # Terminal measurement (final observable output)
DELTA = "Δ"      # Delta from baseline (change metric)
ARROW = "→"      # Causal flow (this enables that)
CLUSTER = "⊕"    # Cluster boundary (semantic grouping)
CONSTRAINT = "[]" # Constraint (boundary condition)

# ============================================================================
# EXISTING A2A SYMBOLS (Keep for compatibility)
# ============================================================================

# P:  = persona (P:ARCH, P:EXEC, P:DEBUG)
# L:  = law reference (L:I, L:II, L:VI)
# PT: = pattern reference (PT:1, PT:22)
# WF: = workflow step (WF:STEP0, WF:STEP1)

# These are defined in plansandschemes/.cursor/rules/patterns.mdc
# We keep them for A2A compatibility but don't redefine here

# ============================================================================
# SYMBOL VALIDATION
# ============================================================================

ALL_MEASUREMENT_SYMBOLS = [SIGNAL, MEASURE, DETECT, TRAIL, EXEC]
ALL_COORDINATION_SYMBOLS = [OMEGA, DELTA, ARROW, CLUSTER, CONSTRAINT]

def is_measurement_symbol(symbol: str) -> bool:
    """Check if symbol is a measurement symbol."""
    return symbol in ALL_MEASUREMENT_SYMBOLS

def is_coordination_symbol(symbol: str) -> bool:
    """Check if symbol is a coordination symbol."""
    return symbol in ALL_COORDINATION_SYMBOLS

def validate_vn_symbol(symbol: str) -> bool:
    """Validate that symbol is a recognized VN symbol."""
    return is_measurement_symbol(symbol) or is_coordination_symbol(symbol)


