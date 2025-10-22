"""
Crystal Intelligence Analyzer

Performs intelligent analysis of crystals including:
- Relationship detection via vector similarity
- Contradiction analysis
- Health scoring
- Lifecycle recommendations

Reuses existing embedding_service and vector_search_service for efficiency.
"""

import logging
import asyncio
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime

from app.agents.shared_services.vector_search_service import vector_search_service, VectorSearchRequest
from app.agents.shared_services.embedding_service import embedding_service
from app.convex_toolkit.api.crystal_convex import get_crystals, get_shards
from app.convex_toolkit.api.intelligence_convex import update_crystal_intelligence
from app.agents.persona_crystallization.crystal_intelligence.contradiction_detector import detect_contradictions

logger = logging.getLogger(__name__)


@dataclass
class IntelligenceAnalysisResult:
    """Result of crystal crystal_intelligence analysis."""
    crystals_analyzed: int
    relationships_found: int
    contradictions_found: int
    health_scores_updated: int
    success: bool
    error: Optional[str] = None
    details: Optional[Dict[str, Any]] = None


class CrystalIntelligenceAnalyzer:
    """
    Core crystal_intelligence analyzer for crystals.
    
    Performs smart incremental analysis using vector similarity and
    pattern detection to maintain crystal health and relationships.
    """
    
    def __init__(self):
        self.vector_service = vector_search_service
        self.embedding_service = embedding_service
        
    async def analyze_user_crystals(
        self,
        user_id: str,
        job_type: str = "standard_analysis",
        analysis_depth: str = "standard",
        crystal_ids: Optional[List[str]] = None
    ) -> IntelligenceAnalysisResult:
        """
        Analyze crystals for a user.
        
        Args:
            user_id: User ID to analyze
            job_type: Type of analysis ("quick_update", "standard_analysis", "deep_analysis")
            analysis_depth: Depth of analysis
            crystal_ids: Optional list of specific crystals to analyze (defaults to all)
            
        Returns:
            IntelligenceAnalysisResult with analysis results
        """
        try:
            logger.info(f"[ANALYZER] Starting {job_type} for user {user_id}")
            
            # Step 1: Fetch user's crystals
            crystals_response = await get_crystals(user_id, limit=100)
            
            if not crystals_response.get("success"):
                return IntelligenceAnalysisResult(
                    crystals_analyzed=0,
                    relationships_found=0,
                    contradictions_found=0,
                    health_scores_updated=0,
                    success=False,
                    error="Failed to fetch crystals"
                )
            
            # get_crystals already flattens the response, so data is directly accessible
            all_crystals = crystals_response.get("data", [])
            
            # CRITICAL: Filter out project seeds from intelligence analysis
            # Project seeds have their own lifecycle and should not be analyzed with persona crystals
            crystals = [c for c in all_crystals if c.get("crystal_type") != "project_seed"]
            seeds_excluded = len(all_crystals) - len(crystals)
            
            logger.info(f"[ANALYZER] Analyzing {len(crystals)} PERSONA crystals for user {user_id}")
            if seeds_excluded > 0:
                logger.info(f"   (Excluded {seeds_excluded} project seeds from analysis)")
            
            if not crystals:
                logger.info(f"[ANALYZER] No persona crystals found for user {user_id}")
                return IntelligenceAnalysisResult(
                    crystals_analyzed=0,
                    relationships_found=0,
                    contradictions_found=0,
                    health_scores_updated=0,
                    success=True,
                    details={"message": "No persona crystals to analyze", "seeds_excluded": seeds_excluded}
                )
            
            # Step 1.5: Cleanup emergency crystals (legacy artifacts)
            emergency_crystals = [c for c in crystals if c.get("crystal_id", "").startswith("emergency_")]
            if emergency_crystals:
                logger.warning(f"🧹 [ANALYZER] Found {len(emergency_crystals)} emergency crystals - cleaning up")
                await self._cleanup_emergency_crystals(user_id, emergency_crystals)
                # Refresh crystals list after cleanup
                crystals = [c for c in crystals if not c.get("crystal_id", "").startswith("emergency_")]
            
            # Step 1.6: Deduplicate crystals (exact + semantic duplicates)
            duplicates_found = await self._detect_and_merge_duplicates(user_id, crystals)
            if duplicates_found > 0:
                # Refresh crystals list after deduplication
                crystals_response = await get_crystals(user_id, limit=100)
                all_crystals_refreshed = crystals_response.get("data", [])
                
                # CRITICAL: Reapply filters after refresh (project seeds, emergency crystals)
                crystals = [c for c in all_crystals_refreshed if c.get("crystal_type") != "project_seed"]
                crystals = [c for c in crystals if not c.get("crystal_id", "").startswith("emergency_")]
                
                logger.info(f"[ANALYZER] Refreshed: {len(crystals)} persona crystals after dedup")
            
            # Filter to specific crystals if provided
            if crystal_ids:
                crystals = [c for c in crystals if c.get("_id") in crystal_ids]
            
            logger.info(f"[ANALYZER] Analyzing {len(crystals)} crystals")
            
            # Step 2: Perform analysis based on job type
            if job_type == "quick_update":
                result = await self._quick_update_analysis(user_id, crystals)
            elif job_type == "deep_analysis":
                result = await self._deep_analysis(user_id, crystals)
            else:  # standard_analysis
                result = await self._standard_analysis(user_id, crystals)
            
            logger.info(
                f"[ANALYZER] Complete: {result.crystals_analyzed} analyzed, "
                f"{result.relationships_found} relationships, "
                f"{result.contradictions_found} contradictions"
            )
            
            return result
            
        except Exception as e:
            logger.error(f"[ANALYZER] Analysis failed for user {user_id}: {e}")
            return IntelligenceAnalysisResult(
                crystals_analyzed=0,
                relationships_found=0,
                contradictions_found=0,
                health_scores_updated=0,
                success=False,
                error=str(e)
            )
    
    async def _quick_update_analysis(
        self,
        user_id: str,
        crystals: List[Dict[str, Any]]
    ) -> IntelligenceAnalysisResult:
        """Quick update - just refresh usage stats and basic health scores."""
        try:
            updated_count = 0
            
            for crystal in crystals:
                crystal_id = crystal.get("_id")
                if not crystal_id:
                    continue
                
                # Simple health score based on existing data
                health_score = await self._compute_basic_health_score(crystal)
                
                # Update crystal_intelligence state
                now_ms = int(datetime.now().timestamp() * 1000)
                await update_crystal_intelligence(
                    user_id=user_id,
                    crystal_id=crystal_id,
                    intelligence_data={
                        "usage": {
                            "last_retrieved": now_ms,
                        },
                        "health": {
                            "overall_score": health_score,
                            "last_computed": now_ms,
                        },
                        "lifecycle": {
                            "review_priority": "low",
                            "archival_candidate": False,
                        }
                    },
                    analysis_depth="quick"
                )
                
                updated_count += 1
            
            return IntelligenceAnalysisResult(
                crystals_analyzed=len(crystals),
                relationships_found=0,
                contradictions_found=0,
                health_scores_updated=updated_count,
                success=True
            )
            
        except Exception as e:
            logger.error(f"[ANALYZER] Quick update failed: {e}")
            return IntelligenceAnalysisResult(
                crystals_analyzed=0,
                relationships_found=0,
                contradictions_found=0,
                health_scores_updated=0,
                success=False,
                error=str(e)
            )
    
    async def _standard_analysis(
        self,
        user_id: str,
        crystals: List[Dict[str, Any]]
    ) -> IntelligenceAnalysisResult:
        """Standard analysis - relationships + health scores + heuristic contradictions."""
        try:
            relationships_found = 0
            updated_count = 0
            
            # Detect contradictions (heuristic mode for standard)
            contradictions = await detect_contradictions(
                user_id=user_id,
                crystals=crystals,
                analysis_depth="standard"
            )
            
            # Store contradictions in crystal intelligence
            await self._store_contradictions(user_id, contradictions)
            
            # Analyze each crystal
            for crystal in crystals:
                crystal_id = crystal.get("_id")
                crystal_name = crystal.get("name", "Unknown")
                
                if not crystal_id:
                    continue
                
                logger.debug(f"[ANALYZER] Analyzing crystal: {crystal_name}")
                
                # Find related crystals via vector similarity
                related = await self._find_related_crystals(
                    user_id, crystal, crystals, limit=5
                )
                
                # Compute health score
                health_score = await self._compute_comprehensive_health_score(
                    crystal, related
                )
                
                # Determine review priority
                review_priority = await self._determine_review_priority(
                    crystal, health_score, related
                )
                
                # Update crystal_intelligence
                now_ms = int(datetime.now().timestamp() * 1000)
                await update_crystal_intelligence(
                    user_id=user_id,
                    crystal_id=crystal_id,
                    intelligence_data={
                        "usage": {
                            "last_retrieved": now_ms,
                        },
                        "relationships": {
                            "related_crystal_ids": [r["id"] for r in related],
                            "relationship_scores": {r["id"]: r["score"] for r in related},
                        },
                        "health": {
                            "overall_score": health_score,
                            "last_computed": now_ms,
                        },
                        "lifecycle": {
                            "review_priority": review_priority,
                            "archival_candidate": health_score < 0.3,
                        }
                    },
                    analysis_depth="standard"
                )
                
                relationships_found += len(related)
                updated_count += 1
            
            return IntelligenceAnalysisResult(
                crystals_analyzed=len(crystals),
                relationships_found=relationships_found,
                contradictions_found=len(contradictions),
                health_scores_updated=updated_count,
                success=True
            )
            
        except Exception as e:
            logger.error(f"[ANALYZER] Standard analysis failed: {e}")
            return IntelligenceAnalysisResult(
                crystals_analyzed=0,
                relationships_found=0,
                contradictions_found=0,
                health_scores_updated=0,
                success=False,
                error=str(e)
            )
    
    async def _deep_analysis(
        self,
        user_id: str,
        crystals: List[Dict[str, Any]]
    ) -> IntelligenceAnalysisResult:
        """Deep analysis - full relationship detection + LLM contradiction analysis."""
        try:
            relationships_found = 0
            updated_count = 0
            
            # Detect contradictions (deep mode with LLM)
            contradictions = await detect_contradictions(
                user_id=user_id,
                crystals=crystals,
                analysis_depth="deep"
            )
            
            # Store contradictions in crystal intelligence
            await self._store_contradictions(user_id, contradictions)
            
            # Analyze each crystal (same as standard)
            for crystal in crystals:
                crystal_id = crystal.get("_id")
                crystal_name = crystal.get("name", "Unknown")
                
                if not crystal_id:
                    continue
                
                logger.debug(f"[ANALYZER] Analyzing crystal: {crystal_name}")
                
                # Find related crystals via vector similarity
                related = await self._find_related_crystals(
                    user_id, crystal, crystals, limit=5
                )
                
                # Compute health score
                health_score = await self._compute_comprehensive_health_score(
                    crystal, related
                )
                
                # Determine review priority
                review_priority = await self._determine_review_priority(
                    crystal, health_score, related
                )
                
                # Update crystal_intelligence
                now_ms = int(datetime.now().timestamp() * 1000)
                await update_crystal_intelligence(
                    user_id=user_id,
                    crystal_id=crystal_id,
                    intelligence_data={
                        "usage": {
                            "last_retrieved": now_ms,
                        },
                        "relationships": {
                            "related_crystal_ids": [r["id"] for r in related],
                            "relationship_scores": {r["id"]: r["score"] for r in related},
                        },
                        "health": {
                            "overall_score": health_score,
                            "last_computed": now_ms,
                        },
                        "lifecycle": {
                            "review_priority": review_priority,
                            "archival_candidate": health_score < 0.3,
                        }
                    },
                    analysis_depth="deep"
                )
                
                relationships_found += len(related)
                updated_count += 1
            
            return IntelligenceAnalysisResult(
                crystals_analyzed=len(crystals),
                relationships_found=relationships_found,
                contradictions_found=len(contradictions),
                health_scores_updated=updated_count,
                success=True
            )
            
        except Exception as e:
            logger.error(f"[ANALYZER] Deep analysis failed: {e}")
            return IntelligenceAnalysisResult(
                crystals_analyzed=0,
                relationships_found=0,
                contradictions_found=0,
                health_scores_updated=0,
                success=False,
                error=str(e)
            )
    
    async def _find_related_crystals(
        self,
        user_id: str,
        crystal: Dict[str, Any],
        all_crystals: List[Dict[str, Any]],
        limit: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Find related crystals using vector similarity.
        
        Searches for crystals with similar content/patterns.
        """
        try:
            crystal_content = self._extract_crystal_content(crystal)
            
            if not crystal_content:
                return []
            
            # Use vector search to find similar crystals
            search_request = VectorSearchRequest(
                query=crystal_content,
                user_id=user_id,
                content_types=["crystal"],
                limit=limit + 1,  # +1 to account for finding itself
                threshold=0.7
            )
            
            results = await self.vector_service.search_similar_content(search_request)
            
            # Filter out the crystal itself and format results
            related = []
            for result in results:
                if result.content_id != crystal.get("_id"):
                    related.append({
                        "id": result.content_id,
                        "name": result.title,
                        "score": result.score,
                        "type": "similar_content"
                    })
            
            return related[:limit]
            
        except Exception as e:
            logger.debug(f"[ANALYZER] Failed to find related crystals: {e}")
            return []
    
    def _extract_crystal_content(self, crystal: Dict[str, Any]) -> str:
        """Extract searchable content from crystal."""
        name = crystal.get("name", "")
        description = crystal.get("description", "")
        pattern_type = crystal.get("pattern_type", "")
        
        # Combine crystal data into searchable text
        content_parts = [name, description, pattern_type]
        content = " ".join(filter(None, content_parts))
        
        return content.strip()
    
    async def _compute_basic_health_score(self, crystal: Dict[str, Any]) -> float:
        """Compute basic health score (0-1) based on crystal metadata."""
        score = 1.0
        
        # Reduce score if missing description
        if not crystal.get("description"):
            score -= 0.2
        
        # Reduce score if very old (assuming timestamp in ms)
        created_at = crystal.get("createdAt", 0)
        if created_at:
            age_days = (datetime.now().timestamp() * 1000 - created_at) / (1000 * 60 * 60 * 24)
            if age_days > 90:  # Older than 90 days
                score -= 0.1
        
        return max(0.0, min(1.0, score))
    
    async def _compute_comprehensive_health_score(
        self,
        crystal: Dict[str, Any],
        related_crystals: List[Dict[str, Any]]
    ) -> float:
        """Compute comprehensive health score including relationships."""
        base_score = await self._compute_basic_health_score(crystal)
        
        # Boost score if crystal has strong relationships
        if len(related_crystals) >= 3:
            base_score += 0.1
        
        # Boost if relationships are strong
        avg_relationship_score = sum(r["score"] for r in related_crystals) / max(len(related_crystals), 1)
        if avg_relationship_score > 0.8:
            base_score += 0.1
        
        return max(0.0, min(1.0, base_score))
    
    async def _determine_review_priority(
        self,
        crystal: Dict[str, Any],
        health_score: float,
        related_crystals: List[Dict[str, Any]]
    ) -> str:
        """Determine review priority for a crystal."""
        # Critical if health score is very low
        if health_score < 0.3:
            return "critical"
        
        # High if health score is low
        if health_score < 0.6:
            return "high"
        
        # Medium if few relationships
        if len(related_crystals) < 2:
            return "medium"
        
        # Low otherwise
        return "low"
    
    async def _store_contradictions(
        self,
        user_id: str,
        contradictions: List[Any]  # List[ContradictionResult]
    ):
        """Store detected contradictions in crystal intelligence data."""
        if not contradictions:
            return
        
        try:
            # Group contradictions by crystal
            by_crystal = {}
            for contra in contradictions:
                id1 = contra.crystal1_id
                id2 = contra.crystal2_id
                
                if id1 not in by_crystal:
                    by_crystal[id1] = []
                if id2 not in by_crystal:
                    by_crystal[id2] = []
                
                by_crystal[id1].append({
                    "conflicting_crystal_id": id2,
                    "confidence": contra.confidence,
                    "reason": contra.reason,
                    "method": contra.detection_method
                })
                
                by_crystal[id2].append({
                    "conflicting_crystal_id": id1,
                    "confidence": contra.confidence,
                    "reason": contra.reason,
                    "method": contra.detection_method
                })
            
            # Update each crystal with its contradictions
            now_ms = int(datetime.now().timestamp() * 1000)
            for crystal_id, conflicts in by_crystal.items():
                await update_crystal_intelligence(
                    user_id=user_id,
                    crystal_id=crystal_id,
                    intelligence_data={
                        "contradictions": {
                            "detected": conflicts,
                            "last_checked": now_ms,
                            "count": len(conflicts)
                        }
                    },
                    analysis_depth="standard"
                )
            
            logger.info(f"[ANALYZER] Stored {len(contradictions)} contradictions across {len(by_crystal)} crystals")
            
        except Exception as e:
            logger.error(f"[ANALYZER] Failed to store contradictions: {e}", exc_info=True)
    
    async def _cleanup_emergency_crystals(self, user_id: str, emergency_crystals: List[Dict[str, Any]]):
        """
        Clean up emergency crystals (legacy artifacts from old fallback system).
        
        Strategy:
        1. Delete if very low quality (< 3 shards, weak evidence)
        2. Otherwise, convert to normal crystals by fixing the ID
        """
        from app.convex_toolkit.api.crystal_convex import delete_crystal_and_release_shards_atomic, update_crystal_with_shards_atomic
        
        deleted = 0
        converted = 0
        
        for crystal in emergency_crystals:
            try:
                # CRITICAL: Use _id for Convex operations, crystal_id is just for logging
                convex_id = crystal.get("_id")
                crystal_id_string = crystal.get("crystal_id", "")  # For logging only
                shard_count = len(crystal.get("shardIds", []))
                evidence = crystal.get("evidence_strength", "weak")
                
                # Validate Convex ID before operations
                if not convex_id:
                    logger.error(f"[CLEANUP] Cannot process emergency crystal '{crystal.get('name')}': missing Convex ID (_id)")
                    continue
                
                # Delete if very low quality
                if shard_count < 3 and evidence == "weak":
                    logger.info(f"🗑️  [CLEANUP] Deleting low-quality emergency crystal: '{crystal.get('name')}' ({shard_count} shards)")
                    result = await delete_crystal_and_release_shards_atomic(convex_id, release_shards=True)
                    if result.get("success"):
                        deleted += 1
                else:
                    # Convert to normal crystal by generating proper ID
                    logger.info(f"🔧 [CLEANUP] Converting emergency crystal to normal: '{crystal.get('name')}' ({shard_count} shards)")
                    # Let Convex generate a new ID by clearing the emergency one
                    update_data = {"crystal_id": ""}
                    result = await update_crystal_with_shards_atomic(convex_id, updates=update_data)
                    if result.get("success"):
                        converted += 1
                        
            except Exception as e:
                logger.error(f"[CLEANUP] Failed to cleanup emergency crystal {crystal_id_string}: {e}")
        
        logger.info(f"✅ [CLEANUP] Emergency crystals: {deleted} deleted, {converted} converted")
    
    async def _detect_and_merge_duplicates(self, user_id: str, crystals: List[Dict[str, Any]]) -> int:
        """
        Detect and merge duplicate crystals with graduated pressure.
        
        Graduated pressure based on crystal count:
        - 0-10 crystals: Only exact duplicates (70% overlap)
        - 11-13 crystals: Moderate merging (60% overlap, 0.65+ similarity)
        - 14+ crystals: Aggressive merging (50% overlap, 0.55+ similarity)
        
        Checks for:
        1. Identical shard sets (exact duplicates)
        2. Identical or very similar names
        3. Same dimension + high semantic/shard similarity (graduated)
        
        Returns: Number of duplicates merged
        """
        from app.convex_toolkit.api.crystal_convex import delete_crystal_and_release_shards_atomic, update_crystal_with_shards_atomic
        from app.agents.persona_crystallization.crystal_intelligence.crystal_evolution import crystal_evolution_tracker
        from app.models.crystal_models import Crystal
        from app.agents.persona_crystallization.crystal_config import get_config
        from app.agents.persona_crystallization.crystal_formation.crystal_matching import crystal_matcher
        
        if len(crystals) < 2:
            return 0
        
        crystal_count = len(crystals)
        config = get_config()
        max_limit = config.max_crystals_per_user
        
        # Graduated pressure thresholds
        if crystal_count >= max_limit - 1:  # 14+ crystals (at or near limit)
            overlap_threshold = 0.50
            similarity_threshold = 0.55
            pressure_mode = "aggressive"
        elif crystal_count >= max_limit - 4:  # 11-13 crystals (approaching limit)
            overlap_threshold = 0.60
            similarity_threshold = 0.65
            pressure_mode = "moderate"
        else:  # 0-10 crystals (plenty of room)
            overlap_threshold = 0.70
            similarity_threshold = 0.75
            pressure_mode = "conservative"
        
        logger.info(f"🔄 [CONSOLIDATION] Mode: {pressure_mode} | Count: {crystal_count}/{max_limit} | Thresholds: overlap={overlap_threshold:.0%}, similarity={similarity_threshold:.0%}")
        
        merged_count = 0
        crystals_to_skip = set()  # Track crystals we've already processed
        
        for i, crystal_a in enumerate(crystals):
            if crystal_a.get("_id") in crystals_to_skip:
                continue
                
            crystal_a_shards = set(crystal_a.get("shardIds", []))
            crystal_a_name = crystal_a.get("name", "").lower().strip()
            crystal_a_dimension = crystal_a.get("dimension", "")
            
            for crystal_b in crystals[i+1:]:
                if crystal_b.get("_id") in crystals_to_skip:
                    continue
                    
                crystal_b_shards = set(crystal_b.get("shardIds", []))
                crystal_b_name = crystal_b.get("name", "").lower().strip()
                crystal_b_dimension = crystal_b.get("dimension", "")
                
                is_duplicate = False
                duplicate_reason = ""
                
                # Check 1: Identical shard sets (exact duplicate)
                if crystal_a_shards and crystal_b_shards and crystal_a_shards == crystal_b_shards:
                    is_duplicate = True
                    duplicate_reason = "identical shard sets"
                    logger.warning(f"🔍 [DEDUP] Exact duplicate found: '{crystal_a.get('name')}' == '{crystal_b.get('name')}' (same shards)")
                
                # Check 2: Identical names (likely duplicate)
                elif crystal_a_name == crystal_b_name and crystal_a_name:
                    is_duplicate = True
                    duplicate_reason = "identical names"
                    logger.warning(f"🔍 [DEDUP] Name duplicate found: '{crystal_a.get('name')}' == '{crystal_b.get('name')}'")
                
                # Check 3: High shard overlap in same dimension (graduated threshold)
                elif crystal_a_dimension == crystal_b_dimension and crystal_a_shards and crystal_b_shards:
                    overlap = len(crystal_a_shards.intersection(crystal_b_shards))
                    total_unique = len(crystal_a_shards.union(crystal_b_shards))
                    overlap_pct = overlap / total_unique if total_unique > 0 else 0
                    
                    if overlap_pct > overlap_threshold:  # Graduated threshold based on crystal count
                        is_duplicate = True
                        duplicate_reason = f"{overlap_threshold:.0%}+ shard overlap in same dimension ({overlap_pct:.0%})"
                        logger.warning(f"🔍 [CONSOLIDATION:{pressure_mode.upper()}] Overlap match: '{crystal_a.get('name')}' ↔ '{crystal_b.get('name')}' ({overlap_pct:.0%} overlap)")
                
                # Check 4: High semantic similarity in same dimension (only in moderate/aggressive mode)
                elif pressure_mode != "conservative" and crystal_a_dimension == crystal_b_dimension:
                    try:
                        # Convert to Crystal objects for semantic comparison
                        crystal_a_obj = Crystal(**{
                            'crystal_id': crystal_a.get('_id', ''),
                            'name': crystal_a.get('name', ''),
                            'core_insight': crystal_a.get('core_insight', ''),
                            'dimension': crystal_a.get('dimension', ''),
                            'crystal_type': crystal_a.get('crystal_type', 'behavioral_pattern')
                        })
                        crystal_b_obj = Crystal(**{
                            'crystal_id': crystal_b.get('_id', ''),
                            'name': crystal_b.get('name', ''),
                            'core_insight': crystal_b.get('core_insight', ''),
                            'dimension': crystal_b.get('dimension', ''),
                            'crystal_type': crystal_b.get('crystal_type', 'behavioral_pattern')
                        })
                        
                        # Use crystal_matcher to calculate semantic similarity
                        similarity_score = crystal_matcher._text_similarity(
                            crystal_a.get('core_insight', ''), 
                            crystal_b.get('core_insight', '')
                        )
                        
                        if similarity_score >= similarity_threshold:
                            is_duplicate = True
                            duplicate_reason = f"high semantic similarity ({similarity_score:.0%})"
                            logger.warning(f"🔍 [CONSOLIDATION:{pressure_mode.upper()}] Semantic match: '{crystal_a.get('name')}' ↔ '{crystal_b.get('name')}' ({similarity_score:.0%} similarity)")
                    except Exception as sem_error:
                        logger.debug(f"Semantic similarity check failed: {sem_error}")
                
                # Merge duplicates intelligently
                if is_duplicate:
                    try:
                        # Keep the one with more evidence/shards, delete the weaker
                        keep_crystal = crystal_a if len(crystal_a_shards) >= len(crystal_b_shards) else crystal_b
                        delete_crystal_data = crystal_b if keep_crystal == crystal_a else crystal_a
                        
                        # CRITICAL: Use _id (Convex document ID), not crystal_id (string field)
                        # The atomic functions require v.id("crystals"), not v.string()
                        keep_id = keep_crystal.get("_id")
                        delete_id = delete_crystal_data.get("_id")
                        
                        # Validate both IDs exist before proceeding
                        if not keep_id or not delete_id:
                            logger.error(f"[DEDUP] Cannot merge: missing Convex IDs (keep={keep_id}, delete={delete_id})")
                            continue
                        
                        # Get shards to merge from the crystal being deleted
                        shards_to_add = list(delete_crystal_data.get("shardIds", []))
                        observation_count = keep_crystal.get("observation_count", 0) + delete_crystal_data.get("observation_count", 0)
                        
                        logger.info(f"🔀 [CONSOLIDATION:{pressure_mode.upper()}] Merging '{delete_crystal_data.get('name')}' → '{keep_crystal.get('name')}' ({duplicate_reason})")
                        
                        # Atomically update keeper with shards from deleted crystal
                        await update_crystal_with_shards_atomic(
                            crystal_id=keep_id,
                            updates={"observation_count": observation_count},
                            add_shard_ids=shards_to_add
                        )
                        
                        # Delete the duplicate (release shards so they can be added to keeper)
                        await delete_crystal_and_release_shards_atomic(delete_id, release_shards=True)
                        
                        # Track deleted crystal to skip in future iterations
                        crystals_to_skip.add(delete_id)
                        merged_count += 1
                        
                    except Exception as e:
                        logger.error(f"[CONSOLIDATION] Failed to merge: {e}")
        
        if merged_count > 0:
            logger.info(f"✅ [CONSOLIDATION:{pressure_mode.upper()}] Merged {merged_count} crystals | Final count: {crystal_count - merged_count}/{max_limit}")
        else:
            logger.debug(f"[CONSOLIDATION:{pressure_mode.upper()}] No merges needed | Count: {crystal_count}/{max_limit}")
        
        return merged_count


# Global analyzer instance
crystal_analyzer = CrystalIntelligenceAnalyzer()
