"""
Crystal Matching System

Handles intelligent crystal matching using vector search and semantic analysis.
This module determines whether new crystals should update existing ones or be created as new.
"""

import logging
from typing import List, Dict, Optional, Tuple

from app.models.crystal_models import Crystal
from app.convex_toolkit.api.formation_convex import vector_search_crystals
from app.convex_toolkit.convex_response_handler import unwrap_convex_list

logger = logging.getLogger(__name__)

class CrystalMatcher:
    """Handles crystal matching using vector search and semantic analysis."""
    
    def __init__(self):
        self.similarity_threshold = 0.45  # FURTHER REDUCED to catch more similar crystals
        self.context_similarity_threshold = 0.20  # Even broader context gathering
        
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
            
            # Try vector search with comprehensive fallback handling
            crystal_results = []
            vector_search_succeeded = False
            
            try:
                # Use vector search to find similar crystals with timeout protection
                import asyncio
                response = await asyncio.wait_for(
                    vector_search_crystals(
                        user_id=user_id,
                        query=search_query,
                        limit=10,  # Get top 10 candidates
                        min_similarity=self.context_similarity_threshold
                    ),
                    timeout=15.0  # 15 second timeout for vector search
                )
                
                # Use centralized response handler to get crystal results
                crystal_results = unwrap_convex_list(response, context="crystal_vector_search")
                vector_search_succeeded = True
                logger.debug(f"[CRYSTAL MATCHER] Retrieved {len(crystal_results)} crystal candidates from vector search")
                
            except asyncio.TimeoutError:
                logger.warning(f"⚠️ [CRYSTAL MATCHER] Vector search timed out for crystal '{new_crystal.name}' - using fallback")
                crystal_results = await self._fallback_crystal_search(user_id, new_crystal)
            except Exception as vector_error:
                logger.warning(f"⚠️ [CRYSTAL MATCHER] Vector search failed for crystal '{new_crystal.name}': {str(vector_error)} - using fallback")
                crystal_results = await self._fallback_crystal_search(user_id, new_crystal)
            
            # Convert results to Crystal objects and calculate match scores
            matches = []
            
            for crystal_data in crystal_results:
                # Skip if crystal_data is not a dictionary or contains metadata strings
                if not isinstance(crystal_data, dict):
                    logger.warning(f"[CRYSTAL MATCHER] Skipping non-dict crystal data: {type(crystal_data)} - {crystal_data}")
                    continue
                
                # Skip if this looks like response metadata rather than crystal data
                if self._is_response_metadata(crystal_data):
                    logger.debug(f"[CRYSTAL MATCHER] Skipping response metadata: {crystal_data}")
                    continue
                    
                try:
                    # Extract core fields needed for Crystal object
                    crystal_fields = {
                        'user_id': crystal_data.get('userId', crystal_data.get('user_id', '')),
                        'crystal_id': crystal_data.get('crystal_id', crystal_data.get('_id', '')),
                        'convex_id': crystal_data.get('_id', ''),  # CRITICAL: Map _id to convex_id for updates
                        'name': crystal_data.get('name', ''),
                        'crystal_type': crystal_data.get('crystal_type', 'behavioral_pattern'),
                        'dimension': crystal_data.get('dimension', ''),
                        'secondary_dimensions': crystal_data.get('secondary_dimensions', []),
                        'description': crystal_data.get('description', ''),
                        'core_insight': crystal_data.get('core_insight', ''),
                        'detailed_analysis': crystal_data.get('detailed_analysis', ''),
                        'shardIds': crystal_data.get('shardIds', crystal_data.get('shard_ids', [])),
                        'supporting_quotes': crystal_data.get('supporting_quotes', []),
                        'confidence_score': crystal_data.get('confidence_score', 'medium'),
                        'evidence_strength': crystal_data.get('evidence_strength', 'moderate'),
                        'consistency_rating': crystal_data.get('consistency_rating', 'mostly_consistent'),
                        'observation_count': crystal_data.get('observation_count', 0.0),
                        'time_span_days': crystal_data.get('time_span_days', 0.0),
                        'tags': crystal_data.get('tags', []),
                        'behavioral_implications': crystal_data.get('behavioral_implications', []),
                        'interaction_guidance': crystal_data.get('interaction_guidance', []),
                        'contradicting_shards': crystal_data.get('contradicting_shards', []),
                        'contradiction_analysis': crystal_data.get('contradiction_analysis', ''),
                        'evolution_history': crystal_data.get('evolution_history', []),
                        'stability_trend': crystal_data.get('stability_trend', 'stable'),
                        'last_evolution': crystal_data.get('last_evolution'),
                        'related_crystals': crystal_data.get('related_crystals', []),
                        'conflicting_crystals': crystal_data.get('conflicting_crystals', []),
                        'usage_count': crystal_data.get('usage_count', 0.0),
                        'usage_frequency': crystal_data.get('usage_frequency', 0.0),
                        'last_used': crystal_data.get('last_used'),
                        'next_review_due': crystal_data.get('next_review_due'),
                        'review_priority': crystal_data.get('review_priority', 'medium')
                    }
                    
                    # Remove None values to let defaults take over
                    crystal_fields = {k: v for k, v in crystal_fields.items() if v is not None}
                    
                    # Convert to Crystal object
                    existing_crystal = Crystal(**crystal_fields)
                    
                    # Calculate comprehensive match score (now async)
                    match_score, match_reason = await self._calculate_comprehensive_match_score(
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
            # Final fallback - return empty list so crystal formation can continue
            logger.warning(f"🔄 [CRYSTAL MATCHER] Returning empty matches - crystal formation will continue without matching")
            return []
    
    async def _fallback_crystal_search(self, user_id: str, new_crystal: Crystal) -> List[Dict]:
        """
        Fallback crystal search when vector search fails.
        Uses simple database query without embeddings.
        """
        try:
            logger.info(f"🔄 [CRYSTAL MATCHER] Using fallback search for crystal '{new_crystal.name}'")
            
            # Import here to avoid circular imports
            from app.agents.persona_crystallization.crystal_intelligence.crystal_database_operations import crystal_db_ops
            
            # Get all existing crystals for the user (simple database query)
            existing_crystals = await crystal_db_ops.get_existing_crystals_with_fallback(user_id)
            
            if not existing_crystals:
                logger.info(f"🔄 [CRYSTAL MATCHER] No existing crystals found for fallback search")
                return []
            
            # Convert Crystal objects to dict format for consistency with vector search results
            fallback_results = []
            for crystal in existing_crystals:
                try:
                    # Calculate simple text-based similarity
                    text_similarity = self._calculate_text_based_similarity(new_crystal, crystal)
                    
                    # Only include if there's some similarity
                    if text_similarity > 0.1:  # Very low threshold for fallback
                        crystal_dict = crystal.dict()
                        crystal_dict['similarity_score'] = text_similarity  # Add similarity score
                        fallback_results.append(crystal_dict)
                        
                except Exception as crystal_error:
                    logger.warning(f"⚠️ [CRYSTAL MATCHER] Error processing crystal in fallback: {str(crystal_error)}")
                    continue
            
            # Sort by similarity score
            fallback_results.sort(key=lambda x: x.get('similarity_score', 0), reverse=True)
            
            logger.info(f"🔄 [CRYSTAL MATCHER] Fallback search found {len(fallback_results)} potential matches")
            return fallback_results[:10]  # Return top 10
            
        except Exception as e:
            logger.warning(f"⚠️ [CRYSTAL MATCHER] Fallback search also failed: {str(e)} - returning empty results")
            return []
    
    def _calculate_text_based_similarity(self, new_crystal: Crystal, existing_crystal: Crystal) -> float:
        """Calculate simple text-based similarity for fallback matching."""
        try:
            similarity_scores = []
            
            # Name similarity
            if new_crystal.name and existing_crystal.name:
                name_sim = self._text_similarity(new_crystal.name, existing_crystal.name)
                similarity_scores.append(name_sim * 0.4)  # 40% weight
            
            # Core insight similarity
            if new_crystal.core_insight and existing_crystal.core_insight:
                insight_sim = self._text_similarity(new_crystal.core_insight, existing_crystal.core_insight)
                similarity_scores.append(insight_sim * 0.3)  # 30% weight
            
            # Dimension match
            if new_crystal.dimension == existing_crystal.dimension:
                similarity_scores.append(0.2)  # 20% weight for exact dimension match
            elif (new_crystal.dimension in (existing_crystal.secondary_dimensions or []) or
                  existing_crystal.dimension in (new_crystal.secondary_dimensions or [])):
                similarity_scores.append(0.1)  # 10% weight for secondary dimension match
            
            # Description similarity (if available)
            if new_crystal.description and existing_crystal.description:
                desc_sim = self._text_similarity(new_crystal.description, existing_crystal.description)
                similarity_scores.append(desc_sim * 0.1)  # 10% weight
            
            return sum(similarity_scores) if similarity_scores else 0.0
            
        except Exception as e:
            logger.warning(f"⚠️ [CRYSTAL MATCHER] Error calculating text similarity: {str(e)}")
            return 0.0
    
    def _is_response_metadata(self, data: dict) -> bool:
        """
        Check if a dictionary contains response metadata rather than actual crystal data.
        
        This helps filter out ConvexResponse metadata that might get mixed into the data array.
        """
        # Check for typical response metadata keys
        metadata_keys = {'success', 'data', 'error', 'message'}
        
        # If it only contains metadata keys and no crystal-specific keys, it's metadata
        data_keys = set(data.keys())
        crystal_keys = {'crystal_id', 'name', 'crystal_type', 'dimension', 'core_insight', 'userId', 'user_id', '_id'}
        
        # If it has any crystal-specific keys, it's likely a crystal object
        if any(key in data_keys for key in crystal_keys):
            return False
        
        # If it only has metadata keys, it's likely metadata
        if data_keys.issubset(metadata_keys):
            return True
        
        # If it's a small dict with only string values that look like metadata, it's metadata
        if len(data_keys) <= 3 and all(isinstance(v, str) for v in data.values()):
            return True
        
        return False
    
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
    
    async def _calculate_comprehensive_match_score(
        self, 
        new_crystal: Crystal, 
        existing_crystal: Crystal,
        vector_similarity: float
    ) -> Tuple[float, str]:
        """
        Calculate comprehensive match score using ConsolidationEngine strategies.
        
        Returns:
            Tuple of (match_score, match_reason)
        """
        try:
            from app.agents.persona_crystallization.entities.crystal_entity import CrystalEntity
            from app.agents.persona_crystallization.entities.consolidation import consolidation_engine
            
            # Convert to CrystalEntity for consolidation check
            new_entity_dict = {
                'crystal_id': new_crystal.crystal_id or '',
                'userId': new_crystal.user_id,
                'name': new_crystal.name,
                'description': new_crystal.description or '',
                'crystal_type': new_crystal.crystal_type,
                'dimension': new_crystal.dimension,
                'core_insight': new_crystal.core_insight or '',
                'confidence_score': getattr(new_crystal, 'confidence_score', 0.5),
                'evidence_strength': getattr(new_crystal, 'evidence_strength', 'weak'),
            }
            new_entity = CrystalEntity.from_dict(new_entity_dict)
            
            existing_entity_dict = {
                'crystal_id': existing_crystal.crystal_id or '',
                'userId': existing_crystal.user_id,
                'name': existing_crystal.name,
                'description': existing_crystal.description or '',
                'crystal_type': existing_crystal.crystal_type,
                'dimension': existing_crystal.dimension,
                'core_insight': existing_crystal.core_insight or '',
                'confidence_score': getattr(existing_crystal, 'confidence_score', 0.5),
                'evidence_strength': getattr(existing_crystal, 'evidence_strength', 'weak'),
            }
            existing_entity = CrystalEntity.from_dict(existing_entity_dict)
            
            # Use ConsolidationEngine's keyword pre-filter
            keywords_match = consolidation_engine._keywords_match(new_entity, existing_entity)
            
            if not keywords_match:
                return 0.0, "no keyword overlap"
            
            # Use ConsolidationEngine's LLM semantic check
            semantic_match, llm_reason = await consolidation_engine._llm_semantic_check(
                new_entity, existing_entity, llm_threshold=0.80
            )
            
            if semantic_match:
                return 0.95, f"semantic match via LLM: {llm_reason}"
            else:
                # Fallback to vector similarity score
                return vector_similarity * 0.5, f"vector similarity ({vector_similarity:.3f})"
            
        except Exception as e:
            logger.error(f"Error calculating match score: {str(e)}")
            # Fallback to simple vector similarity
            return vector_similarity * 0.5, f"fallback vector similarity ({vector_similarity:.3f})"
    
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
