"""
Quality assessment service for evaluating widget outputs.

Currently implements rule-based quality checks only.
"""
import logging
import re
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

class QualityChecker:
    """
    Service for assessing the quality of widget outputs.
    
    Uses a combination of rule-based checks and AI assessment to determine
    the quality of a widget's output on a 0-1 scale.
    """
    
    def __init__(self):
        """Initialize the quality checker with rule-based assessment."""
        pass
        
    async def assess_quality(
        self,
        content: str,
        context: Optional[Dict[str, Any]] = None
    ) -> float:
        """
        Assess the quality of a widget output using rule-based checks.
        
        Args:
            content: The widget output content to assess
            context: Additional context about the widget and execution (not used in rule-based)
            
        Returns:
            A quality score between 0 (lowest) and 1 (highest)
        """
        if not content.strip():
            return 0.0
            
        try:
            return self._rule_based_quality_check(content)
            
        except Exception as e:
            logger.error(f"[QUALITY_CHECK] Error in rule-based quality check: {str(e)}", exc_info=True)
            # Default to medium quality if there's an error
            return 0.5
    
    def _rule_based_quality_check(self, content: str) -> float:
        """
        Perform fast, rule-based quality checks on the content.
        
        Returns:
            A score between 0 and 1 based on rule violations
        """
        score = 1.0  # Start with perfect score, deduct for issues
        
        # Check for empty or very short content
        content = content.strip()
        if not content:
            return 0.0
            
        # Deduct for very short content
        if len(content) < 10:  # Very short content
            score -= 0.7
        elif len(content) < 50:
            score -= 0.3
        elif len(content) < 100:
            score -= 0.1
        
        # Check for common error patterns
        error_patterns = [
            (r'error:', 0.5),  # More severe errors
            (r'failed to', 0.3),
            (r'could not', 0.2),
            (r'unable to', 0.2),
            (r'timed out', 0.4),
            (r'rate limit', 0.3),
            (r'api key', 0.5),  # Security concern
            (r'authenticat', 0.4),
            (r'permission', 0.3),
            (r'(?:not found|404|500)', 0.3),
            (r'(?:exception|traceback|stack trace)', 0.5),
            (r'\{\{.*?\}\}', 0.2),  # Template variables not rendered
            (r'\[\[.*?\]\]', 0.2),  # More template variables
            (r'<\?php', 0.3),  # Code artifacts
            (r'\b(?:null|undefined|NaN)\b', 0.2)  # Common programming placeholders
        ]
        
        for pattern, penalty in error_patterns:
            if re.search(pattern, content, re.IGNORECASE):
                score -= penalty  # Deduct based on severity
        
        # Check for placeholder text (less severe but still problematic)
        placeholder_patterns = [
            (r'\[\w+\]', 0.1),  # [something]
            (r'\{\{[^}]+\}\}', 0.1),  # {{something}}
            (r'<\w+>', 0.1),  # <something>
            (r'\b(?:TODO|FIXME|XXX|TBD)\b', 0.2),
            (r'\b(?:placeholder|example|sample|dummy|test|mock)\b', 0.15),
            (r'your (?:text|content|data) here', 0.15),
            (r'lorem ipsum', 0.2),
            (r'\b(?:fill in|enter|select|choose).*\b', 0.1)
        ]
        
        for pattern, penalty in placeholder_patterns:
            if re.search(pattern, content, re.IGNORECASE):
                score -= penalty
        
        # Check for suspiciously repetitive content
        lines = [line.strip() for line in content.split('\n') if line.strip()]
        if len(lines) > 5:  # Only check if we have multiple lines
            # Check if first 3 lines are very similar to next 3
            if (len(lines) >= 6 and 
                self._similarity_score(' '.join(lines[:3]), ' '.join(lines[3:6])) > 0.8):
                score -= 0.3
        
        # Ensure score is within bounds
        return max(0.0, min(1.0, score))
    
    def _similarity_score(self, a: str, b: str) -> float:
        """
        Calculate a simple similarity score between two strings.
        Returns a value between 0 (completely different) and 1 (identical).
        """
        if not a or not b:
            return 0.0
            
        # Simple Jaccard similarity on character n-grams
        def get_ngrams(s, n=3):
            return set(s[i:i+n] for i in range(len(s)-n+1))
            
        a_ngrams = get_ngrams(a.lower())
        b_ngrams = get_ngrams(b.lower())
        
        if not a_ngrams or not b_ngrams:
            return 0.0
            
        intersection = len(a_ngrams.intersection(b_ngrams))
        union = len(a_ngrams.union(b_ngrams))
        
        return intersection / union if union > 0 else 0.0
