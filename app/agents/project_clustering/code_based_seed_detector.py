"""
Code-Based Project Seed Detector

Detects project seeds using programmatic analysis of shard metadata.
Zero LLM calls - pure code operations for cost optimization.

Uses existing data from shard clustering:
- Keyword frequency analysis
- Temporal patterns
- Content relationship analysis
- Statistical confidence calculation
"""

import logging
from typing import List, Dict, Optional, Set, Tuple
from collections import Counter, defaultdict
from datetime import datetime, timedelta
import re

from app.models.crystal_models import CrystalShard

logger = logging.getLogger(__name__)


class CodeBasedSeedDetector:
    """
    Detect project seeds using code operations only.
    
    Key innovation: Reuses shard clusters from crystal formation.
    No additional LLM calls = Zero marginal cost.
    """
    
    def __init__(self):
        # Detection thresholds (relaxed for better detection)
        self.min_shards_for_seed = 2  # Minimum evidence (was 3)
        self.recency_window_days = 60  # Recent activity (was 30 days)
        self.keyword_min_frequency = 1  # Topic consistency (was 2)
        
        # Stopwords for keyword extraction
        self.stopwords = {
            "the", "and", "for", "with", "this", "that", "from", "have",
            "are", "was", "but", "not", "you", "all", "can", "her", "when",
            "there", "use", "your", "how", "said", "each", "she", "which",
            "their", "will", "way", "about", "many", "then", "them", "write",
            "would", "like", "these", "long", "make", "thing", "see", "him",
            "two", "has", "look", "more", "day", "could", "come", "did", "get"
        }
        
        # Domain mapping based on keywords
        self.domain_keywords = {
            "academic": {"research", "study", "paper", "theory", "analysis", "learning", "course", "reading"},
            "creative": {"design", "art", "writing", "creative", "music", "video", "project", "build"},
            "business": {"business", "startup", "marketing", "sales", "strategy", "product", "revenue", "growth"},
            "skill_development": {"learn", "practice", "skill", "training", "improve", "master", "develop", "exercise"},
            "personal": {"health", "fitness", "habit", "goal", "routine", "meditation", "journal", "mindfulness"},
            "technical": {"code", "programming", "development", "software", "algorithm", "data", "system", "api"}
        }
    
    async def detect_seeds_from_clusters(
        self, 
        shard_clusters: Dict[str, List[CrystalShard]],
        user_id: str
    ) -> List[Dict]:
        """
        Detect seeds from shard clusters using pure code logic.
        
        Called after crystal formation - reuses existing clusters.
        NO LLM CALLS.
        
        Returns seed candidates for saving to database.
        """
        seed_candidates = []
        
        for cluster_name, cluster_shards in shard_clusters.items():
            logger.info(f"🌱 [SEED DETECTOR] Checking cluster '{cluster_name}' with {len(cluster_shards)} shards")
            
            # Quick checks (code operations)
            if not self._is_potential_seed(cluster_shards):
                logger.info(f"🌱 [SEED DETECTOR] Cluster '{cluster_name}' failed seed criteria")
                continue
            
            # Extract seed metadata programmatically
            seed_data = await self._extract_seed_metadata(
                cluster_name, cluster_shards, user_id
            )
            
            if seed_data:
                seed_candidates.append(seed_data)
                logger.info(f"🌱 [SEED DETECTOR] Detected: '{seed_data['name']}' "
                           f"({len(cluster_shards)} shards, confidence={seed_data['confidence']:.2f})")
        
        logger.info(f"🌱 [SEED DETECTOR] Found {len(seed_candidates)} potential seeds from {len(shard_clusters)} clusters")
        return seed_candidates
    
    def _is_potential_seed(self, shards: List[CrystalShard]) -> bool:
        """
        Fast code-based check: Is this cluster a potential seed?
        
        Criteria (all code operations):
        1. Has minimum shards (3+)
        2. Has recent activity (within 30 days)
        3. Has content references (notes/conversations)
        4. Not too abstract (has concrete keywords)
        """
        # Criterion 1: Minimum shards
        if len(shards) < self.min_shards_for_seed:
            logger.debug(f"🌱 [SEED DETECTOR] Failed criterion 1: {len(shards)} < {self.min_shards_for_seed} shards")
            return False
        
        # Criterion 2: Recent activity (relaxed)
        now = datetime.now().timestamp()
        recent_cutoff = now - (self.recency_window_days * 86400)
        recent_shards = [s for s in shards if (s.created_at or 0) > recent_cutoff]
        if len(recent_shards) < 1:  # Relaxed from 2 to 1
            logger.debug(f"🌱 [SEED DETECTOR] Failed criterion 2: {len(recent_shards)} < 1 recent shards (cutoff: {self.recency_window_days} days)")
            return False
        
        # Criterion 3: Content references (relaxed)
        total_sources = sum(len(s.source_ids or []) for s in shards)
        if total_sources < 1:  # Relaxed from 2 to 1
            logger.debug(f"🌱 [SEED DETECTOR] Failed criterion 3: {total_sources} < 1 content references")
            return False
        
        # Criterion 4: Has concrete keywords (not too abstract)
        all_text = " ".join([
            s.exact_quote or "",
            s.what_it_reveals or "",
            s.why_significant or ""
        ]).lower()
        
        # Count concrete keywords
        concrete_keywords = []
        for domain, keywords in self.domain_keywords.items():
            for keyword in keywords:
                if keyword in all_text:
                    concrete_keywords.append(keyword)
        
        if len(concrete_keywords) < self.keyword_min_frequency:
            logger.debug(f"🌱 [SEED DETECTOR] Failed criterion 4: {len(concrete_keywords)} < {self.keyword_min_frequency} concrete keywords")
            return False
        
        logger.debug(f"🌱 [SEED DETECTOR] ✅ All criteria passed: {len(shards)} shards, {len(recent_shards)} recent, {total_sources} sources, {len(concrete_keywords)} keywords")
        return True
    
    async def _extract_seed_metadata(
        self,
        cluster_name: str,
        shards: List[CrystalShard],
        user_id: str
    ) -> Optional[Dict]:
        """
        Extract seed metadata using code operations only.
        
        NO LLM CALLS - all programmatic extraction.
        """
        # Extract keywords (programmatic)
        keywords = self._extract_keywords(shards)
        
        if not keywords:
            return None
        
        # Generate name from keywords (code-based)
        seed_name = self._generate_seed_name(keywords, shards)
        
        # Generate description from most significant shard
        seed_description = self._generate_description(shards, keywords)
        
        # Infer domain from keywords (code-based)
        domain = self._infer_domain(keywords, shards)
        
        # Calculate confidence (statistical)
        confidence = self._calculate_confidence(shards, keywords)
        
        # Collect related content IDs
        related_sources = self._collect_source_ids(shards)
        
        # Estimate complexity (code-based)
        complexity = self._estimate_complexity(shards, keywords)
        
        # Estimate time horizon (code-based)
        time_horizon = self._estimate_time_horizon(shards)
        
        # Generate unique seed ID
        import uuid
        seed_id = f"seed_{uuid.uuid4().hex[:12]}"
        
        return {
            "seedId": seed_id,
            "name": seed_name,
            "description": seed_description,
            "confidence": confidence,  # Numeric 0-1
            "sourceShardIds": [s.convex_id for s in shards if s.convex_id],
            "keywords": keywords[:10],  # Top 10 keywords
            "dimension": shards[0].dimension if shards and shards[0].dimension else "unknown",
            "suggestedProjectName": seed_name,
            "suggestedProjectDescription": seed_description,
            "suggestedDomain": domain,
            "suggestedComplexity": complexity,
            "suggestedTimeHorizon": time_horizon,
            "relatedNoteIds": related_sources.get("notes", []),
            "relatedConversationIds": related_sources.get("conversations", []),
            "shardCount": len(shards),
            "evidenceStrength": "moderate" if len(shards) >= 5 else "weak",
        }
    
    def _extract_keywords(self, shards: List[CrystalShard]) -> List[str]:
        """Extract keywords using frequency analysis (no LLM)."""
        # Combine all text
        all_text = " ".join([
            s.exact_quote or "",
            s.what_it_reveals or "",
            s.why_significant or ""
        ] for s in shards)
        
        # Tokenize - split on non-alphanumeric
        words = re.findall(r'\b[a-z]+\b', all_text.lower())
        
        # Filter: Length > 3, not stopwords
        words = [w for w in words if len(w) > 3 and w not in self.stopwords]
        
        # Count frequency
        word_counts = Counter(words)
        
        # Return top keywords by frequency
        return [word for word, count in word_counts.most_common(20) if count >= self.keyword_min_frequency]
    
    def _generate_seed_name(self, keywords: List[str], shards: List[CrystalShard]) -> str:
        """Generate seed name from keywords (no LLM)."""
        # Take top 2-3 keywords
        top_keywords = keywords[:3]
        
        # Capitalize and join
        name = " ".join(word.capitalize() for word in top_keywords)
        
        # Add context hint if available from dimension
        if shards and shards[0].dimension:
            dimension = shards[0].dimension.replace("_", " ").title()
            # Only add dimension if not already in name
            if dimension.lower() not in name.lower():
                name = f"{name} Project"
        
        return name or "Emerging Topic"
    
    def _generate_description(self, shards: List[CrystalShard], keywords: List[str]) -> str:
        """Generate description from shard content."""
        # Find the most significant shard (longest what_it_reveals)
        significant_shards = sorted(
            [s for s in shards if s.what_it_reveals],
            key=lambda s: len(s.what_it_reveals or ""),
            reverse=True
        )
        
        if significant_shards:
            base_description = significant_shards[0].what_it_reveals
            # Trim to reasonable length
            if len(base_description) > 150:
                base_description = base_description[:147] + "..."
            return base_description
        
        # Fallback: Generate from keywords
        keyword_str = ", ".join(keywords[:5])
        return f"Potential project related to {keyword_str}"
    
    def _infer_domain(self, keywords: List[str], shards: List[CrystalShard]) -> str:
        """Infer project domain from keywords (code-based)."""
        # Count keyword matches for each domain
        domain_scores = defaultdict(int)
        
        keyword_set = set(keywords)
        for domain, domain_kw in self.domain_keywords.items():
            overlap = len(keyword_set & domain_kw)
            domain_scores[domain] = overlap
        
        # Return domain with highest score, default to skill_development
        if not domain_scores:
            return "skill_development"
        
        best_domain = max(domain_scores.items(), key=lambda x: x[1])
        
        # Require at least 1 match
        if best_domain[1] == 0:
            return "skill_development"
        
        return best_domain[0]
    
    def _calculate_confidence(self, shards: List[CrystalShard], keywords: List[str]) -> float:
        """Calculate confidence score (statistical, 0-1)."""
        confidence = 0.3  # Base confidence
        
        # Factor 1: Shard count (more shards = more confidence)
        shard_boost = min(len(shards) * 0.05, 0.3)  # Max +0.3
        confidence += shard_boost
        
        # Factor 2: Keyword consistency (repeated keywords = more confidence)
        if keywords:
            # Higher frequency keywords indicate focused topic
            all_text = " ".join([
                s.exact_quote or "",
                s.what_it_reveals or ""
            ] for s in shards)
            words = re.findall(r'\b[a-z]+\b', all_text.lower())
            word_counts = Counter(words)
            
            top_keyword_freq = max([word_counts[kw] for kw in keywords[:5]] or [0])
            keyword_boost = min(top_keyword_freq * 0.03, 0.2)  # Max +0.2
            confidence += keyword_boost
        
        # Factor 3: Recency (recent activity = more confidence)
        now = datetime.now().timestamp()
        recent_cutoff = now - (7 * 86400)  # Last week
        recent_count = len([s for s in shards if (s.created_at or 0) > recent_cutoff])
        recency_boost = min(recent_count * 0.05, 0.15)  # Max +0.15
        confidence += recency_boost
        
        # Factor 4: Source diversity (multiple notes/convs = more confidence)
        sources = self._collect_source_ids(shards)
        source_count = len(sources.get("notes", [])) + len(sources.get("conversations", []))
        source_boost = min(source_count * 0.02, 0.1)  # Max +0.1
        confidence += source_boost
        
        return min(confidence, 1.0)
    
    def _collect_source_ids(self, shards: List[CrystalShard]) -> Dict[str, List[str]]:
        """Collect unique source IDs from shards."""
        notes = set()
        conversations = set()
        
        for shard in shards:
            # Collect from source_ids
            if shard.source_ids:
                for source_id in shard.source_ids:
                    # Heuristic: conversation IDs often start with 'conv' or contain timestamps
                    if 'conv' in source_id.lower():
                        conversations.add(source_id)
                    else:
                        notes.add(source_id)
            
            # Also collect from conversation_id field
            if shard.conversation_id:
                conversations.add(shard.conversation_id)
        
        return {
            "notes": list(notes),
            "conversations": list(conversations)
        }
    
    def _estimate_complexity(self, shards: List[CrystalShard], keywords: List[str]) -> int:
        """Estimate project complexity (0-10) based on content."""
        complexity = 3  # Base complexity
        
        # Factor 1: Number of shards (more content = more complex)
        if len(shards) > 10:
            complexity += 3
        elif len(shards) > 5:
            complexity += 2
        elif len(shards) > 3:
            complexity += 1
        
        # Factor 2: Keyword diversity (more topics = more complex)
        if len(keywords) > 15:
            complexity += 2
        elif len(keywords) > 10:
            complexity += 1
        
        # Factor 3: Technical indicators
        technical_keywords = {"code", "algorithm", "system", "architecture", "implementation", "api", "data", "model"}
        if any(kw in keywords for kw in technical_keywords):
            complexity += 2
        
        return min(complexity, 10)
    
    def _estimate_time_horizon(self, shards: List[CrystalShard]) -> str:
        """Estimate time horizon based on content patterns."""
        # Analyze temporal spread
        timestamps = [s.created_at for s in shards if s.created_at]
        
        if not timestamps or len(timestamps) < 2:
            return "project"  # Default
        
        time_span_days = (max(timestamps) - min(timestamps)) / 86400
        
        # Quick sprint: Content created in less than 7 days
        if time_span_days < 7:
            return "sprint"
        
        # Ongoing lifestyle: Content spread over 60+ days
        elif time_span_days > 60:
            return "lifestyle"
        
        # Long journey: 30-60 days
        elif time_span_days > 30:
            return "journey"
        
        # Standard project: 7-30 days
        else:
            return "project"
    
    def _float_to_confidence_str(self, value: float) -> str:
        """Convert numeric confidence to string enum."""
        if value >= 0.8:
            return "very_high"
        elif value >= 0.6:
            return "high"
        elif value >= 0.4:
            return "moderate"
        else:
            return "developing"


# Global instance
code_based_seed_detector = CodeBasedSeedDetector()
