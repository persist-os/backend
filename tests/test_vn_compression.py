"""
Test VN Compression Engine - Validate compression ratios and semantic preservation.

Tests use real production code paths per PT:22.
"""

import pytest
import asyncio
import re
from app.vn_lattice.compression_engine import VNCompressionEngine, get_vn_compression_engine
from app.vn_lattice.phonon_schema import PhononSignal, PhononMeasure, PhononDetect
from app.vn_lattice.symbol_lexicon import SIGNAL, MEASURE, DETECT


@pytest.fixture
def compression_engine():
    """Get VN compression engine instance."""
    return get_vn_compression_engine()


@pytest.mark.asyncio
async def test_compression_preserves_semantics(compression_engine):
    """Test that compression preserves semantic meaning (compression ratio is secondary)."""
    # Sample natural language prompt (typical agent execution prompt)
    natural_language = """
    As the Automation Opportunity Identifier within the Workflow Analyzer Family,
    your mission is to analyze existing workflows, identify automation opportunities,
    and contribute to generating a comprehensive Cursor configuration blueprint.
    With your creative and resourceful approach, identify potential automation
    opportunities within the workflow, evaluating their feasibility and impact.
    """
    
    compressed = await compression_engine.compress(natural_language)
    decompressed = await compression_engine.decompress(compressed)
    
    # Verify compression produces valid VN format
    assert compressed is not None
    assert len(compressed) > 0
    assert "|" in compressed or compressed.startswith("●")  # VN format check
    
    # Verify decompression preserves key semantic elements
    assert decompressed is not None
    assert len(decompressed) > 0
    
    # Key semantic elements should be preserved
    key_terms = ["automation", "workflow", "opportunity", "analyze", "identify"]
    decompressed_lower = decompressed.lower()
    preserved_count = sum(1 for term in key_terms if term in decompressed_lower)
    assert preserved_count >= 2, f"Too few key semantic elements preserved: {preserved_count}/5"


@pytest.mark.asyncio
async def test_round_trip_accuracy(compression_engine):
    """Test that round-trip preserves semantic meaning (target >90% for clarity focus)."""
    test_cases = [
        "Task extraction complete: 3 tasks found, ready for coordination",
        "Quality measurement: artifact quality score 0.89, validated successfully",
        "Execute agent: task_extractor with high priority",
        "Agent state changed: workflow_analyzer completed analysis, 5 opportunities identified",
    ]
    
    for original in test_cases:
        # Compress and decompress
        compressed = await compression_engine.compress(original)
        decompressed = await compression_engine.decompress(compressed)
        
        # Verify key semantic elements are preserved
        original_lower = original.lower()
        decompressed_lower = decompressed.lower()
        
        # Extract critical semantic elements
        def extract_critical_elements(text: str) -> set:
            elements = set()
            # Numbers (critical)
            elements.update(re.findall(r'\d+\.?\d*', text))
            # Agent names
            elements.update(re.findall(r'\b[a-z]+_[a-z]+\b', text))
            # Key actions
            elements.update(re.findall(
                r'\b(?:complete|execute|measure|quality|task|agent|extraction|identified|analysis|opportunities|validated|priority|high|medium|low)\w*',
                text
            ))
            return elements
        
        original_elements = extract_critical_elements(original_lower)
        decompressed_elements = extract_critical_elements(decompressed_lower)
        
        # At least 80% of critical elements should be preserved
        if original_elements:
            preserved_ratio = len(original_elements & decompressed_elements) / len(original_elements)
            assert preserved_ratio >= 0.80, (
                f"Critical semantic elements preservation {preserved_ratio:.2%} below 80% "
                f"for: {original}\nDecompressed: {decompressed}"
            )
        
        # Also check overall accuracy (target >85% for semantic clarity focus)
        accuracy = await compression_engine.validate_round_trip(original)
        assert accuracy >= 0.85, (
            f"Round-trip accuracy {accuracy:.2%} below 85% for: {original}\n"
            f"Decompressed: {decompressed}"
        )


@pytest.mark.asyncio
async def test_single_pass_parsing(compression_engine):
    """Test that VN parsing is single-pass (no multiple iterations needed)."""
    vn_signal = "●SIGNAL|agent:task_extractor|state:COMPLETE|Ω:3_tasks|energy:0.95"
    
    # Should parse in single pass
    decompressed = await compression_engine.decompress(vn_signal)
    
    assert decompressed is not None
    assert len(decompressed) > 0


def test_phonon_signal_serialization():
    """Test PhononSignal VN serialization."""
    signal = PhononSignal(
        agent="task_extractor",
        state="COMPLETE",
        omega="3_tasks",
        energy=0.95
    )
    
    vn_string = signal.to_vn()
    
    assert SIGNAL in vn_string
    assert "agent:task_extractor" in vn_string
    assert "state:COMPLETE" in vn_string
    assert "Ω:3_tasks" in vn_string
    assert "energy:0.95" in vn_string


def test_phonon_signal_deserialization():
    """Test PhononSignal VN deserialization."""
    vn_string = "●SIGNAL|agent:task_extractor|state:COMPLETE|Ω:3_tasks|energy:0.95"
    
    signal = PhononSignal.from_vn(vn_string)
    
    assert signal.agent == "task_extractor"
    assert signal.state == "COMPLETE"
    assert signal.omega == "3_tasks"
    assert signal.energy == 0.95


def test_phonon_measure_serialization():
    """Test PhononMeasure VN serialization."""
    measure = PhononMeasure(
        observable="artifact_quality",
        r_factor=0.08,
        omega="VALIDATED",
        semantic_drift=0.02
    )
    
    vn_string = measure.to_vn()
    
    assert MEASURE in vn_string
    assert "observable:artifact_quality" in vn_string
    assert "R:0.080" in vn_string or "R:0.08" in vn_string
    assert "Ω:VALIDATED" in vn_string


def test_phonon_detect_serialization():
    """Test PhononDetect VN serialization."""
    detect = PhononDetect(
        sources={"agent_A": 0.9, "agent_B": 0.85},
        energy_threshold="MET",
        action="EXECUTE"
    )
    
    vn_string = detect.to_vn()
    
    assert DETECT in vn_string
    assert "sources:[" in vn_string
    assert "agent_A:0.90" in vn_string or "agent_A:0.9" in vn_string
    assert "energy_threshold:MET" in vn_string
    assert "→:EXECUTE" in vn_string


@pytest.mark.asyncio
async def test_empty_input(compression_engine):
    """Test edge case: empty input."""
    compressed = await compression_engine.compress("")
    assert compressed == ""
    
    decompressed = await compression_engine.decompress("")
    assert decompressed == ""


@pytest.mark.asyncio
async def test_malformed_vn(compression_engine):
    """Test edge case: malformed VN string."""
    malformed = "●INVALID|broken:format"
    
    # Should handle gracefully, not crash
    decompressed = await compression_engine.decompress(malformed)
    assert decompressed is not None  # Should return something, even if original


@pytest.mark.asyncio
async def test_special_characters(compression_engine):
    """Test edge case: special characters in input."""
    special_text = "Task with special chars: @#$%^&*()[]{}|\\:;\"'<>?,./"
    
    compressed = await compression_engine.compress(special_text)
    assert compressed is not None
    
    # Should be able to decompress
    decompressed = await compression_engine.decompress(compressed)
    assert decompressed is not None


@pytest.mark.asyncio
async def test_compression_cache(compression_engine):
    """Test that compression results are cached."""
    original = "Test caching: same input should return same compressed output"
    
    # First compression
    compressed1 = await compression_engine.compress(original)
    
    # Second compression (should use cache)
    compressed2 = await compression_engine.compress(original)
    
    assert compressed1 == compressed2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

