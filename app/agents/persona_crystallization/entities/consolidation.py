"""
Consolidation Engine - Hybrid keyword + LLM similarity matching

Unified consolidation logic for both crystals and stardust.
Two-stage approach for optimal performance:
1. Fast keyword pre-filter (eliminates 90% of comparisons)
2. LLM semantic check (accurate final decision)

Single source of truth for entity similarity detection and consolidation.
"""

import logging
from typing import List, Optional, Dict, Any, Tuple
from .base import IntelligenceEntity
from .consolidation_agent import ConsolidationAgent
from app.models.entity_models import ConsolidationResult

logger = logging.getLogger(__name__)


class HybridConsolidationStrategy:
    """
    Hybrid consolidation: Keyword pre-filter + LLM final decision.
    
    Performance:
    - Keyword filter: ~1ms per comparison
    - LLM check: ~200ms per comparison
    - Cache: 0ms for repeated pairs
    
    With pre-filter, we only call LLM on ~10% of pairs.
    """
    
    def __init__(
        self,
        user_id: str,
        keyword_threshold: float = 0.40,  # Lower = more candidates through to LLM
        llm_threshold: float = 0.80,       # Higher = stricter duplicate detection
        use_llm: bool = True               # Can disable LLM for testing
    ):
        self.user_id = user_id
        self.keyword_threshold = keyword_threshold
        self.llm_threshold = llm_threshold
        self.use_llm = use_llm
        self.llm_cache: Dict[str, Tuple[bool, Dict]] = {}
        self.agent = ConsolidationAgent(user_id) if use_llm else None
    
    async def find_similar(
        self, 
        candidate: IntelligenceEntity,
        existing: List[IntelligenceEntity]
    ) -> Optional[IntelligenceEntity]:
        """
        Find existing entity similar to candidate.
        
        Returns:
            Most similar existing entity if match found, else None
        """
        # Stage 1: Fast keyword pre-filter
        keyword_matches = self._keyword_prefilter(candidate, existing)
        
        if not keyword_matches:
            logger.debug(f"[CONSOLIDATION] No keyword matches for '{candidate.name}'")
            return None
        
        logger.debug(f"[CONSOLIDATION] {len(keyword_matches)} keyword matches for '{candidate.name}'")
        
        # Stage 2: LLM semantic check (if enabled)
        if self.use_llm:
            for existing_entity in keyword_matches:
                is_similar, llm_result = await self._llm_semantic_check(candidate, existing_entity)
                
                if is_similar:
                    existing_entity._llm_consolidation_guidance = llm_result  # Attach guidance
                    logger.info(
                        f"🤖 [LLM CONSOLIDATION] Match: '{candidate.name}' → '{existing_entity.name}' "
                        f"({llm_result.get('confidence', 0):.0%} confidence)"
                    )
                    return existing_entity
        else:
            # Fallback: Return best keyword match
            return keyword_matches[0] if keyword_matches else None
        
        return None
    
    def _keyword_prefilter(
        self, 
        candidate: IntelligenceEntity,
        existing: List[IntelligenceEntity]
    ) -> List[IntelligenceEntity]:
        """
        Fast Jaccard similarity to narrow candidates for LLM.
        
        Returns:
            List of entities above keyword threshold, sorted by similarity
        """
        candidate_keywords = set(k.lower() for k in candidate.extract_keywords())
        
        if not candidate_keywords:
            return []
        
        matches = []
        
        for entity in existing:
            entity_keywords = set(k.lower() for k in entity.extract_keywords())
            
            if not entity_keywords:
                continue
            
            # Jaccard similarity
            intersection = candidate_keywords & entity_keywords
            union = candidate_keywords | entity_keywords
            similarity = len(intersection) / len(union)
            
            if similarity >= self.keyword_threshold:
                matches.append((similarity, entity))
        
        # Sort by similarity (highest first)
        matches.sort(reverse=True, key=lambda x: x[0])
        
        return [entity for _, entity in matches]
    
    async def _llm_semantic_check(
        self,
        candidate: IntelligenceEntity,
        existing: IntelligenceEntity
    ) -> Tuple[bool, Dict[str, Any]]:
        """
        Use LLM agent to make final similarity decision with consolidation guidance.
        
        Returns:
            (is_duplicate: bool, llm_result: Dict)
        """
        # Check cache first
        cache_key = f"{candidate.entity_id}:{existing.entity_id}"
        if cache_key in self.llm_cache:
            return self.llm_cache[cache_key]
        
        try:
            # Use consolidation agent with user context
            result: ConsolidationResult = await self.agent.check_similarity(
                candidate_name=candidate.name,
                candidate_description=candidate.description,
                candidate_confidence=candidate.confidence,
                candidate_stage=candidate.lifecycle_stage,
                existing_name=existing.name,
                existing_description=existing.description,
                existing_confidence=existing.confidence,
                existing_stage=existing.lifecycle_stage,
                entity_type=candidate.entity_type
            )
            
            # Convert to dict for caching and backward compatibility
            result_dict = result.model_dump()
            is_duplicate = result.is_duplicate and result.confidence >= self.llm_threshold
            
            # Cache decision
            self.llm_cache[cache_key] = (is_duplicate, result_dict)
            
            return is_duplicate, result_dict
            
        except Exception as e:
            logger.error(f"[LLM CONSOLIDATION] Error: {str(e)}", exc_info=True)
            # Fallback to non-duplicate on error
            return False, {"error": str(e)}


class ConsolidationEngine:
    """
    Unified consolidation engine for all intelligence entities.
    
    Handles both crystals and stardust with same logic.
    """
    
    def __init__(
        self,
        keyword_threshold: float = 0.40,
        llm_threshold: float = 0.80,
        use_llm: bool = True
    ):
        """
        Initialize consolidation engine.
        
        Args:
            keyword_threshold: Threshold for keyword matching (0-1)
            llm_threshold: Threshold for LLM similarity (0-1)
            use_llm: Whether to use LLM for semantic checking
        """
        self.keyword_threshold = keyword_threshold
        self.llm_threshold = llm_threshold
        self.use_llm = use_llm
        self._strategies: Dict[str, HybridConsolidationStrategy] = {}
    
    def _get_strategy(self, user_id: str) -> HybridConsolidationStrategy:
        """Get or create strategy for user (with caching)."""
        if user_id not in self._strategies:
            self._strategies[user_id] = HybridConsolidationStrategy(
                user_id=user_id,
                keyword_threshold=self.keyword_threshold,
                llm_threshold=self.llm_threshold,
                use_llm=self.use_llm
            )
        return self._strategies[user_id]
    
    async def consolidate_batch(
        self,
        user_id: str,
        candidates: List[IntelligenceEntity],
        existing: List[IntelligenceEntity]
    ) -> Dict[str, Any]:
        """
        Consolidate batch of candidates with existing entities.
        
        Process:
        1. For each candidate, find similar existing entity
        2. If found, absorb candidate into existing (update)
        3. If not found, mark candidate for creation
        
        Args:
            user_id: User ID for context enrichment
            candidates: New entity candidates
            existing: Existing entities to check against
        
        Returns:
            {
                "created": List[IntelligenceEntity],  # New entities to create
                "updated": List[IntelligenceEntity],  # Existing entities that absorbed others
                "absorbed": List[IntelligenceEntity], # Entities absorbed (don't create)
                "consolidation_rate": float           # % of candidates consolidated
            }
        """
        created = []
        updated = []
        absorbed = []
        
        # Get or create strategy for this user
        strategy = self._get_strategy(user_id)
        
        logger.info(f"[CONSOLIDATION] Processing {len(candidates)} candidates against {len(existing)} existing for user {user_id}")
        
        for candidate in candidates:
            # Find similar existing entity
            similar = await strategy.find_similar(candidate, existing)
            
            if similar:
                # ABSORB candidate into existing
                llm_guidance = getattr(similar, '_llm_consolidation_guidance', None)
                absorbed_entity = similar.absorb(candidate, llm_guidance)
                
                updated.append(absorbed_entity)
                absorbed.append(candidate)
                
                logger.info(
                    f"🔄 [CONSOLIDATION] ABSORBED: '{candidate.name}' → '{similar.name}' "
                    f"(confidence {similar.confidence:.2f} → {absorbed_entity.confidence:.2f})"
                )
            else:
                # CREATE new entity
                created.append(candidate)
                existing.append(candidate)  # Add to existing for subsequent iterations
                
                logger.info(f"✨ [CONSOLIDATION] NEW: '{candidate.name}' (confidence {candidate.confidence:.2f})")
        
        consolidation_rate = len(absorbed) / len(candidates) if candidates else 0.0
        
        logger.info(
            f"[CONSOLIDATION] Complete: {len(created)} created, {len(updated)} updated, "
            f"{len(absorbed)} absorbed ({consolidation_rate:.0%} consolidation rate)"
        )
        
        return {
            "created": created,
            "updated": updated,
            "absorbed": absorbed,
            "consolidation_rate": consolidation_rate
        }


# Global instance for reuse across modules
consolidation_engine = ConsolidationEngine()

