"""
Context Formatter Service

Provides formatting functions for various context types used in agent enrichment.
Separated from context_enrichment_service.py for better code organization and reusability.

Formats:
- Crystal data with full metadata
- Vector search results
- Shard search results  
- Project items
- Cognitive fields with 4-layer structure (Transparency, Cross-Domain, Semantic, Core)
- Complete enriched context with priority-based budget management
"""

import logging
from typing import Dict, Any, Optional, List

logger = logging.getLogger(__name__)


class ContextFormatter:
    """
    Service for formatting various context types into readable text for agents.
    
    Provides consistent formatting across different context types with intelligent
    truncation and priority-based budget management.
    """
    
    @staticmethod
    def format_crystals_for_context(crystals: List[Dict[str, Any]], max_items: Optional[int] = None) -> str:
        """
        Format crystal data with FULL rich metadata for agent context.
        
        Includes: type, confidence, evidence strength, observations, timeline, evolution,
        behavioral implications, interaction guidance, relationships, and usage patterns.
        
        Args:
            crystals: List of crystal objects with full metadata
            max_items: Maximum number of crystals to format (None = all)
            
        Returns:
            Beautifully formatted string with complete crystal metadata
        """
        if not crystals:
            return ""
        
        effective_max = max_items if max_items is not None else len(crystals)
        context_parts = ["=== 💎 BEHAVIORAL CRYSTALS (Established Patterns) ==="]
        context_parts.append("These are well-established behavioral patterns with strong evidence:\n")
        
        for idx, crystal in enumerate(crystals[:effective_max], 1):
            # Header with name and type
            name = crystal.get("name", "Unnamed Pattern")
            crystal_type = crystal.get("crystal_type", "pattern")
            context_parts.append(f"{idx}. {name} ({crystal_type})")
            
            # Confidence & Evidence Metrics
            confidence = crystal.get("confidence_score", "unknown")
            evidence = crystal.get("evidence_strength", "unknown")
            consistency = crystal.get("consistency_rating", "unknown")
            obs_count = crystal.get("observation_count", 0)
            time_span = crystal.get("time_span_days", 0)
            
            context_parts.append(
                f"   📊 Confidence: {confidence} | Evidence: {evidence} | Consistency: {consistency} | "
                f"Observations: {obs_count} | Span: {time_span} days"
            )
            
            # Usage & Activity Metrics
            usage_count = crystal.get("usage_count", 0)
            usage_freq = crystal.get("usage_frequency", 0)
            last_used_ts = crystal.get("last_used")
            if last_used_ts:
                from datetime import datetime
                last_used_str = datetime.fromtimestamp(last_used_ts / 1000).strftime("%Y-%m-%d")
                context_parts.append(f"   🔄 Used: {usage_count} times | Frequency: {usage_freq:.2f} | Last: {last_used_str}")
            
            # Stability
            stability = crystal.get("stability_trend", "unknown")
            context_parts.append(f"   📈 Stability: {stability}")
            
            # Dimensions
            primary_dim = crystal.get("dimension", "unknown")
            secondary_dims = crystal.get("secondary_dimensions", [])
            if secondary_dims:
                context_parts.append(f"   🎯 Dimensions: {primary_dim} + [{', '.join(secondary_dims)}]")
            else:
                context_parts.append(f"   🎯 Dimension: {primary_dim}")
            
            # Core Insight
            core_insight = crystal.get("core_insight", "")
            if core_insight:
                context_parts.append(f"   💡 Core Insight: {core_insight}")
            
            # Supporting Quotes (3 max for brevity)
            quotes = crystal.get("supporting_quotes", [])
            if quotes:
                context_parts.append("   💬 Key Quotes:")
                for quote in quotes[:3]:
                    context_parts.append(f"      • \"{quote}\"")
                if len(quotes) > 3:
                    context_parts.append(f"      ... and {len(quotes) - 3} more quotes")
            
            # Behavioral Implications
            implications = crystal.get("behavioral_implications", [])
            if implications:
                context_parts.append("   🎯 Behavioral Implications:")
                for impl in implications:
                    context_parts.append(f"      • {impl}")
            
            # Interaction Guidance
            guidance = crystal.get("interaction_guidance", [])
            if guidance:
                context_parts.append("   🤝 Interaction Guidance:")
                for guide in guidance:
                    context_parts.append(f"      • {guide}")
            
            # Relationships
            related = crystal.get("related_crystals", [])
            conflicting = crystal.get("conflicting_crystals", [])
            if related or conflicting:
                context_parts.append("   🔗 Relationships:")
                if related:
                    context_parts.append(f"      ↔ Related to {len(related)} other patterns")
                if conflicting:
                    context_parts.append(f"      ⚠ Conflicts with {len(conflicting)} patterns")
            
            # Detailed Analysis (if available)
            detailed = crystal.get("detailed_analysis", "")
            if detailed:
                # Truncate if very long
                if len(detailed) > 500:
                    detailed = detailed[:500] + "..."
                context_parts.append(f"   📝 Analysis: {detailed}")
            
            context_parts.append("")  # Spacing between crystals
        
        return "\n".join(context_parts)
    
    @staticmethod
    def format_vector_search_context(
        vector_results: List[Dict[str, Any]], 
        max_items: Optional[int] = None,
        max_length_per_item: Optional[int] = None
    ) -> str:
        """
        Format vector search results into readable context for agents.
        
        Uses intelligent, generous truncation that preserves almost all data.
        Only truncates individual items if they're unreasonably long (>10k chars).
        Overall budget management happens in format_enriched_context().
        
        Args:
            vector_results: List of vector search result items
            max_items: Maximum number of items (None = all items, recommended)
            max_length_per_item: Max chars per item (None = 10k default, very generous)
            
        Returns:
            Formatted string with relevant content context
        """
        if not vector_results:
            return ""
        
        # Use generous defaults - only truncate extreme cases
        effective_max_items = max_items if max_items is not None else len(vector_results)
        effective_max_length = max_length_per_item if max_length_per_item is not None else 10000
        
        context_parts = ["=== RELEVANT CONTEXT FROM YOUR HISTORY ===\n"]
        
        for idx, item in enumerate(vector_results[:effective_max_items], 1):
            # Handle both camelCase (from Convex) and snake_case (legacy) field names
            content_type = item.get("contentType") or item.get("content_type", "unknown")
            title = item.get("title", "Untitled")
            content = item.get("content", "")
            
            # Only truncate if content is unreasonably long (>10k chars)
            if len(content) > effective_max_length:
                content = content[:effective_max_length] + "... [truncated]"
            
            context_parts.append(f"{idx}. [{content_type.upper()}] {title}")
            context_parts.append(f"   {content}\n")
        
        return "\n".join(context_parts)
    
    @staticmethod
    def format_shard_context(
        shard_results: List[Dict[str, Any]], 
        max_items: Optional[int] = None,
        max_length_per_item: Optional[int] = None
    ) -> str:
        """
        Format shard search results with FULL rich metadata for agent context.
        
        Includes: confidence, extraction method, source type, emotional/linguistic weights,
        specificity, context, significance, relationships, and usage patterns.
        
        Args:
            shard_results: List of shard search result items
            max_items: Maximum number of items (None = all items, recommended)
            max_length_per_item: Max chars per shard quote (None = 8k default)
            
        Returns:
            Beautifully formatted string with complete shard metadata
        """
        if not shard_results:
            return ""
        
        # Use generous defaults - preserve full quotes
        effective_max_items = max_items if max_items is not None else len(shard_results)
        effective_max_length = max_length_per_item if max_length_per_item is not None else 8000
        
        context_parts = ["=== GLOBAL SHARDS (Psychological Insights) ==="]
        context_parts.append("These are global shards - psychological insights that apply everywhere.")
        context_parts.append("Use these to understand the user's psychological patterns and thinking style.\n")
        
        for idx, shard in enumerate(shard_results[:effective_max_items], 1):
            # Header with dimension
            dimension = shard.get("dimension", "unknown")
            context_parts.append(f"{idx}. [{dimension.upper()}]")
            
            # Quality & Metadata Indicators
            confidence = shard.get("confidence_level", "unknown")
            emotional_weight = shard.get("emotional_weight", "neutral")
            linguistic_intensity = shard.get("linguistic_intensity", "moderate")
            specificity = shard.get("specificity", "specific")
            
            # Create compact quality indicator line with emojis
            quality_indicators = []
            quality_indicators.append(f"📊 {confidence} confidence")
            if emotional_weight != "neutral":
                quality_indicators.append(f"💭 {emotional_weight} emotion")
            if linguistic_intensity != "weak":
                quality_indicators.append(f"🗣️ {linguistic_intensity} intensity")
            quality_indicators.append(f"🎯 {specificity}")
            
            context_parts.append(f"   {' | '.join(quality_indicators)}")
            
            # Extract quote (with truncation if needed)
            quote = shard.get("exact_quote", "")
            if len(quote) > effective_max_length:
                quote = quote[:effective_max_length] + "... [truncated]"
            context_parts.append(f"   💬 Quote: \"{quote}\"")
            
            # Context (situation + temporal)
            situation_context = shard.get("situation_context", "")
            temporal_context = shard.get("temporal_context", "")
            if situation_context or temporal_context:
                context_parts.append("   🔍 Context:")
                if situation_context:
                    context_parts.append(f"      Situation: {situation_context}")
                if temporal_context:
                    context_parts.append(f"      When: {temporal_context}")
            
            # What it reveals (insight)
            reveals = shard.get("what_it_reveals", "")
            if reveals:
                context_parts.append(f"   🔎 Reveals: {reveals}")
            
            # Why it's significant
            significance = shard.get("why_significant", "")
            if significance:
                context_parts.append(f"   ⭐ Significance: {significance}")
            
            # Source & Extraction Metadata
            source_type = shard.get("source_type", "unknown")
            extraction_method = shard.get("extraction_method", "unknown")
            recency_weight = shard.get("recency_weight", "unknown")
            
            source_parts = []
            if source_type != "unknown":
                source_parts.append(f"from {source_type}")
            if extraction_method != "unknown":
                source_parts.append(f"via {extraction_method}")
            if recency_weight != "unknown":
                source_parts.append(f"({recency_weight})")
            
            if source_parts:
                context_parts.append(f"   📋 Source: {' '.join(source_parts)}")
            
            # Relationships & Connections
            connects_to = shard.get("connects_to", [])
            contradicts = shard.get("contradicts", [])
            reinforces = shard.get("reinforces", [])
            
            if connects_to or contradicts or reinforces:
                context_parts.append("   🔗 Relationships:")
                if connects_to:
                    context_parts.append(f"      ↔ Connects to {len(connects_to)} other shards")
                if reinforces:
                    context_parts.append(f"      ✓ Reinforces {len(reinforces)} shards")
                if contradicts:
                    context_parts.append(f"      ⚠ Contradicts {len(contradicts)} shards")
            
            # Usage & Activity
            ref_count = shard.get("reference_count", 0)
            last_ref_ts = shard.get("last_referenced")
            shard_status = shard.get("shard_status", "unknown")
            used_in_crystal = shard.get("used_in_crystal_id")
            
            usage_parts = []
            if ref_count > 0:
                usage_parts.append(f"Referenced {ref_count} times")
            if last_ref_ts:
                from datetime import datetime
                last_ref_str = datetime.fromtimestamp(last_ref_ts / 1000).strftime("%Y-%m-%d")
                usage_parts.append(f"Last: {last_ref_str}")
            if shard_status != "unknown":
                usage_parts.append(f"Status: {shard_status}")
            if used_in_crystal:
                usage_parts.append("✨ Crystallized")
            
            if usage_parts:
                context_parts.append(f"   🔄 Usage: {' | '.join(usage_parts)}")
            
            context_parts.append("")  # Spacing between shards
        
        return "\n".join(context_parts)
    
    @staticmethod
    def format_a2a_notes_context(
        a2a_notes: List[Dict[str, Any]],
        max_items: Optional[int] = None
    ) -> str:
        """
        Format agent-to-agent notes into readable context for agents.
        
        A2A notes contain important inter-agent communication, observations, and reports
        that help agents coordinate and build on each other's work.
        
        Args:
            a2a_notes: List of A2A note objects with agentId, report, timestamps
            max_items: Maximum number of notes (None = all items)
            
        Returns:
            Formatted string with A2A notes context
        """
        if not a2a_notes:
            return ""
        
        effective_max_items = max_items if max_items is not None else len(a2a_notes)
        
        context_parts = ["=== 🤖 AGENT NETWORK NOTES (Inter-Agent Communication) ==="]
        context_parts.append("Recent notes from other agents in the network:\n")
        
        for idx, note in enumerate(a2a_notes[:effective_max_items], 1):
            agent_id = note.get("agentId", "unknown")
            report = note.get("report", {})
            created_at = note.get("createdAt", 0)
            
            # Format agent name nicely
            agent_name = agent_id.replace("_", " ").title()
            context_parts.append(f"{idx}. 🤖 From: {agent_name}")
            
            # Add timestamp if available
            if created_at:
                from datetime import datetime
                timestamp_str = datetime.fromtimestamp(created_at / 1000).strftime("%Y-%m-%d %H:%M")
                context_parts.append(f"   🕒 Time: {timestamp_str}")
            
            # Format report content based on structure
            if isinstance(report, dict):
                # CRITICAL: Check for raw_tool_data first (PT:51, PT:53)
                # Tool execution results are stored in raw_tool_data.content - this MUST be prominently displayed
                # Pattern: Prominently display tool data with clear headers and visual markers
                # Wall of Shame: 2025-01-27 - Didn't prominently display raw_tool_data.content → Artifact generator couldn't find tool data
                if report.get("raw_tool_data"):
                    raw_tool_data = report["raw_tool_data"]
                    context_parts.append("   ⚠️ === TOOL EXECUTION RESULTS (USE THIS DATA) ===")
                    context_parts.append("   🔧 Tool execution has already completed. The data below is ready to use.")
                    
                    # Display tool calls if available
                    tool_calls = raw_tool_data.get("tool_calls", [])
                    if tool_calls:
                        context_parts.append(f"   📊 Tools Called: {len(tool_calls)}")
                        for tc_idx, tc in enumerate(tool_calls[:5], 1):  # Show up to 5 tool calls
                            tool_name = tc.get("tool_name", "unknown")
                            args = tc.get("args", {})
                            context_parts.append(f"      {tc_idx}. {tool_name}({args})")
                    
                    # CRITICAL: Display raw tool data content (this is what artifact generator needs)
                    content = raw_tool_data.get("content", "")
                    if content:
                        context_parts.append("   📦 RAW TOOL DATA CONTENT (Extract from here):")
                        context_parts.append("   ┌─────────────────────────────────────────────────────────┐")
                        # Display FULL content - this is critical data that artifact generator needs
                        # Split into lines for readability, but include everything
                        content_lines = content.split('\n')
                        for line in content_lines[:200]:  # Show up to 200 lines (should be enough for most cases)
                            context_parts.append(f"   │ {line}")
                        if len(content_lines) > 200:
                            context_parts.append(f"   │ ... (truncated, total {len(content_lines)} lines, {len(content)} chars) ...")
                        context_parts.append("   └─────────────────────────────────────────────────────────┘")
                        context_parts.append("   ⚠️ IMPORTANT: Use the content above to populate your artifact. Do NOT try to call tools.")
                        context_parts.append(f"   📊 Content length: {len(content)} chars | Tool calls: {len(tool_calls)}")
                    else:
                        context_parts.append("   ⚠️ WARNING: raw_tool_data.content is empty")
                    
                    context_parts.append("")  # Spacing before other report fields
                
                # Handle structured reports (generic fields)
                if report.get("type"):
                    context_parts.append(f"   📋 Type: {report['type']}")
                
                if report.get("summary"):
                    context_parts.append(f"   📝 Summary: {report['summary']}")
                
                if report.get("announcement"):
                    context_parts.append(f"   📢 Announcement: {report['announcement']}")
                
                if report.get("observations"):
                    obs = report["observations"]
                    if isinstance(obs, list):
                        context_parts.append(f"   👁️ Observations:")
                        for obs_item in obs[:3]:  # Limit to 3 observations
                            context_parts.append(f"      • {obs_item}")
                    else:
                        context_parts.append(f"   👁️ Observations: {obs}")
                
                if report.get("recommendations"):
                    recs = report["recommendations"]
                    if isinstance(recs, list):
                        context_parts.append(f"   💡 Recommendations:")
                        for rec in recs[:3]:  # Limit to 3 recommendations
                            context_parts.append(f"      • {rec}")
                    else:
                        context_parts.append(f"   💡 Recommendations: {recs}")
                
                if report.get("metadata"):
                    metadata = report["metadata"]
                    if isinstance(metadata, dict):
                        # Show key metadata fields
                        if metadata.get("projectId"):
                            context_parts.append(f"   🎯 Project: {metadata['projectId']}")
                        if metadata.get("conversationId"):
                            context_parts.append(f"   💬 Conversation: {metadata['conversationId']}")
            elif isinstance(report, str):
                # Handle simple string reports
                context_parts.append(f"   📝 Report: {report}")
            
            context_parts.append("")  # Spacing between notes
        
        return "\n".join(context_parts)
    
    @staticmethod
    def format_project_items_context(
        project_items: List[Dict[str, Any]], 
        max_items: Optional[int] = None,
        max_length_per_item: Optional[int] = None
    ) -> str:
        """
        Format project items into readable context for agents.
        
        Args:
            project_items: List of project items with type, title, content, etc.
            max_items: Maximum number of items (None = all items)
            max_length_per_item: Max chars per item (None = 2000 default)
            
        Returns:
            Formatted string with project items context
        """
        if not project_items:
            return ""
        
        # Use generous defaults - preserve most content
        effective_max_items = max_items if max_items is not None else len(project_items)
        effective_max_length = max_length_per_item if max_length_per_item is not None else 2000
        
        # Note: Header is added by format_enriched_context() - this method just formats the items
        context_parts = []
        
        for idx, item in enumerate(project_items[:effective_max_items], 1):
            item_type = item.get("type", "unknown")
            title = item.get("title", "Untitled")
            content = item.get("content", "")
            
            # Truncate content if needed
            if len(content) > effective_max_length:
                content = content[:effective_max_length] + "... [truncated]"
            
            # Format based on type with clear labels
            if item_type == "note":
                context_parts.append(f"{idx}. 📝 [NOTE] {title}")
            elif item_type == "conversation":
                context_parts.append(f"{idx}. 💬 [CONVERSATION] {title}")
            elif item_type == "crystal":
                context_parts.append(f"{idx}. 💎 [CRYSTAL] {title}")
            elif item_type == "shard":
                context_parts.append(f"{idx}. ✨ [SHARD] {title}")
            else:
                context_parts.append(f"{idx}. 📄 [{item_type.upper()}] {title}")
            
            if content:
                context_parts.append(f"   Content: {content}")
            
            context_parts.append("")  # Spacing between items
        
        return "\n".join(context_parts)
    
    @staticmethod
    def format_cognitive_fields_for_context(
        cognitive_fields: List[Dict[str, Any]], 
        max_items: Optional[int] = None
    ) -> str:
        """
        Format cognitive fields with FULL 4-layer structure for agent context.
        
        Cognitive fields represent the user's established cognitive patterns and thinking styles.
        They are structured in 4 layers:
        1. Transparency Layer: Human-readable labels and summaries (HIGHEST PRIORITY)
        2. Cross-Domain Layer: Emergent patterns across different domains
        3. Semantic Metadata: AI-generated abstract dimensions and interpretations
        4. Core Field: Detailed semantic nodes and crosslinks (truncated first if needed)
        
        Args:
            cognitive_fields: List of cognitive field objects with full 4-layer structure
            max_items: Maximum number of fields to format (None = all)
            
        Returns:
            Beautifully formatted string with complete cognitive field metadata
        """
        if not cognitive_fields:
            return ""
        
        effective_max = max_items if max_items is not None else len(cognitive_fields)
        context_parts = ["=== 🧠 COGNITIVE FIELDS (Thinking Patterns) ==="]
        context_parts.append("These are the user's established cognitive patterns and thinking styles:\n")
        
        for idx, field in enumerate(cognitive_fields[:effective_max], 1):
            field_id = field.get("fieldId", "unknown")
            status = field.get("status", "unknown")
            
            # === LAYER 1: TRANSPARENCY LAYER (HIGHEST PRIORITY) ===
            transparency = field.get("transparencyLayer", {})
            human_label = transparency.get("humanLabel", "Unnamed Pattern")
            interpretive_summary = transparency.get("interpretiveSummary", "")
            stability_score = transparency.get("stabilityScore", 0)
            
            context_parts.append(f"{idx}. {human_label}")
            context_parts.append(f"   🆔 Field ID: {field_id} | Status: {status} | Stability: {stability_score:.2f}")
            
            if interpretive_summary:
                # Truncate if very long (but be generous - 800 chars)
                if len(interpretive_summary) > 800:
                    interpretive_summary = interpretive_summary[:800] + "..."
                context_parts.append(f"   📝 Summary: {interpretive_summary}")
            
            # === LAYER 2: CROSS-DOMAIN LAYER (HIGH PRIORITY) ===
            cross_domain = field.get("crossDomainLayer", {})
            emergent_themes = cross_domain.get("emergentThemes", [])
            cross_patterns = cross_domain.get("crossDomainPatterns", [])
            
            if emergent_themes:
                context_parts.append("   🌐 Emergent Themes:")
                for theme in emergent_themes[:3]:  # Show top 3 themes
                    context_parts.append(f"      • {theme}")
                if len(emergent_themes) > 3:
                    context_parts.append(f"      ... and {len(emergent_themes) - 3} more themes")
            
            if cross_patterns:
                context_parts.append("   🔗 Cross-Domain Patterns:")
                for pattern in cross_patterns[:2]:  # Show top 2 patterns
                    pattern_name = pattern.get("name", "unnamed")
                    domains = pattern.get("domains", [])
                    novelty = pattern.get("noveltyScore", 0)
                    description = pattern.get("description", "")
                    
                    context_parts.append(f"      • {pattern_name} (Novelty: {novelty:.2f})")
                    if domains:
                        context_parts.append(f"        Domains: {', '.join(domains)}")
                    if description:
                        # Truncate pattern descriptions
                        if len(description) > 300:
                            description = description[:300] + "..."
                        context_parts.append(f"        {description}")
                
                if len(cross_patterns) > 2:
                    context_parts.append(f"      ... and {len(cross_patterns) - 2} more patterns")
            
            # === LAYER 3: SEMANTIC METADATA (MEDIUM PRIORITY) ===
            semantic = field.get("semanticMetadata", {})
            abstract_dims = semantic.get("abstractDimensions", [])
            confidence_profile = semantic.get("confidenceProfile", {})
            overall_confidence = confidence_profile.get("overall_confidence", 0)
            
            if abstract_dims:
                context_parts.append("   📊 Abstract Dimensions:")
                for dim in abstract_dims[:3]:  # Show top 3 dimensions
                    dim_name = dim.get("dimensionName", "unnamed")
                    dim_value = dim.get("value", 0)
                    dim_conf = dim.get("confidence", 0)
                    context_parts.append(f"      • {dim_name}: {dim_value:.2f} (confidence: {dim_conf:.2f})")
                if len(abstract_dims) > 3:
                    context_parts.append(f"      ... and {len(abstract_dims) - 3} more dimensions")
            
            if overall_confidence > 0:
                context_parts.append(f"   🎯 Overall Confidence: {overall_confidence:.2f}")
            
            # === LAYER 4: CORE FIELD (LOW PRIORITY - truncate heavily if needed) ===
            core_field = field.get("coreField", {})
            field_nodes = core_field.get("fieldNodes", [])
            crosslinks = core_field.get("crosslinks", [])
            
            if field_nodes:
                node_count = len(field_nodes)
                context_parts.append(f"   🔬 Core Field Nodes: {node_count} semantic nodes")
                
                # Only show first 2 nodes in detail (to save space)
                for node in field_nodes[:2]:
                    node_id = node.get("nodeId", "unnamed")
                    coherence = node.get("coherence", 0)
                    entropy = node.get("entropy", 0)
                    context_parts.append(f"      • {node_id} (coherence: {coherence:.2f}, entropy: {entropy:.2f})")
                
                if node_count > 2:
                    context_parts.append(f"      ... and {node_count - 2} more nodes")
            
            if crosslinks:
                link_count = len(crosslinks)
                context_parts.append(f"   🔗 Node Crosslinks: {link_count} relationships between nodes")
                
                # Show first crosslink as example
                if link_count > 0:
                    link = crosslinks[0]
                    source = link.get("sourceNode", "unknown")
                    target = link.get("targetNode", "unknown")
                    rel_type = link.get("relationshipType", "unknown")
                    confidence = link.get("confidence", 0)
                    context_parts.append(f"      Example: {source} --[{rel_type}]--> {target} (confidence: {confidence:.2f})")
            
            context_parts.append("")  # Spacing between fields
        
        return "\n".join(context_parts)
    
    @staticmethod
    def format_assignment_fingerprint_context(fingerprint: Dict[str, Any]) -> str:
        """
        Format assignment fingerprint into readable context for agents.
        
        Provides the agent with rich understanding of project characteristics,
        user preferences, and evolution patterns.
        
        Args:
            fingerprint: Project fingerprint dictionary
            
        Returns:
            Formatted fingerprint context string
        """
        if not fingerprint:
            return ""
        
        context_parts = ["=== 🎯 PROJECT FINGERPRINT (Understanding This Project) ===\n"]
        
        # Core Identity
        domain = fingerprint.get("domain", "unknown")
        complexity = fingerprint.get("complexity_level", "unknown")
        core_intention = fingerprint.get("core_intention", "Not yet defined")
        
        context_parts.append(f"**Domain**: {domain}")
        context_parts.append(f"**Complexity**: {complexity}/10")
        context_parts.append(f"**Core Intention**: {core_intention}")
        
        # Success & Vision
        if fingerprint.get("success_vision"):
            context_parts.append(f"**Success Vision**: {fingerprint['success_vision']}")
        
        # Timeline & Rhythm
        time_horizon = fingerprint.get("time_horizon", "unknown")
        natural_rhythm = fingerprint.get("natural_rhythm", "unknown")
        
        context_parts.append(f"\n**Time Horizon**: {time_horizon}")
        if natural_rhythm != "unknown":
            context_parts.append(f"**Natural Rhythm**: {natural_rhythm}")
        
        # Work Patterns
        if fingerprint.get("collaboration_style"):
            context_parts.append(f"**Collaboration Style**: {fingerprint['collaboration_style']}")
        
        if fingerprint.get("working_style"):
            working_styles = fingerprint["working_style"]
            if isinstance(working_styles, list) and working_styles:
                context_parts.append(f"**Working Style**: {', '.join(working_styles)}")
        
        # Deliverables
        if fingerprint.get("tangible_deliverables"):
            deliverables = fingerprint["tangible_deliverables"]
            if isinstance(deliverables, list) and deliverables:
                context_parts.append(f"\n**Deliverables**: {', '.join(deliverables)}")
        
        # Evolution Settings (IMPORTANT for agent behavior!)
        learning_sensitivity = fingerprint.get("learning_sensitivity")
        if learning_sensitivity is not None:
            context_parts.append(f"\n**Learning Sensitivity**: {learning_sensitivity}/10")
            if learning_sensitivity >= 7:
                context_parts.append("  → User adapts quickly, eager to iterate")
            elif learning_sensitivity >= 4:
                context_parts.append("  → User prefers balanced, moderate adaptation")
            else:
                context_parts.append("  → User prefers stability, careful deliberation")
        
        if fingerprint.get("stability_zones"):
            zones = fingerprint["stability_zones"]
            if isinstance(zones, list) and zones:
                context_parts.append(f"**Stability Zones**: {', '.join(zones)}")
        
        if fingerprint.get("growth_edges"):
            edges = fingerprint["growth_edges"]
            if isinstance(edges, list) and edges:
                context_parts.append(f"**Growth Edges**: {', '.join(edges)}")
        
        context_parts.append("")  # Spacing
        
        return "\n".join(context_parts)
    
    @staticmethod
    def format_enriched_context(
        enrichment_result: Dict[str, Any],
        include_vector_context: bool = True,
        include_shard_context: bool = True,
        include_project_items: bool = True,
        max_total_chars: Optional[int] = None
    ) -> str:
        """
        Format all enriched context with PRIORITY-BASED intelligent budget management.
        
        PRIORITY ORDER (high to low):
        1. User info + Crystals (established behavioral patterns) - ALWAYS INCLUDED
        1.5. A2A Notes (inter-agent communication) - HIGH PRIORITY
        1.6. Chaos insights (serendipitous content) - HIGH PRIORITY
        2. Project Fingerprint + Items (project understanding + attached content) - HIGH PRIORITY
        3. Shards (fresh insights with raw quotes) - HIGH PRIORITY
        4. Vector search: Shards and Stardust - HIGH PRIORITY (fresh insights)
        5. Vector search: Crystals from search - MEDIUM PRIORITY
        6. Vector search: Notes - LOW PRIORITY (truncated if needed)
        7. Vector search: Conversations - LOW PRIORITY (truncated if needed)
        
        Gemini 2.0 Flash has 1M token context (~4M chars). This method ensures
        project items, shards, stardust and crystals are never cut off by deprioritizing notes/conversations.
        
        Args:
            enrichment_result: Result from enrich_context()
            include_vector_context: Whether to include vector search results
            include_shard_context: Whether to include shard search results
            include_project_items: Whether to include project items
            max_total_chars: Maximum total characters (None = 500k, very generous)
            
        Returns:
            Formatted context string with prioritized enriched data
        """
        # Default to 500k chars (~125k tokens) - leaves plenty of room for everything else
        effective_max_chars = max_total_chars if max_total_chars is not None else 500000
        
        # PRIORITY 1: PROJECT ITEMS (HIGHEST PRIORITY - Directly attached to this project)
        # These are items directly attached to this project (notes, conversations, shards).
        # Use these FIRST when making decisions - they are most relevant to this project.
        priority_1_parts = []
        if include_project_items and enrichment_result.get("project_items"):
            project_items_count = len(enrichment_result.get("project_items", []))
            logger.info(
                f"[ContextFormatter] 📋 Including {project_items_count} project items (HIGHEST PRIORITY) - "
                f"directly attached to project"
            )
            priority_1_parts.append("=== 📋 PROJECT ITEMS (HIGHEST PRIORITY - Directly attached to this project) ===")
            priority_1_parts.append("These are items directly attached to this project (notes, conversations, shards).")
            priority_1_parts.append("Use these FIRST when making decisions - they are most relevant to this project.\n")
            project_items_context = ContextFormatter.format_project_items_context(
                enrichment_result["project_items"]
            )
            if project_items_context:
                priority_1_parts.append(project_items_context)
        elif include_project_items:
            logger.debug("[ContextFormatter] 📋 No project items found (include_project_items=True but no items)")
        
        priority_1_text = "\n\n".join(priority_1_parts)
        priority_1_size = len(priority_1_text)
        
        # PRIORITY 1.5: User info and crystals (ALWAYS included, typically ~10-50k chars)
        priority_1_5_parts = []
        if enrichment_result.get("user_info_formatted"):
            logger.debug("[ContextFormatter] 👤 Including user context (user profile and cognitive patterns)")
            priority_1_5_parts.append("=== 👤 USER CONTEXT (User profile and cognitive patterns) ===")
            priority_1_5_parts.append("This section contains the user's profile information and established cognitive patterns.")
            priority_1_5_parts.append("Use this to understand the user's thinking style and preferences.\n")
            priority_1_5_parts.append(enrichment_result["user_info_formatted"])
        
        priority_1_5_text = "\n\n".join(priority_1_5_parts)
        priority_1_5_size = len(priority_1_5_text)
        
        # PRIORITY 2: A2A Notes (HIGH PRIORITY - inter-agent communication)
        priority_2_parts = []
        if enrichment_result.get("a2a_notes"):
            a2a_count = len(enrichment_result.get("a2a_notes", []))
            logger.info(
                f"[ContextFormatter] 🤖 Including {a2a_count} A2A notes (inter-agent communication)"
            )
            priority_2_parts.append("=== 🤖 AGENT NETWORK NOTES (Inter-Agent Communication) ===")
            priority_2_parts.append("These are notes from other agents in the network (chat, orchestrator, etc.).")
            priority_2_parts.append("Use these to understand what other agents have done and coordinate your work.\n")
            a2a_context = ContextFormatter.format_a2a_notes_context(
                enrichment_result["a2a_notes"]
            )
            if a2a_context:
                priority_2_parts.append(a2a_context)
        
        priority_2_text = "\n\n".join(priority_2_parts)
        priority_2_size = len(priority_2_text)
        
        # PRIORITY 3: Project fingerprint (HIGH PRIORITY - project understanding)
        priority_3_parts = []
        
        # Add assignment fingerprint first (if available)
        if enrichment_result.get("assignment_fingerprint"):
            logger.debug("[ContextFormatter] 🎯 Including project fingerprint (project goals, constraints, insights)")
            priority_3_parts.append("=== 🎯 ASSIGNMENT FINGERPRINT (Project Context) ===")
            priority_3_parts.append("This section contains the project's goals, constraints, blockers, and key insights.")
            priority_3_parts.append("Use this to understand what the project is trying to accomplish and what's blocking progress.\n")
            fingerprint_context = ContextFormatter.format_assignment_fingerprint_context(
                enrichment_result["assignment_fingerprint"]
            )
            if fingerprint_context:
                priority_3_parts.append(fingerprint_context)
        
        priority_3_text = "\n\n".join(priority_3_parts)
        priority_3_size = len(priority_3_text)
        
        # PRIORITY 4: Shard search results (HIGH PRIORITY - preserve full shard details)
        priority_4_parts = []
        if include_shard_context and enrichment_result.get("shard_results"):
            shard_count = len(enrichment_result.get("shard_results", []))
            logger.debug(f"[ContextFormatter] 💎 Including {shard_count} shards (fresh insights with raw quotes)")
            priority_4_parts.append("=== GLOBAL SHARDS (Psychological Insights) ===")
            priority_4_parts.append("These are global shards - psychological insights that apply everywhere.")
            priority_4_parts.append("Use these to understand the user's psychological patterns and thinking style.\n")
            shard_context = ContextFormatter.format_shard_context(
                enrichment_result["shard_results"]
            )
            if shard_context:
                priority_4_parts.append(shard_context)
        
        priority_4_text = "\n\n".join(priority_4_parts)
        priority_4_size = len(priority_4_text)
        
        # Calculate remaining budget for vector search results
        used_budget = priority_1_size + priority_1_5_size + priority_2_size + priority_3_size + priority_4_size
        remaining_budget = max(0, effective_max_chars - used_budget)
        
        # PRIORITY 5-7: Vector search results (notes, conversations, crystals)
        # Apply intelligent truncation if budget is tight
        vector_context = ""
        if include_vector_context and enrichment_result.get("vector_search_results"):
            vector_results = enrichment_result["vector_search_results"]
            
            # Separate by content type for prioritization
            crystals_from_search = [r for r in vector_results if r.get("contentType") == "crystal"]
            shards_from_search = [r for r in vector_results if r.get("contentType") == "shard"]
            stardust_from_search = [r for r in vector_results if r.get("contentType") == "stardust"]
            notes_from_search = [r for r in vector_results if r.get("contentType") == "note"]
            convos_from_search = [r for r in vector_results if r.get("contentType") == "conversation"]
            messages_from_search = [r for r in vector_results if r.get("contentType") == "message"]
            
            vector_total = len(vector_results)
            logger.info(
                f"[ContextFormatter] 🔍 Including {vector_total} vector search results "
                f"(shards={len(shards_from_search)}, stardust={len(stardust_from_search)}, "
                f"crystals={len(crystals_from_search)}, notes={len(notes_from_search)}, "
                f"conversations={len(convos_from_search)}, messages={len(messages_from_search)})"
            )
            
            # Format each category
            formatted_parts = []
            
            # Priority 5: Shards and Stardust from vector search (HIGH priority - fresh insights)
            if shards_from_search:
                priority_5_parts = []
                priority_5_parts.append("=== 🔍 SEMANTIC SEARCH: GLOBAL SHARDS (Psychological Insights) ===")
                priority_5_parts.append("These are global shards found via semantic search - psychological insights that apply everywhere.")
                priority_5_parts.append("Use these to understand the user's psychological patterns and thinking style.\n")
                shard_context = ContextFormatter.format_vector_search_context(shards_from_search)
                priority_5_parts.append(shard_context)
                formatted_parts.append(("shard", "\n\n".join(priority_5_parts)))
            
            if stardust_from_search:
                priority_5_parts = []
                priority_5_parts.append("=== PROJECT STARDUST (What You Do) ===")
                priority_5_parts.append("These are project-specific stardust items - project opportunities and potentials scoped to this project.")
                priority_5_parts.append("Use these to understand what the user does in this specific project context.\n")
                stardust_context = ContextFormatter.format_vector_search_context(stardust_from_search)
                priority_5_parts.append(stardust_context)
                formatted_parts.append(("stardust", "\n\n".join(priority_5_parts)))
            
            # Priority 6: Crystals from vector search (medium priority)
            if crystals_from_search:
                priority_6_parts = []
                priority_6_parts.append("=== 🔍 SEMANTIC SEARCH: CRYSTALS (Relevant crystals from user's history) ===")
                priority_6_parts.append("These are crystals found via semantic search.")
                priority_6_parts.append("Use these to understand established patterns.\n")
                crystal_context = ContextFormatter.format_vector_search_context(crystals_from_search)
                priority_6_parts.append(crystal_context)
                formatted_parts.append(("crystal", "\n\n".join(priority_6_parts)))
            
            # Priority 7-8: Notes and conversations (low priority - may truncate)
            if notes_from_search:
                priority_7_parts = []
                priority_7_parts.append("=== 🔍 SEMANTIC SEARCH: NOTES (Relevant notes from user's history) ===")
                priority_7_parts.append("These are notes found via semantic search.")
                priority_7_parts.append("Use these to find relevant information.\n")
                note_context = ContextFormatter.format_vector_search_context(notes_from_search)
                priority_7_parts.append(note_context)
                formatted_parts.append(("note", "\n\n".join(priority_7_parts)))
            
            if convos_from_search:
                priority_8_parts = []
                priority_8_parts.append("=== 🔍 SEMANTIC SEARCH: CONVERSATIONS (Relevant conversations from user's history) ===")
                priority_8_parts.append("These are conversations found via semantic search.")
                priority_8_parts.append("Use these to find relevant context.\n")
                convo_context = ContextFormatter.format_vector_search_context(convos_from_search)
                priority_8_parts.append(convo_context)
                formatted_parts.append(("conversation", "\n\n".join(priority_8_parts)))
            
            # Priority 7.5: Messages from vector search (semantic message search within conversation)
            if messages_from_search:
                priority_7_5_parts = []
                priority_7_5_parts.append("=== 🔍 SEMANTIC SEARCH: MESSAGES (Relevant messages from conversation history) ===")
                priority_7_5_parts.append("These are messages found via semantic search within the conversation.")
                priority_7_5_parts.append("Use these to find relevant context from previous exchanges.\n")
                message_context = ContextFormatter.format_vector_search_context(messages_from_search)
                priority_7_5_parts.append(message_context)
                formatted_parts.append(("message", "\n\n".join(priority_7_5_parts)))
            
            # Assemble vector context with budget awareness
            vector_parts = []
            current_vector_size = 0
            
            for content_type, formatted_text in formatted_parts:
                text_size = len(formatted_text)
                
                # Check if adding this would exceed budget
                if current_vector_size + text_size <= remaining_budget:
                    # Fits completely
                    vector_parts.append(formatted_text)
                    current_vector_size += text_size
                elif content_type in ["shard", "stardust"]:
                    # Shards and stardust are HIGH priority - include even if partial
                    available = remaining_budget - current_vector_size
                    if available > 500:  # At least 500 chars
                        truncated = formatted_text[:available] + f"\n\n... [{content_type.title()} results truncated to preserve other high-priority data]"
                        vector_parts.append(truncated)
                        current_vector_size += len(truncated)
                elif content_type == "crystal":
                    # Crystals are medium priority - include even if partial
                    available = remaining_budget - current_vector_size
                    if available > 1000:  # At least 1k chars
                        truncated = formatted_text[:available] + "\n\n... [Crystal results truncated to preserve shard data]"
                        vector_parts.append(truncated)
                        current_vector_size += len(truncated)
                elif content_type in ["note", "conversation", "message"]:
                    # Notes/conversations/messages are low priority - truncate aggressively or skip
                    available = remaining_budget - current_vector_size
                    if available > 2000:  # Need at least 2k chars to be useful
                        truncated = formatted_text[:available] + f"\n\n... [{content_type.title()} results truncated to preserve shard and crystal data]"
                        vector_parts.append(truncated)
                        current_vector_size += len(truncated)
                    else:
                        # Skip entirely if budget is too tight
                        logger.info(
                            f"[ContextFormatter] Skipping {content_type} results ({text_size} chars) to preserve shard data. "
                            f"Available budget: {available} chars"
                        )
                else:
                    # Unknown content type - log warning and skip
                    logger.warning(
                        f"[ContextFormatter] Unknown vector search content type '{content_type}' - skipping. "
                        f"Available types: crystal, shard, stardust, note, conversation, message"
                    )
            
            vector_context = "\n\n".join(vector_parts)
        
        # PRIORITY 1.6: Chaos insights (HIGH PRIORITY - serendipitous content)
        chaos_context = ""
        if enrichment_result.get("chaos_insight"):
            chaos_context = "=== 🎲 CHAOS INSIGHTS (Serendipitous content) ===\n"
            chaos_context += "This section contains serendipitous insights that may be relevant.\n"
            chaos_context += "Use these to discover unexpected connections.\n\n"
            chaos_context += enrichment_result["chaos_insight"]
        
        # Assemble final context in priority order
        final_parts = []
        included_sections = []
        
        if priority_1_text:  # Project items FIRST (highest priority)
            final_parts.append(priority_1_text)
            included_sections.append("Project Items")
        if priority_1_5_text:  # User context
            final_parts.append(priority_1_5_text)
            included_sections.append("User Context")
        if priority_2_text:  # A2A notes
            final_parts.append(priority_2_text)
            included_sections.append("A2A Notes")
        if chaos_context:  # Chaos insights
            final_parts.append(chaos_context)
            included_sections.append("Chaos Insights")
        if priority_3_text:  # Project fingerprint
            final_parts.append(priority_3_text)
            included_sections.append("Project Fingerprint")
        if priority_4_text:  # Shards
            final_parts.append(priority_4_text)
            included_sections.append("Shards")
        if vector_context:  # Vector search results
            final_parts.append(vector_context)
            included_sections.append("Vector Search")
        
        full_context = "\n\n".join(final_parts)
        
        # Log context breakdown with section list
        logger.info(
            f"[ContextFormatter] ✅ Context assembly complete | "
            f"Total: {len(full_context)} chars | "
            f"Sections included: {', '.join(included_sections)} | "
            f"Project Items: {priority_1_size} chars (PRIORITY 1) | "
            f"User Context: {priority_1_5_size} chars | "
            f"A2A Notes: {priority_2_size} chars | "
            f"Project Fingerprint: {priority_3_size} chars | "
            f"Shards: {priority_4_size} chars | "
            f"Vector: {len(vector_context)} chars | "
            f"Chaos: {len(chaos_context)} chars | "
            f"Budget: {effective_max_chars} chars"
        )
        
        # Final safety check (should rarely trigger with priority system)
        if len(full_context) > effective_max_chars:
            logger.warning(
                f"[ContextFormatter] Context STILL exceeds budget after prioritization: "
                f"{len(full_context)} > {effective_max_chars} chars. Applying hard truncation."
            )
            full_context = full_context[:effective_max_chars] + "\n\n... [Context truncated due to extreme size]"
        
        return full_context


# Create singleton instance
context_formatter = ContextFormatter()
