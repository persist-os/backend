"""
Instagram Response Parser Utilities

This module contains utility functions for parsing Instagram agent responses.
"""

from typing import Dict, Any
from app.models.instagram_models import InsightCardData, RelatedItem


def create_fallback_insight(analyses_count: int) -> InsightCardData:
    """
    Create a fallback insight when parsing fails.
    
    Args:
        analyses_count: Number of analyses that were processed
        
    Returns:
        InsightCardData: A fallback insight
    """
    return InsightCardData(
        platform="instagram",
        title="Content Analysis Complete",
        impact="Impact: medium",
        highlightColor="bg-heycontent-light-yellow",
        whyNow=["Analysis of your Instagram content has been completed"],
        actionSteps=["Review the individual post analyses for specific recommendations"],
        expectedOutcome="Better understanding of your content performance",
        outcomeColor="bg-heycontent-light-green",
        sourceDetails=["Based on analysis of your Instagram posts"],
        relatedItems=[RelatedItem(label="Posts Analyzed", value=str(analyses_count))]
    )


def parse_insight_data(insight_data: Dict[str, Any]) -> InsightCardData:
    """
    Parse a single insight data dictionary into an InsightCardData object.
    
    Args:
        insight_data: Dictionary containing insight data
        
    Returns:
        InsightCardData: Parsed insight data
    """
    # Ensure all required fields are present
    insight_data.setdefault('platform', 'instagram')
    insight_data.setdefault('highlightColor', 'bg-heycontent-light-yellow')
    insight_data.setdefault('outcomeColor', 'bg-heycontent-light-green')
    insight_data.setdefault('relatedItems', [])
    insight_data.setdefault('whyNow', [])
    insight_data.setdefault('actionSteps', [])
    insight_data.setdefault('sourceDetails', [])
    insight_data.setdefault('expectedOutcome', 'Improved content performance and engagement')
    
    # Convert relatedItems to RelatedItem objects
    related_items = []
    for item in insight_data.get('relatedItems', []):
        if isinstance(item, dict):
            related_items.append(RelatedItem(
                label=item.get('label', ''),
                value=item.get('value', '')
            ))
    
    return InsightCardData(
        platform=insight_data.get('platform', 'instagram'),
        title=insight_data.get('title', 'Content Insight'),
        impact=insight_data.get('impact', 'Impact: medium'),
        highlightColor=insight_data.get('highlightColor', 'bg-heycontent-light-yellow'),
        whyNow=insight_data.get('whyNow', []),
        actionSteps=insight_data.get('actionSteps', []),
        expectedOutcome=insight_data.get('expectedOutcome', 'Improved content performance and engagement'),
        outcomeColor=insight_data.get('outcomeColor', 'bg-heycontent-light-green'),
        sourceDetails=insight_data.get('sourceDetails', []),
        relatedItems=related_items
    ) 