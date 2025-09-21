"""
Crystal Matching System

Handles intelligent crystal matching using vector search and semantic analysis.
This module determines whether new crystals should update existing ones or be created as new.
"""

import logging
from typing import List, Dict, Optional, Tuple
from datetime import datetime

from app.models.crystal_models import Crystal, CrystalShard
from app.convex_toolkit.api.formation_convex import vector_search_crystals

logger = logging.getLogger(__name__)

class CrystalMatcher:
    """Handles crystal matching using vector search and semantic analysis."""
    
    def __init__(self):
        self.similarity_threshold = 0.75  # For crystal matching
        self.context_similarity_threshold = 0.3  # For context gathering
        
    async def find_best_crystal_matches(
        self, 
        user_id: str,
        new_crystal: Crystal, 
        context_query: str = ""
    ) -> List[Tuple[Crystal, float, str]]:
        """
        Find the best matching existing crystals for a new crystal using vector search.
        
        Args:
            user_id: User ID
            new_crystal: The new crystal to find matches for
            context_query: Additional context for search (e.g., shard summary)
            
        Returns:
            List of tuples: (matching_crystal, similarity_score, match_reason)
        """
        try:
            logger.info(f"🔍 [CRYSTAL MATCHER] Finding matches for crystal: '{new_crystal.name}'")
            
            # Create search query from crystal content
            search_query = self._create_search_query(new_crystal, context_query)
            
            # Use vector search to find similar crystals
            response = await vector_search_crystals(
                user_id=user_id,
                query=search_query,
                limit=10,  # Get top 10 candidates
                min_similarity=self.context_similarity_threshold
            )
            
            if not response.success:
                logger.warning(f"Vector search failed: {response.message}")
                return []
            
            # Convert results to Crystal objects and calculate match scores
            matches = []
            for crystal_data in response.data:
                try:
                    # Convert to Crystal object
                    existing_crystal = Crystal(**crystal_data)
                    
                    # Calculate comprehensive match score
                    match_score, match_reason = self._calculate_comprehensive_match_score(
                        new_crystal, existing_crystal, crystal_data.get('similarity_score', 0.0)
                    )
                    
                    if match_score >= self.similarity_threshold:
                        matches.append((existing_crystal, match_score, match_reason))
                        logger.info(f"✅ [CRYSTAL MATCHER] Strong match found: '{existing_crystal.name}' (score: {match_score:.3f})")
                    
                except Exception as e:
                    logger.warning(f"Failed to process crystal match candidate: {str(e)}")
                    continue
            
            # Sort by match score (highest first)
            matches.sort(key=lambda x: x[1], reverse=True)
            
            logger.info(f"🎯 [CRYSTAL MATCHER] Found {len(matches)} strong matches for '{new_crystal.name}'")
            return matches
            
        except Exception as e:
            logger.error(f"❌ [CRYSTAL MATCHER] Error finding crystal matches: {str(e)}")
            return []
    
    def _create_search_query(self, crystal: Crystal, context_query: str = "") -> str:
        """Create an effective search query from crystal content."""
        query_parts = []
        
        # Core insight is most important
        if crystal.core_insight:
            query_parts.append(crystal.core_insight)
        
        # Add crystal name
        if crystal.name:
            query_parts.append(crystal.name)
        
        # Add key parts of detailed analysis
        if crystal.detailed_analysis:
            # Take first 200 chars of analysis
            analysis_snippet = crystal.detailed_analysis[:200]
            query_parts.append(analysis_snippet)
        
        # Add context if provided
        if context_query:
            query_parts.append(context_query)
        
        return " ".join(query_parts)
    
    def _calculate_comprehensive_match_score(
        self, 
        new_crystal: Crystal, 
        existing_crystal: Crystal,
        vector_similarity: float
    ) -> Tuple[float, str]:
        """
        Calculate comprehensive match score combining vector similarity with other factors.
        
        Returns:
            Tuple of (match_score, match_reason)
        """
        try:
            scores = {}
            reasons = []
            
            # 1. Vector similarity (most important - 50% weight)
            scores['vector'] = vector_similarity * 0.5
            if vector_similarity > 0.8:
                reasons.append(f"high semantic similarity ({vector_similarity:.3f})")
            
            # 2. Dimension match (20% weight)
            dimension_score = 0.0
            if new_crystal.dimension == existing_crystal.dimension:
                dimension_score = 1.0
                reasons.append("same primary dimension")
            elif (new_crystal.dimension in (existing_crystal.secondary_dimensions or []) or
                  existing_crystal.dimension in (new_crystal.secondary_dimensions or [])):
                dimension_score = 0.7
                reasons.append("overlapping dimensions")
            scores['dimension'] = dimension_score * 0.2
            
            # 3. Crystal type similarity (10% weight)
            type_score = 1.0 if new_crystal.crystal_type == existing_crystal.crystal_type else 0.5
            scores['type'] = type_score * 0.1
            if new_crystal.crystal_type == existing_crystal.crystal_type:
                reasons.append("same crystal type")
            
            # 4. Name similarity (10% weight)
            name_similarity = self._text_similarity(new_crystal.name, existing_crystal.name)
            scores['name'] = name_similarity * 0.1
            if name_similarity > 0.6:
                reasons.append(f"similar names ({name_similarity:.3f})")
            
            # 5. Core insight similarity (10% weight)
            insight_similarity = self._text_similarity(new_crystal.core_insight, existing_crystal.core_insight)
            scores['insight'] = insight_similarity * 0.1
            if insight_similarity > 0.7:
                reasons.append(f"similar core insights ({insight_similarity:.3f})")
            
            # Calculate final score
            final_score = sum(scores.values())
            match_reason = "; ".join(reasons) if reasons else "low similarity"
            
            logger.debug(f"🔢 [CRYSTAL MATCHER] Match score breakdown for '{existing_crystal.name}': "
                        f"vector={scores['vector']:.3f}, dimension={scores['dimension']:.3f}, "
                        f"type={scores['type']:.3f}, name={scores['name']:.3f}, "
                        f"insight={scores['insight']:.3f} = {final_score:.3f}")
            
            return final_score, match_reason
            
        except Exception as e:
            logger.error(f"Error calculating match score: {str(e)}")
            return 0.0, "calculation error"
    
    def _text_similarity(self, text1: str, text2: str) -> float:
        """
        Calculate text similarity using word overlap.
        In production, could use more sophisticated methods.
        """
        if not text1 or not text2:
            return 0.0
            
        words1 = set(text1.lower().split())
        words2 = set(text2.lower().split())
        
        if not words1 or not words2:
            return 0.0
            
        intersection = words1.intersection(words2)
        union = words1.union(words2)
        
        return len(intersection) / len(union) if union else 0.0
    
    def parse_agent_recommendation(self, crystal: Crystal) -> Optional[Dict]:
        """
        Parse agent recommendation from crystal's contradiction_analysis field.
        
        Agents can include recommendations like:
        "RECOMMENDATION: UPDATE crystal_id_123 - very similar pattern"
        "RECOMMENDATION: MERGE crystal_id_456 - complementary insights"  
        "RECOMMENDATION: CREATE - genuinely new pattern"
        """
        try:
            if not crystal.contradiction_analysis:
                return None
            
            analysis = crystal.contradiction_analysis.upper()
            
            # Look for recommendation pattern
            if "RECOMMENDATION:" in analysis:
                rec_part = analysis.split("RECOMMENDATION:")[1].strip()
                
                if rec_part.startswith("UPDATE"):
                    # Extract crystal ID
                    parts = rec_part.split()
                    if len(parts) >= 2:
                        crystal_id = parts[1]
                        return {"action": "UPDATE", "crystal_id": crystal_id}
                        
                elif rec_part.startswith("MERGE"):
                    # Extract crystal ID
                    parts = rec_part.split()
                    if len(parts) >= 2:
                        crystal_id = parts[1]
                        return {"action": "MERGE", "crystal_id": crystal_id}
                        
                elif rec_part.startswith("CREATE"):
                    return {"action": "CREATE"}
            
            return None
            
        except Exception as e:
            logger.error(f"Error parsing agent recommendation: {str(e)}")
            return None

# Global instance
crystal_matcher = CrystalMatcher()

# Convenience functions
async def find_crystal_matches(
    user_id: str,
    new_crystal: Crystal,
    context_query: str = ""
) -> List[Tuple[Crystal, float, str]]:
    """Find matching crystals for a new crystal."""
    return await crystal_matcher.find_best_crystal_matches(user_id, new_crystal, context_query)

def parse_agent_crystal_recommendation(crystal: Crystal) -> Optional[Dict]:
    """Parse agent recommendation from crystal."""
    return crystal_matcher.parse_agent_recommendation(crystal)
