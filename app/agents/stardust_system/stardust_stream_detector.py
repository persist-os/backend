"""
Stardust Stream Detector - Real-time Detection Layer

Intelligent, metadata-based pattern matching on individual shards as they're created.
Creates embryonic stardust with low confidence that gets strengthened by batch detection.

🌟 STREAM LAYER (This file):
- Triggered immediately after shard creation (background job)
- Analyzes individual shards for project signals using METADATA
- **ENFORCES 2 SHARD MINIMUM** - only creates stardust when at least 2 shards have project signals
- Creates weak embryonic stardust (confidence: 0.2-0.45)
- ~5ms processing time per shard
- Zero LLM calls

🧠 INTELLIGENCE UPGRADE:
- Metadata-driven detection (specificity, emotional_weight, etc.)
- No hardcoded keywords - uses shard quality signals
- Adaptive thresholds based on shard metadata
- Project intent scoring using AI-extracted metadata
- Groups similar shards by dimension for coherent stardust formation

🌟 BATCH LAYER (stardust_detector.py):
- Triggered during crystal formation
- Analyzes shard clusters for strong patterns
- **ENFORCES 3 SHARD MINIMUM** - requires 3+ shards for formation
- Creates medium stardust or strengthens existing (confidence: 0.5-0.8)
- ~100ms processing time per cluster
- Zero LLM calls

Together: Progressive stardust evolution from embryo → mature → promoted
"""

import logging
import re
import uuid
from typing import List, Dict, Optional, Set
from datetime import datetime

from app.models.crystal_models import CrystalShard

logger = logging.getLogger(__name__)


class StardustStreamDetector:
    """
    Fast metadata-driven pattern matcher for real-time stardust detection.
    
    Philosophy: High precision, low recall with minimum evidence threshold
    - Only detect STRONG project signals using metadata (fewer false positives)
    - **ENFORCES 2 SHARD MINIMUM** - requires at least 2 shards with project signals
    - Groups similar shards by dimension for coherent stardust formation
    - Create weak embryonic stardust (will strengthen with more evidence)
    - Fast execution (< 5ms per shard)
    
    🧠 INNOVATION: Instead of hardcoded keywords, use rich metadata:
    - very_specific + strong emotional_weight = project passion
    - high confidence + action words = concrete intent
    - recent + detailed = active planning
    """
    
    def __init__(self):
        # Minimum shards required for stardust formation
        self.min_shards_for_formation = 2  # Enforce 2 shard minimum
        
        # Metadata-based thresholds for project detection
        self.project_signal_threshold = 0.6  # Composite metadata score
        
        # Light keyword hints (not hardcoded rules, just hints)
        self.action_hints = {
            "build", "create", "make", "develop", "design", "implement",
            "launch", "start", "begin", "learn", "study", "practice",
            "write", "code", "program", "plan", "organize", "prepare"
        }
        
        self.time_hints = {
            "today", "tomorrow", "week", "month", "soon", "next",
            "planning", "scheduled", "upcoming", "goal", "deadline"
        }
    
    async def detect_from_shards(
        self,
        shards: List[CrystalShard],
        user_id: str
    ) -> List[Dict]:
        """
        Fast detection from newly created shards.
        
        ENFORCES 2 SHARD MINIMUM: Only creates stardust if at least 2 shards have project signals.
        
        Args:
            shards: List of newly created shards
            user_id: User ID
            
        Returns:
            List of embryonic stardust candidates (may be empty)
        """
        # First pass: Collect all shards with project signals
        project_shards = []
        for shard in shards:
            if self._has_project_signal(shard):
                project_shards.append(shard)
        
        # Enforce 2 shard minimum
        if len(project_shards) < self.min_shards_for_formation:
            logger.info(
                f"🌟 [STREAM] Found {len(project_shards)} shards with project signals, "
                f"but need at least {self.min_shards_for_formation} for stardust formation. Skipping."
            )
            return []
        
        logger.info(
            f"🌟 [STREAM] Found {len(project_shards)} shards with project signals "
            f"(minimum {self.min_shards_for_formation} met). Proceeding with formation."
        )
        
        # Group similar shards together (simple grouping by dimension)
        shard_groups = self._group_similar_shards(project_shards)
        
        # Create stardust from groups
        stardust_candidates = []
        for group_key, group_shards in shard_groups.items():
            # Each group must also meet minimum
            if len(group_shards) >= self.min_shards_for_formation:
                stardust_data = await self._create_embryonic_stardust_from_group(
                    group_shards, user_id
                )
                if stardust_data:
                    stardust_candidates.append(stardust_data)
                    logger.info(
                        f"🌟 [STREAM] Embryonic stardust detected: '{stardust_data['name']}' "
                        f"({len(group_shards)} shards, confidence={stardust_data['confidence']:.2f})"
                    )
        
        logger.info(
            f"🌟 [STREAM] Stream detection: {len(stardust_candidates)} embryonic stardust "
            f"from {len(project_shards)} project shards ({len(shards)} total)"
        )
        return stardust_candidates
    
    def _has_project_signal(self, shard: CrystalShard) -> bool:
        """
        Fast METADATA-BASED check: Does this shard show project intent?
        
        NEW APPROACH: Use AI-extracted metadata instead of hardcoded keywords
        
        Strong project signals:
        1. High specificity (very_specific) = concrete plans
        2. Strong emotional weight = passion/care
        3. Action words + time indicators (light hints, not requirements)
        4. High confidence from AI extraction
        
        Returns True if metadata score exceeds threshold
        """
        # Calculate metadata-based project signal score
        score = 0.0
        
        # Signal 1: Specificity (MOST IMPORTANT)
        if shard.specificity == "very_specific":
            score += 0.4  # Very specific = concrete project plans
        elif shard.specificity == "specific":
            score += 0.2
        
        # Signal 2: Emotional Weight
        if shard.emotional_weight == "strong":
            score += 0.2  # Strong emotion = passion
        elif shard.emotional_weight == "mild":
            score += 0.1
        
        # Signal 3: Linguistic Intensity
        if shard.linguistic_intensity == "strong":
            score += 0.15  # Strong language = commitment
        elif shard.linguistic_intensity == "moderate":
            score += 0.08
        
        # Signal 4: Confidence Level
        if shard.confidence_level == "high":
            score += 0.15  # High confidence = reliable
        elif shard.confidence_level == "medium":
            score += 0.08
        
        # Signal 5: Light keyword hints (optional boost, not required)
        text = " ".join([
            shard.exact_quote or "",
            shard.what_it_reveals or "",
            shard.why_significant or ""
        ]).lower()
        
        if len(text) < 20:
            return False  # Too short
        
        has_action_hint = any(word in text for word in self.action_hints)
        has_time_hint = any(word in text for word in self.time_hints)
        
        if has_action_hint and has_time_hint:
            score += 0.15  # Bonus for action + time combo
        elif has_action_hint or has_time_hint:
            score += 0.05  # Small bonus for either
        
        # Decision: Does score exceed threshold?
        exceeds_threshold = score >= self.project_signal_threshold
        
        if exceeds_threshold:
            logger.debug(
                f"🎯 [STREAM] Project signal detected (score={score:.2f}): "
                f"specificity={shard.specificity}, emotion={shard.emotional_weight}, "
                f"confidence={shard.confidence_level}"
            )
        
        return exceeds_threshold
    
    def _group_similar_shards(self, shards: List[CrystalShard]) -> Dict[str, List[CrystalShard]]:
        """
        Group similar shards together for stardust formation.
        
        Simple grouping strategy: Group by dimension (e.g., personal_growth, stress_response).
        More sophisticated clustering could be added later.
        
        Returns:
            Dict mapping group_key to list of shards in that group
        """
        groups = {}
        
        for shard in shards:
            # Use dimension as grouping key (fallback to "general" if no dimension)
            group_key = shard.dimension or "general"
            
            if group_key not in groups:
                groups[group_key] = []
            
            groups[group_key].append(shard)
        
        logger.debug(
            f"🌟 [STREAM] Grouped {len(shards)} shards into {len(groups)} groups: "
            f"{[(k, len(v)) for k, v in groups.items()]}"
        )
        
        return groups
    
    async def _create_embryonic_stardust_from_group(
        self,
        shards: List[CrystalShard],
        user_id: str
    ) -> Optional[Dict]:
        """
        Create embryonic stardust from a group of shards (2+).
        
        Enhanced version that combines metadata from multiple shards.
        
        Returns dict ready for database insertion.
        """
        try:
            # Combine text content from all shards
            all_text = " ".join([
                f"{shard.exact_quote or ''} {shard.what_it_reveals or ''}"
                for shard in shards
            ]).lower()
            
            # Expanded stopwords for better filtering
            stopwords = {
                # Common words
                "this", "that", "these", "those", "then", "than", "them", "they",
                "their", "there", "about", "would", "could", "should", "which",
                "where", "when", "what", "with", "from", "have", "been", "were",
                "will", "want", "need", "make", "made", "like", "just", "into",
                
                # Meta words
                "user", "person", "users", "reveals", "suggests", "indicates",
                "demonstrates", "shows", "might", "perhaps", "possibly",
                
                # Generic actions
                "work", "doing", "going", "getting", "being", "having", "making",
                "taking", "using", "trying", "wanting", "needing", "thinking"
            }
            
            # Extract keywords from combined text
            words = re.findall(r'\b[a-z]{4,}\b', all_text)
            keywords = [w for w in words if w not in stopwords]
            
            # Count frequency and take top keywords
            from collections import Counter
            word_counts = Counter(keywords)
            keywords = [word for word, count in word_counts.most_common(10)]
            
            if not keywords:
                return None
            
            # Try to extract meaningful phrase from the most revealing shard
            most_revealing_shard = max(
                shards,
                key=lambda s: len(s.what_it_reveals or "")
            )
            phrase = self._extract_simple_phrase(
                most_revealing_shard.what_it_reveals or "",
                most_revealing_shard.dimension
            )
            
            if phrase:
                name = phrase
            else:
                # Generate name from keywords + dimension context
                name = self._create_stream_name(keywords, shards[0].dimension)
            
            # Infer domain
            domain = self._quick_domain_inference(all_text)
            
            # Calculate confidence based on METADATA from all shards
            confidence = self._calculate_group_metadata_confidence(shards)
            
            # Estimate complexity from metadata (higher with more shards)
            complexity = self._estimate_group_metadata_complexity(shards)
            
            # Infer time horizon from temporal_context
            time_horizon = self._infer_group_time_horizon(shards)
            
            # Collect all source IDs
            all_source_ids = []
            for shard in shards:
                if shard.source_ids:
                    all_source_ids.extend(shard.source_ids)
            all_source_ids = list(set(all_source_ids))  # Deduplicate
            
            # Generate unique ID
            stardust_id = f"stardust_{uuid.uuid4().hex[:12]}"
            
            # Get best description (longest what_it_reveals)
            descriptions = [
                s.what_it_reveals for s in shards
                if s.what_it_reveals
            ]
            best_description = max(descriptions, key=len) if descriptions else shards[0].exact_quote[:100]
            
            return {
                "stardustId": stardust_id,
                "name": f"{name} Project",
                "description": best_description or "Emerging project potential",
                "confidence": confidence,
                "sourceShardIds": [s.convex_id for s in shards if s.convex_id],
                "keywords": keywords[:10],
                "dimension": shards[0].dimension or "unknown",
                "suggestedProjectName": f"{name} Project",
                "suggestedProjectDescription": best_description or "Project detected from early signals",
                "suggestedDomain": domain,
                "suggestedComplexity": complexity,
                "suggestedTimeHorizon": time_horizon,
                "relatedNoteIds": all_source_ids,
                "relatedConversationIds": [],
                "shardCount": len(shards),
                "evidenceStrength": "moderate" if len(shards) >= 3 else "weak",
                # Include metadata for transparency
                "metadataScore": {
                    "shardCount": len(shards),
                    "avgSpecificity": self._avg_metadata_value(shards, "specificity"),
                    "avgEmotionalWeight": self._avg_metadata_value(shards, "emotional_weight"),
                }
            }
            
        except Exception as e:
            logger.warning(f"⚠️ [STREAM] Failed to create embryonic stardust from group: {str(e)}")
            return None
    
    def _calculate_group_metadata_confidence(self, shards: List[CrystalShard]) -> float:
        """
        Calculate confidence based on group metadata quality.
        
        Multiple shards = higher confidence than single shard.
        """
        confidence = 0.20  # Base for stream detection with 2+ shards (higher than single)
        
        # Boost from shard count
        shard_boost = min(len(shards) * 0.05, 0.15)
        confidence += shard_boost
        
        # Boost from average specificity
        specificity_values = {"very_specific": 0.08, "specific": 0.04, "somewhat_specific": 0.02}
        avg_specificity_boost = sum(
            specificity_values.get(s.specificity, 0) for s in shards
        ) / len(shards)
        confidence += avg_specificity_boost
        
        # Boost from average emotional weight
        emotion_values = {"strong": 0.05, "mild": 0.02, "weak": 0.01}
        avg_emotion_boost = sum(
            emotion_values.get(s.emotional_weight, 0) for s in shards
        ) / len(shards)
        confidence += avg_emotion_boost
        
        # Boost from average linguistic intensity
        intensity_values = {"strong": 0.04, "moderate": 0.02, "mild": 0.01}
        avg_intensity_boost = sum(
            intensity_values.get(s.linguistic_intensity, 0) for s in shards
        ) / len(shards)
        confidence += avg_intensity_boost
        
        return min(confidence, 0.45)  # Cap at 0.45 for stream detection
    
    def _estimate_group_metadata_complexity(self, shards: List[CrystalShard]) -> int:
        """
        Estimate project complexity from group metadata.
        """
        complexity = 3  # Base
        
        # More shards = more complex
        if len(shards) >= 5:
            complexity += 3
        elif len(shards) >= 3:
            complexity += 2
        else:
            complexity += 1
        
        # Average specificity boost
        very_specific_count = sum(1 for s in shards if s.specificity == "very_specific")
        if very_specific_count >= len(shards) / 2:
            complexity += 2
        
        # Strong emotion = potentially ambitious
        strong_emotion_count = sum(1 for s in shards if s.emotional_weight == "strong")
        if strong_emotion_count >= 1:
            complexity += 1
        
        return min(complexity, 10)
    
    def _infer_group_time_horizon(self, shards: List[CrystalShard]) -> str:
        """
        Infer time horizon from group temporal_context metadata.
        """
        temporal_texts = [
            s.temporal_context.lower()
            for s in shards
            if s.temporal_context
        ]
        
        if not temporal_texts:
            return "project"  # Default
        
        combined_temporal = " ".join(temporal_texts)
        
        # Look for time indicators
        if any(word in combined_temporal for word in ["week", "soon", "quick", "sprint", "short"]):
            return "sprint"
        elif any(word in combined_temporal for word in ["year", "long", "ongoing", "lifestyle", "habit"]):
            return "lifestyle"
        elif any(word in combined_temporal for word in ["month", "journey", "term"]):
            return "journey"
        else:
            return "project"
    
    def _avg_metadata_value(self, shards: List[CrystalShard], field: str) -> str:
        """
        Get average/most common metadata value from shards.
        """
        from collections import Counter
        values = [getattr(s, field, None) for s in shards]
        values = [v for v in values if v]  # Filter None
        
        if not values:
            return "unknown"
        
        # Return most common value
        counter = Counter(values)
        return counter.most_common(1)[0][0]
    
    async def _create_embryonic_stardust(
        self,
        shard: CrystalShard,
        user_id: str
    ) -> Optional[Dict]:
        """
        Create embryonic stardust from single shard using metadata-driven extraction.
        
        Returns dict ready for database insertion.
        """
        try:
            # Extract text content
            text = f"{shard.exact_quote or ''} {shard.what_it_reveals or ''}".lower()
            
            # Expanded stopwords for better filtering
            stopwords = {
                # Common words
                "this", "that", "these", "those", "then", "than", "them", "they",
                "their", "there", "about", "would", "could", "should", "which",
                "where", "when", "what", "with", "from", "have", "been", "were",
                "will", "want", "need", "make", "made", "like", "just", "into",
                
                # Meta words
                "user", "person", "users", "reveals", "suggests", "indicates",
                "demonstrates", "shows", "might", "perhaps", "possibly",
                
                # Generic actions
                "work", "doing", "going", "getting", "being", "having", "making",
                "taking", "using", "trying", "wanting", "needing", "thinking"
            }
            
            # Simple keyword extraction
            words = re.findall(r'\b[a-z]{4,}\b', text)
            keywords = [w for w in words if w not in stopwords][:5]
            
            if not keywords:
                return None
            
            # Try to extract meaningful phrase from what_it_reveals
            phrase = self._extract_simple_phrase(shard.what_it_reveals or "", shard.dimension)
            if phrase:
                name = phrase
            else:
                # Generate name from keywords + dimension context
                name = self._create_stream_name(keywords, shard.dimension)
            
            # Infer domain
            domain = self._quick_domain_inference(text)
            
            # Calculate confidence based on METADATA (not fixed 0.2)
            confidence = self._calculate_metadata_confidence(shard)
            
            # Estimate complexity from metadata
            complexity = self._estimate_metadata_complexity(shard)
            
            # Infer time horizon from temporal_context
            time_horizon = self._infer_time_horizon_from_metadata(shard)
            
            # Generate unique ID
            stardust_id = f"stardust_{uuid.uuid4().hex[:12]}"
            
            return {
                "stardustId": stardust_id,
                "name": f"{name} Project",
                "description": shard.what_it_reveals or shard.exact_quote[:100] or "Emerging project potential",
                "confidence": confidence,
                "sourceShardIds": [shard.convex_id] if shard.convex_id else [],
                "keywords": keywords,
                "dimension": shard.dimension or "unknown",
                "suggestedProjectName": f"{name} Project",
                "suggestedProjectDescription": shard.what_it_reveals or "Project detected from early signals",
                "suggestedDomain": domain,
                "suggestedComplexity": complexity,
                "suggestedTimeHorizon": time_horizon,
                "relatedNoteIds": list(shard.source_ids) if shard.source_ids else [],
                "relatedConversationIds": [],
                "shardCount": 1,
                "evidenceStrength": "weak",  # Stream detection always weak initially
                # Include metadata for transparency
                "metadataScore": {
                    "specificity": shard.specificity,
                    "emotionalWeight": shard.emotional_weight,
                    "linguisticIntensity": shard.linguistic_intensity,
                    "confidenceLevel": shard.confidence_level
                }
            }
            
        except Exception as e:
            logger.warning(f"⚠️ [STREAM] Failed to create embryonic stardust: {str(e)}")
            return None
    
    def _calculate_metadata_confidence(self, shard: CrystalShard) -> float:
        """
        Calculate confidence based on shard metadata quality.
        
        Better metadata = higher confidence even for single shard.
        """
        confidence = 0.15  # Base for stream detection
        
        # Boost from specificity
        if shard.specificity == "very_specific":
            confidence += 0.08
        elif shard.specificity == "specific":
            confidence += 0.04
        
        # Boost from emotional weight
        if shard.emotional_weight == "strong":
            confidence += 0.05
        elif shard.emotional_weight == "mild":
            confidence += 0.02
        
        # Boost from linguistic intensity
        if shard.linguistic_intensity == "strong":
            confidence += 0.04
        
        # Boost from AI confidence
        if shard.confidence_level == "high":
            confidence += 0.05
        elif shard.confidence_level == "medium":
            confidence += 0.02
        
        return min(confidence, 0.35)  # Cap at 0.35 for stream detection
    
    def _estimate_metadata_complexity(self, shard: CrystalShard) -> int:
        """
        Estimate project complexity from shard metadata.
        """
        complexity = 3  # Base
        
        # Very specific = more detailed = more complex
        if shard.specificity == "very_specific":
            complexity += 2
        elif shard.specificity == "specific":
            complexity += 1
        
        # Strong emotion = passionate = potentially ambitious
        if shard.emotional_weight == "strong":
            complexity += 1
        
        return min(complexity, 10)
    
    def _infer_time_horizon_from_metadata(self, shard: CrystalShard) -> str:
        """
        Infer time horizon from temporal_context metadata.
        """
        if not shard.temporal_context:
            return "project"  # Default
        
        temporal = shard.temporal_context.lower()
        
        # Look for time indicators in temporal context
        if any(word in temporal for word in ["week", "soon", "quick", "sprint", "short"]):
            return "sprint"
        elif any(word in temporal for word in ["year", "long", "ongoing", "lifestyle", "habit"]):
            return "lifestyle"
        elif any(word in temporal for word in ["month", "journey", "term"]):
            return "journey"
        else:
            return "project"
    
    def _extract_simple_phrase(self, text: str, dimension: Optional[str]) -> Optional[str]:
        """
        Extract meaningful phrase from shard text.
        
        Looks for action patterns like "building X", "learning X", etc.
        """
        if not text or len(text) < 15:
            return None
        
        text = text.lower()
        
        # Simple patterns for single shard
        patterns = [
            (r'building\s+(?:a\s+)?([a-z\s]{8,30})', "Building {}"),
            (r'creating\s+(?:a\s+)?([a-z\s]{8,30})', "Creating {}"),
            (r'learning\s+(?:about\s+)?([a-z\s]{8,30})', "Learning {}"),
            (r'addressing\s+([a-z\s]{8,30})', "Addressing {}"),
            (r'overcoming\s+([a-z\s]{8,30})', "Overcoming {}"),
            (r'working\s+on\s+([a-z\s]{8,30})', "Working on {}"),
        ]
        
        for pattern, template in patterns:
            match = re.search(pattern, text)
            if match:
                concept = match.group(1).strip()
                # Clean and truncate
                concept = re.sub(r'\s+', ' ', concept)
                concept_words = concept.split()[:3]
                concept = ' '.join(w.capitalize() for w in concept_words)
                return template.format(concept)
        
        return None
    
    def _create_stream_name(self, keywords: List[str], dimension: Optional[str]) -> str:
        """
        Create name from keywords for stream detection.
        """
        if not keywords:
            return "Emerging Project"
        
        k1 = keywords[0].capitalize()
        k2 = keywords[1].capitalize() if len(keywords) > 1 else None
        
        # Check for emotion words
        emotion_words = {"fear", "anxiety", "guilt", "shame", "anger", "stress"}
        
        if keywords[0].lower() in emotion_words:
            if dimension == "stress_response":
                return f"Managing {k1}"
            elif dimension == "relationships":
                return f"{k1} in Relationships"
            else:
                return f"Overcoming {k1}"
        
        # Default: combine keywords or use first + dimension
        if k2:
            return f"{k1} & {k2}"
        else:
            # Add dimension context
            if dimension == "stress_response":
                return f"{k1} Management"
            elif dimension == "relationships":
                return f"{k1} in Relationships"
            elif dimension == "personal_growth":
                return f"{k1} Growth"
            else:
                return f"{k1} Initiative"
    
    def _quick_domain_inference(self, text: str) -> str:
        """Fast domain detection from text."""
        # Simple keyword matching
        if any(w in text for w in ["guitar", "music", "instrument", "song"]):
            return "creative"
        elif any(w in text for w in ["code", "website", "app", "program", "software"]):
            return "technical"
        elif any(w in text for w in ["business", "startup", "company", "product"]):
            return "business"
        elif any(w in text for w in ["learn", "course", "study", "tutorial", "practice"]):
            return "skill_development"
        elif any(w in text for w in ["fitness", "workout", "health", "exercise"]):
            return "personal"
        elif any(w in text for w in ["write", "book", "article", "blog"]):
            return "creative"
        else:
            return "skill_development"  # Default
    
    async def strengthen_existing_stardust(
        self,
        existing_stardust: Dict,
        new_shard: CrystalShard
    ) -> Optional[Dict]:
        """
        Strengthen existing embryonic stardust with new evidence.
        
        Called when a new shard matches an existing stardust pattern.
        Returns updates to apply to the stardust.
        """
        # Add shard to sources
        existing_shards = set(existing_stardust.get("sourceShardIds", []))
        if new_shard.convex_id:
            existing_shards.add(new_shard.convex_id)
        
        # Increment confidence slightly
        old_confidence = existing_stardust.get("confidence", 0.2)
        new_confidence = min(old_confidence + 0.1, 0.45)  # Cap at 0.45 for stream
        
        # Update lifecycle if confidence increased
        lifecycle_stage = "embryo"
        if new_confidence >= 0.35:
            lifecycle_stage = "juvenile"
        
        return {
            "sourceShardIds": list(existing_shards),
            "shardCount": len(existing_shards),
            "confidence": new_confidence,
            "lifecycleStage": lifecycle_stage,
            "updatedAt": datetime.now().timestamp(),
        }


# Global instance
stardust_stream_detector = StardustStreamDetector()

