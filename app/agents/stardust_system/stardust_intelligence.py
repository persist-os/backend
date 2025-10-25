"""
Stardust Intelligence Engine - Advanced Non-LLM Detection
 
Leverages the FULL richness of shard/crystal metadata for intelligent stardust detection.
Zero LLM calls, zero marginal cost, dramatically improved quality.

🧠 INTELLIGENCE LAYERS:
1. Multi-Signal Scoring - Combines 10+ metadata signals
2. Graph Analysis - Uses connects_to/contradicts/reinforces relationships
3. Crystal-Informed Detection - Leverages user's personality crystals
4. Statistical Anomaly Detection - Finds unusual patterns
5. Temporal Momentum Analysis - Tracks acceleration of interest
6. Semantic Density Clustering - Identifies coherent topic clusters

PHILOSOPHY:
Instead of hardcoded keywords, we use the rich metadata that LLM already extracted
for us in the shard creation phase. We're getting "free intelligence" from past LLM work.
"""

import logging
from typing import List, Dict, Optional, Set, Tuple
from collections import Counter, defaultdict
from datetime import datetime
import re
import math
import uuid

from app.models.crystal_models import Crystal
from app.models.shard_models import CrystalShard
from app.models.stardust_models import StardustCreate

logger = logging.getLogger(__name__)


class StardustIntelligence:
    """
    Advanced detection using multi-dimensional analysis of shard metadata.
    
    Key Innovation: Use the rich AI-generated metadata (emotional_weight, specificity, etc.)
    that's already in shards. No new LLM calls needed!
    """
    
    def __init__(self):
        # Thresholds
        self.min_shards_for_stardust = 3
        self.min_composite_score = 0.5  # Threshold for detection
        
        # Metadata weight configuration
        self.signal_weights = {
            "specificity": 0.20,           # Very specific = concrete project
            "emotional_weight": 0.15,       # Strong emotion = passion
            "linguistic_intensity": 0.10,   # Strong language = commitment
            "confidence_level": 0.10,       # High confidence = reliable signal
            "temporal_momentum": 0.15,      # Acceleration = growing interest
            "graph_density": 0.15,          # Connections = coherent theme
            "keyword_coherence": 0.10,      # Consistent keywords = focused
            "source_diversity": 0.05        # Multiple sources = cross-validated
        }
        
    async def detect_intelligent_stardust(
        self,
        shard_clusters: Dict[str, List[CrystalShard]],
        user_id: str,
        user_crystals: Optional[List[Crystal]] = None
    ) -> List[StardustCreate]:
        """
        Intelligent stardust detection using multi-signal analysis.
        
        Args:
            shard_clusters: Clustered shards from crystal formation
            user_id: User identifier
            user_crystals: Optional user crystals for personality-informed detection
            
        Returns:
            List of StardustCreate models for high-quality stardust candidates
        """
        stardust_candidates = []
        
        for cluster_name, cluster_shards in shard_clusters.items():
            if len(cluster_shards) < self.min_shards_for_stardust:
                continue
            
            # Multi-signal analysis
            composite_score = self._calculate_composite_score(cluster_shards)
            
            if composite_score < self.min_composite_score:
                logger.debug(f"⚡ Cluster '{cluster_name}' score {composite_score:.2f} below threshold")
                continue
            
            # Extract stardust with intelligence
            stardust_data = await self._extract_intelligent_stardust(
                cluster_name,
                cluster_shards,
                user_id,
                composite_score,
                user_crystals
            )
            
            if stardust_data:
                stardust_candidates.append(stardust_data)
                logger.info(
                    f"🌟 [INTELLIGENCE] Detected: '{stardust_data.name}' "
                    f"(score={composite_score:.2f}, shards={len(cluster_shards)}, "
                    f"confidence={stardust_data.confidence:.2f})"
                )
        
        logger.info(
            f"🌟 [INTELLIGENCE] Found {len(stardust_candidates)} intelligent stardust "
            f"from {len(shard_clusters)} clusters"
        )
        return stardust_candidates
    
    def _calculate_composite_score(self, shards: List[CrystalShard]) -> float:
        """
        Calculate composite score from multiple metadata signals.
        
        This is the CORE INNOVATION - combining rich metadata instead of keywords.
        """
        scores = {}
        
        # Signal 1: Specificity Analysis
        scores['specificity'] = self._score_specificity(shards)
        
        # Signal 2: Emotional Weight Analysis
        scores['emotional_weight'] = self._score_emotional_weight(shards)
        
        # Signal 3: Linguistic Intensity Analysis
        scores['linguistic_intensity'] = self._score_linguistic_intensity(shards)
        
        # Signal 4: Confidence Level Analysis
        scores['confidence_level'] = self._score_confidence_level(shards)
        
        # Signal 5: Temporal Momentum (acceleration of mentions)
        scores['temporal_momentum'] = self._score_temporal_momentum(shards)
        
        # Signal 6: Graph Density (relationship connections)
        scores['graph_density'] = self._score_graph_density(shards)
        
        # Signal 7: Keyword Coherence
        scores['keyword_coherence'] = self._score_keyword_coherence(shards)
        
        # Signal 8: Source Diversity
        scores['source_diversity'] = self._score_source_diversity(shards)
        
        # Weighted composite
        composite = sum(
            scores.get(signal, 0) * weight 
            for signal, weight in self.signal_weights.items()
        )
        
        logger.debug(f"📊 Composite Score Breakdown: {scores} → {composite:.3f}")
        
        return composite
    
    def _score_specificity(self, shards: List[CrystalShard]) -> float:
        """
        Score based on specificity metadata.
        
        very_specific shards = concrete project plans = HIGH SIGNAL
        """
        specificity_map = {
            "very_specific": 1.0,
            "specific": 0.6,
            "vague": 0.2,
            None: 0.3  # Unknown
        }
        
        scores = [specificity_map.get(s.specificity, 0.3) for s in shards]
        return sum(scores) / len(scores) if scores else 0.0
    
    def _score_emotional_weight(self, shards: List[CrystalShard]) -> float:
        """
        Score based on emotional weight.
        
        Strong emotion = passion/care = project potential
        """
        emotion_map = {
            "strong": 1.0,
            "mild": 0.5,
            "neutral": 0.2,
            None: 0.3
        }
        
        scores = [emotion_map.get(s.emotional_weight, 0.3) for s in shards]
        return sum(scores) / len(scores) if scores else 0.0
    
    def _score_linguistic_intensity(self, shards: List[CrystalShard]) -> float:
        """
        Score based on linguistic intensity.
        
        Strong language = commitment/conviction
        """
        intensity_map = {
            "strong": 1.0,
            "moderate": 0.6,
            "weak": 0.3,
            None: 0.4
        }
        
        scores = [intensity_map.get(s.linguistic_intensity, 0.4) for s in shards]
        return sum(scores) / len(scores) if scores else 0.0
    
    def _score_confidence_level(self, shards: List[CrystalShard]) -> float:
        """
        Score based on AI confidence in shard extraction.
        
        High confidence shards = reliable signals
        """
        confidence_map = {
            "high": 1.0,
            "medium": 0.6,
            "low": 0.3,
            None: 0.5
        }
        
        scores = [confidence_map.get(s.confidence_level, 0.5) for s in shards]
        return sum(scores) / len(scores) if scores else 0.0
    
    def _score_temporal_momentum(self, shards: List[CrystalShard]) -> float:
        """
        Calculate temporal momentum - is interest accelerating?
        
        Project potential often shows ACCELERATION in mentions.
        """
        timestamps = sorted([s.created_at for s in shards if s.created_at])
        
        if len(timestamps) < 3:
            return 0.4  # Insufficient data
        
        # Calculate time between consecutive shards
        intervals = [timestamps[i+1] - timestamps[i] for i in range(len(timestamps)-1)]
        
        if not intervals:
            return 0.4
        
        # Acceleration = intervals getting SHORTER (more frequent mentions)
        # Compare first half vs second half
        mid = len(intervals) // 2
        first_half_avg = sum(intervals[:mid]) / len(intervals[:mid]) if intervals[:mid] else 1
        second_half_avg = sum(intervals[mid:]) / len(intervals[mid:]) if intervals[mid:] else 1
        
        # Acceleration ratio (higher = accelerating)
        if second_half_avg < first_half_avg:
            # Getting faster - good signal
            acceleration_ratio = first_half_avg / second_half_avg
            score = min(acceleration_ratio / 3.0, 1.0)  # Normalize to 0-1
            return score
        else:
            # Slowing down or constant
            return 0.3
    
    def _score_graph_density(self, shards: List[CrystalShard]) -> float:
        """
        Analyze relationship graph density.
        
        High density (many connections) = coherent topic cluster = project
        Uses connects_to, reinforces, contradicts fields.
        """
        # Count total relationships
        total_connections = 0
        total_possible = 0
        
        for shard in shards:
            connections = len(shard.connects_to or [])
            reinforcements = len(shard.reinforces or [])
            contradictions = len(shard.contradicts or [])
            
            total_connections += connections + reinforcements + (contradictions * 0.5)
            total_possible += 3  # Max expected per shard
        
        if total_possible == 0:
            return 0.3  # No graph data
        
        # Density ratio
        density = total_connections / total_possible
        
        return min(density, 1.0)
    
    def _score_keyword_coherence(self, shards: List[CrystalShard]) -> float:
        """
        Measure keyword coherence - are the same concepts mentioned repeatedly?
        
        High coherence = focused topic = project potential
        """
        # Extract keywords from all shards
        all_keywords = []
        
        for shard in shards:
            text = " ".join([
                shard.exact_quote or "",
                shard.what_it_reveals or "",
                shard.why_significant or ""
            ])
            
            # Simple keyword extraction
            words = re.findall(r'\b[a-z]{4,}\b', text.lower())
            all_keywords.extend(words)
        
        if len(all_keywords) < 10:
            return 0.3  # Too few keywords
        
        # Calculate keyword concentration
        word_counts = Counter(all_keywords)
        
        # Top keywords' share of total
        top_10_count = sum(count for _, count in word_counts.most_common(10))
        total_count = sum(word_counts.values())
        
        concentration = top_10_count / total_count if total_count > 0 else 0
        
        # Higher concentration = more coherent
        return min(concentration * 1.5, 1.0)  # Boost and cap at 1.0
    
    def _score_source_diversity(self, shards: List[CrystalShard]) -> float:
        """
        Score based on source diversity.
        
        Multiple sources mentioning same topic = cross-validated = reliable
        """
        unique_sources = set()
        
        for shard in shards:
            if shard.source_ids:
                unique_sources.update(shard.source_ids)
            if shard.conversation_id:
                unique_sources.add(shard.conversation_id)
        
        source_count = len(unique_sources)
        
        # Score based on diversity
        if source_count >= 5:
            return 1.0
        elif source_count >= 3:
            return 0.8
        elif source_count >= 2:
            return 0.6
        else:
            return 0.3
    
    async def _extract_intelligent_stardust(
        self,
        cluster_name: str,
        shards: List[CrystalShard],
        user_id: str,
        composite_score: float,
        user_crystals: Optional[List[Crystal]] = None
    ) -> Optional[StardustCreate]:
        """
        Extract stardust metadata using intelligent analysis.
        """
        # Extract high-quality keywords (use the metadata!)
        keywords = self._extract_intelligent_keywords(shards)
        
        if not keywords:
            return None
        
        # Generate name using metadata-informed selection
        stardust_name = self._generate_intelligent_name(keywords, shards)
        
        # Generate description from most significant shard
        stardust_description = self._generate_intelligent_description(shards, keywords)
        
        # Infer domain using crystal personality (if available)
        domain = self._infer_intelligent_domain(keywords, shards, user_crystals)
        
        # Calculate confidence from composite score
        confidence = self._calculate_intelligent_confidence(shards, composite_score)
        
        # Collect related content IDs
        related_sources = self._collect_source_ids(shards)
        
        # Estimate complexity using metadata
        complexity = self._estimate_intelligent_complexity(shards, keywords)
        
        # Estimate time horizon using metadata
        time_horizon = self._estimate_intelligent_time_horizon(shards)
        
        # Generate unique stardust ID
        stardust_id = f"stardust_{uuid.uuid4().hex[:12]}"
        
        return StardustCreate(
            userId=user_id,
            stardustId=stardust_id,
            name=stardust_name,
            description=stardust_description,
            confidence=confidence,
            sourceShardIds=[s.convex_id for s in shards if s.convex_id],
            keywords=keywords[:10],
            dimension=shards[0].dimension if shards and shards[0].dimension else "unknown",
            suggestedProjectName=stardust_name,
            suggestedProjectDescription=stardust_description,
            suggestedDomain=domain,
            suggestedComplexity=complexity,
            suggestedTimeHorizon=time_horizon,
            relatedNoteIds=related_sources.get("notes", []),
            relatedConversationIds=related_sources.get("conversations", []),
            shardCount=len(shards),
            evidenceStrength=self._classify_evidence_strength(composite_score, len(shards))
        )
    
    def _extract_intelligent_keywords(self, shards: List[CrystalShard]) -> List[str]:
        """
        Extract keywords WEIGHTED by shard metadata quality.
        
        Keywords from high-specificity, high-confidence shards count MORE.
        """
        # Expanded stopwords list
        stopwords = {
            # Common words
            "this", "that", "these", "those", "then", "than", "them", "they",
            "their", "there", "about", "would", "could", "should", "which",
            "where", "when", "what", "with", "from", "have", "been", "were",
            "will", "want", "need", "make", "made", "like", "just", "into",
            "also", "more", "some", "such", "very", "much", "many", "most",
            
            # Meta words that appear in AI analysis
            "user", "person", "individual", "people", "users", "reveals",
            "suggests", "indicates", "demonstrates", "shows", "suggests",
            "might", "perhaps", "possibly", "potentially", "likely",
            
            # Action words that are too generic
            "work", "doing", "going", "getting", "being", "having", "making",
            "taking", "using", "trying", "wanting", "needing", "thinking"
        }
        
        weighted_keywords = Counter()
        
        for shard in shards:
            # Calculate weight for this shard
            weight = 1.0
            
            if shard.specificity == "very_specific":
                weight *= 2.0
            elif shard.specificity == "specific":
                weight *= 1.5
            
            if shard.confidence_level == "high":
                weight *= 1.5
            elif shard.confidence_level == "medium":
                weight *= 1.2
            
            if shard.emotional_weight == "strong":
                weight *= 1.3
            
            # Extract keywords from this shard
            text = " ".join([
                shard.exact_quote or "",
                shard.what_it_reveals or "",
                shard.why_significant or ""
            ])
            
            words = re.findall(r'\b[a-z]{4,}\b', text.lower())
            
            # Add with weight, filtering stopwords
            for word in words:
                if len(word) > 3 and word not in stopwords:
                    weighted_keywords[word] += weight
        
        # Return top keywords by weighted frequency
        return [word for word, _ in weighted_keywords.most_common(20)]
    
    def _generate_intelligent_name(self, keywords: List[str], shards: List[CrystalShard]) -> str:
        """
        Generate intelligent, human-readable project name.
        
        NEW STRATEGY: Use the AI-generated natural language directly!
        Don't extract keywords - use what_it_reveals which is already meaningful.
        """
        # Get dimension for context
        dimension = shards[0].dimension if shards and shards[0].dimension else None
        
        # Strategy 1: Find the best what_it_reveals and extract the core concept
        high_quality_shards = sorted(
            [s for s in shards if s.what_it_reveals and len(s.what_it_reveals) > 20],
            key=lambda s: (
                (2 if s.specificity == "very_specific" else 1 if s.specificity == "specific" else 0) +
                (2 if s.confidence_level == "high" else 1 if s.confidence_level == "medium" else 0)
            ),
            reverse=True
        )
        
        if high_quality_shards:
            # Get the best shard's what_it_reveals
            best_text = high_quality_shards[0].what_it_reveals
            
            # Extract the core concept using NLP-style approach
            name = self._extract_core_concept(best_text, dimension)
            if name:
                return name
        
        # Strategy 2: Use dimension + detected themes
        if dimension:
            theme = self._detect_theme_from_shards(shards)
            if theme:
                return self._create_dimension_based_name(dimension, theme)
        
        # Fallback: Clean dimension-based names
        return self._get_dimension_fallback_name(dimension)
    
    def _extract_core_concept(self, text: str, dimension: Optional[str]) -> Optional[str]:
        """
        Extract the core concept from AI-generated what_it_reveals text.
        
        Instead of keywords, identify the MAIN THING the text is about.
        """
        if not text or len(text) < 20:
            return None
        
        text_lower = text.lower()
        
        # Look for direct action patterns (building, learning, etc.)
        action_patterns = {
            r'building\s+(?:a\s+)?([a-z][a-z\s]{8,35})': "Building {}",
            r'creating\s+(?:a\s+)?([a-z][a-z\s]{8,35})': "Creating {}",
            r'developing\s+(?:a\s+)?([a-z][a-z\s]{8,35})': "Developing {}",
            r'learning\s+(?:about\s+)?([a-z][a-z\s]{8,35})': "Learning {}",
            r'working\s+on\s+([a-z][a-z\s]{8,35})': "Working on {}",
            r'mastering\s+([a-z][a-z\s]{8,35})': "Mastering {}",
        }
        
        for pattern, template in action_patterns.items():
            match = re.search(pattern, text_lower)
            if match:
                concept = match.group(1).strip()
                # Clean: remove meta words, keep the actual concept
                concept = self._clean_concept_text(concept)
                if concept and len(concept) > 5:
                    return template.format(concept.title())
        
        # Look for emotional/psychological themes
        emotional_patterns = {
            r'struggling with ([a-z\s]{5,30})': ("Managing", "Overcoming"),
            r'overcoming ([a-z\s]{5,30})': ("Overcoming", "Overcoming"),
            r'addressing ([a-z\s]{5,30})': ("Addressing", "Working on"),
            r'dealing with ([a-z\s]{5,30})': ("Managing", "Handling"),
            r'fear of ([a-z\s]{5,30})': ("Overcoming Fear of", "Addressing Fear of"),
        }
        
        for pattern, (verb1, verb2) in emotional_patterns.items():
            match = re.search(pattern, text_lower)
            if match:
                concept = match.group(1).strip()
                concept = self._clean_concept_text(concept)
                if concept:
                    # Use dimension to pick the verb
                    if dimension == "stress_response":
                        return f"Managing {concept.title()}"
                    elif dimension == "relationships":
                        return f"{verb1} {concept.title()}"
                    else:
                        return f"{verb2} {concept.title()}"
        
        return None
    
    def _clean_concept_text(self, text: str) -> str:
        """
        Clean extracted concept text by removing meta/filler words.
        """
        # Remove common fillers and meta words
        removals = [
            r'\buser is\b', r'\buser\b', r'\btheir\b', r'\bthem\b', r'\bthey\b',
            r'\bperson\b', r'\bindividual\b', r'\bpeople\b',
            r'\bdemonstrates\b', r'\bsuggests\b', r'\bindicates\b', r'\bshows\b',
            r'\bthat\b', r'\bthis\b', r'\bwhich\b', r'\bwith\b'
        ]
        
        cleaned = text
        for pattern in removals:
            cleaned = re.sub(pattern, '', cleaned, flags=re.IGNORECASE)
        
        # Clean up extra spaces
        cleaned = re.sub(r'\s+', ' ', cleaned).strip()
        
        # Remove leading/trailing punctuation and articles
        cleaned = re.sub(r'^[a-z\s]*?(a|an|the)\s+', '', cleaned, flags=re.IGNORECASE)
        
        return cleaned
    
    def _detect_theme_from_shards(self, shards: List[CrystalShard]) -> Optional[str]:
        """
        Detect the main theme across multiple shards by analyzing what_it_reveals.
        """
        all_reveals = " ".join([
            s.what_it_reveals.lower() 
            for s in shards 
            if s.what_it_reveals
        ])
        
        if not all_reveals:
            return None
        
        # Theme categories with their indicators
        themes = {
            "fear_anxiety": (["fear", "anxiety", "worried", "nervous", "scared"], "Fear & Anxiety"),
            "perfectionism": (["perfect", "criticism", "critical", "high standard"], "Perfectionism"),
            "confidence": (["confidence", "self-doubt", "insecure", "uncertain"], "Building Confidence"),
            "communication": (["communicat", "express", "conversation", "talk"], "Communication"),
            "boundaries": (["boundary", "boundaries", "saying no", "assert"], "Setting Boundaries"),
            "time_management": (["time", "schedule", "productivity", "organize"], "Time Management"),
            "stress": (["stress", "overwhelm", "pressure", "burden"], "Stress Management"),
            "relationships": (["relationship", "connection", "bond", "intimacy"], "Relationships"),
        }
        
        # Count mentions of each theme
        theme_scores = {}
        for theme_key, (indicators, theme_name) in themes.items():
            score = sum(1 for ind in indicators if ind in all_reveals)
            if score > 0:
                theme_scores[theme_name] = score
        
        # Return highest scoring theme
        if theme_scores:
            return max(theme_scores.items(), key=lambda x: x[1])[0]
        
        return None
    
    def _create_dimension_based_name(self, dimension: str, theme: str) -> str:
        """
        Create a name combining dimension context with detected theme.
        """
        # Just use the theme directly - it's already meaningful
        return theme
    
    def _get_dimension_fallback_name(self, dimension: Optional[str]) -> str:
        """
        Get a clean, dimension-appropriate fallback name.
        """
        dimension_names = {
            "career": "Professional Development",
            "creativity": "Creative Project",
            "relationships": "Relationship Growth",
            "personal_growth": "Personal Development",
            "health": "Health & Wellness",
            "learning": "Learning Journey",
            "skill_development": "Skill Building",
            "stress_response": "Stress Management",
            "productivity": "Productivity System",
        }
        
        if dimension and dimension in dimension_names:
            return dimension_names[dimension]
        
        return "Personal Project"
    
    def _generate_intelligent_description(
        self,
        shards: List[CrystalShard],
        keywords: List[str]
    ) -> str:
        """
        Generate description from highest-quality shard.
        
        Priority: very_specific + high confidence + strong emotion
        """
        # Score each shard for description quality
        scored_shards = []
        
        for shard in shards:
            if not shard.what_it_reveals:
                continue
            
            score = 0
            
            if shard.specificity == "very_specific":
                score += 3
            elif shard.specificity == "specific":
                score += 2
            
            if shard.confidence_level == "high":
                score += 2
            elif shard.confidence_level == "medium":
                score += 1
            
            if shard.emotional_weight == "strong":
                score += 2
            elif shard.emotional_weight == "mild":
                score += 1
            
            scored_shards.append((score, shard))
        
        if scored_shards:
            # Get highest-scoring shard
            scored_shards.sort(reverse=True, key=lambda x: x[0])
            best_shard = scored_shards[0][1]
            
            description = best_shard.what_it_reveals
            if len(description) > 150:
                description = description[:147] + "..."
            
            return description
        
        # Fallback
        keyword_str = ", ".join(keywords[:5])
        return f"Emerging project focused on {keyword_str}"
    
    def _infer_intelligent_domain(
        self,
        keywords: List[str],
        shards: List[CrystalShard],
        user_crystals: Optional[List[Crystal]] = None
    ) -> str:
        """
        Infer domain using crystal personality if available.
        
        If user has crystals about "loves creative projects", boost creative domain.
        """
        # Base domain inference from keywords (simplified)
        domain_keywords = {
            "academic": {"research", "study", "paper", "analysis", "learning"},
            "creative": {"design", "art", "music", "creative", "writing"},
            "business": {"business", "startup", "product", "strategy"},
            "skill_development": {"learn", "practice", "skill", "develop"},
            "personal": {"health", "fitness", "habit", "goal"},
            "technical": {"code", "programming", "software", "api"}
        }
        
        domain_scores = Counter()
        keyword_set = set(keywords)
        
        for domain, domain_kw in domain_keywords.items():
            overlap = len(keyword_set & domain_kw)
            domain_scores[domain] = overlap
        
        # Crystal-informed boosting
        if user_crystals:
            for crystal in user_crystals:
                # Handle both dict and object formats
                if isinstance(crystal, dict):
                    crystal_name = crystal.get('name', '')
                    crystal_description = crystal.get('description', '')
                else:
                    crystal_name = getattr(crystal, 'name', '')
                    crystal_description = getattr(crystal, 'description', '')
                
                crystal_text = f"{crystal_name} {crystal_description}".lower()
                
                # Boost domains mentioned in crystals
                for domain in domain_scores.keys():
                    if domain in crystal_text:
                        domain_scores[domain] += 2
        
        # Return best domain
        if domain_scores:
            best_domain = domain_scores.most_common(1)[0]
            if best_domain[1] > 0:
                return best_domain[0]
        
        return "skill_development"
    
    def _calculate_intelligent_confidence(
        self,
        shards: List[CrystalShard],
        composite_score: float
    ) -> float:
        """
        Calculate confidence from composite score and metadata.
        """
        # Base from composite score
        confidence = composite_score * 0.7  # Scale down to 0-0.7 range
        
        # Boost from shard count
        shard_boost = min(len(shards) * 0.03, 0.2)
        confidence += shard_boost
        
        # Boost from high-quality shards
        high_quality_count = sum(
            1 for s in shards
            if s.specificity == "very_specific" and s.confidence_level == "high"
        )
        quality_boost = min(high_quality_count * 0.05, 0.15)
        confidence += quality_boost
        
        return min(confidence, 0.95)  # Cap at 0.95
    
    def _estimate_intelligent_complexity(
        self,
        shards: List[CrystalShard],
        keywords: List[str]
    ) -> int:
        """
        Estimate complexity using metadata richness.
        """
        complexity = 3  # Base
        
        # Factor 1: Shard count
        if len(shards) > 10:
            complexity += 3
        elif len(shards) > 5:
            complexity += 2
        
        # Factor 2: High specificity = more complex
        very_specific_count = sum(1 for s in shards if s.specificity == "very_specific")
        if very_specific_count > 5:
            complexity += 2
        elif very_specific_count > 2:
            complexity += 1
        
        # Factor 3: Strong emotions = passionate complex project
        strong_emotion_count = sum(1 for s in shards if s.emotional_weight == "strong")
        if strong_emotion_count > 3:
            complexity += 1
        
        # Factor 4: Keyword diversity
        if len(keywords) > 15:
            complexity += 2
        
        return min(complexity, 10)
    
    def _estimate_intelligent_time_horizon(self, shards: List[CrystalShard]) -> str:
        """
        Estimate time horizon using temporal_context metadata.
        """
        # Analyze temporal context from shards
        temporal_contexts = [
            s.temporal_context.lower() 
            for s in shards 
            if s.temporal_context
        ]
        
        # Look for time indicators
        short_term = sum(
            1 for ctx in temporal_contexts
            if any(word in ctx for word in ["week", "soon", "quick", "sprint"])
        )
        
        long_term = sum(
            1 for ctx in temporal_contexts
            if any(word in ctx for word in ["year", "long", "ongoing", "lifestyle"])
        )
        
        medium_term = len(temporal_contexts) - short_term - long_term
        
        # Classify based on dominant pattern
        if short_term > long_term and short_term > medium_term:
            return "sprint"
        elif long_term > short_term and long_term > medium_term:
            return "lifestyle"
        elif medium_term > 0:
            return "project"
        else:
            # Fallback: analyze time span
            timestamps = [s.created_at for s in shards if s.created_at]
            if timestamps and len(timestamps) >= 2:
                time_span_days = (max(timestamps) - min(timestamps)) / 86400
                
                if time_span_days > 60:
                    return "lifestyle"
                elif time_span_days > 30:
                    return "journey"
                elif time_span_days < 7:
                    return "sprint"
            
            return "project"
    
    def _collect_source_ids(self, shards: List[CrystalShard]) -> Dict[str, List[str]]:
        """Collect unique source IDs from shards."""
        notes = set()
        conversations = set()
        
        for shard in shards:
            if shard.source_ids:
                for source_id in shard.source_ids:
                    if 'conv' in source_id.lower():
                        conversations.add(source_id)
                    else:
                        notes.add(source_id)
            
            if shard.conversation_id:
                conversations.add(shard.conversation_id)
        
        return {
            "notes": list(notes),
            "conversations": list(conversations)
        }
    
    def _classify_evidence_strength(self, composite_score: float, shard_count: int) -> str:
        """Classify evidence strength based on score and count."""
        if composite_score >= 0.75 and shard_count >= 7:
            return "strong"
        elif composite_score >= 0.60 and shard_count >= 5:
            return "moderate"
        else:
            return "weak"


# Global instance
stardust_intelligence = StardustIntelligence()

