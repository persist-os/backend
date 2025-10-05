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
            crystals = crystals_response.get("data", [])
            
            if not crystals:
                logger.info(f"[ANALYZER] No crystals found for user {user_id}")
                return IntelligenceAnalysisResult(
                    crystals_analyzed=0,
                    relationships_found=0,
                    contradictions_found=0,
                    health_scores_updated=0,
                    success=True,
                    details={"message": "No crystals to analyze"}
                )
            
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


# Global analyzer instance
crystal_analyzer = CrystalIntelligenceAnalyzer()
