from pydantic import BaseModel

class AudiencePlatformOutput(BaseModel):
    rewritten_note: str
    audience_summary: str
    psychographics: str
    ideal_content_tone: str
    top_platforms: str
    platform_rationale: str
    posting_strategy: str
    caution_notes: str

class PillarIntentOutput(BaseModel):
    rewritten_note: str
    detected_theme: str
    relationship_to_existing_pillars: str
    alignment_score: float
    creator_intent: str
    potential_audience_response: str
    long_term_impact: str
    follow_up_actions: str

class StyleFormatOutput(BaseModel):
    rewritten_note: str
    aesthetic_tags: str
    recommended_formats: str
    tone_description: str
    sensory_style: str
    production_notes: str
    cautionary_flags: str

class TimingTrendOutput(BaseModel):
    rewritten_note: str
    ideal_posting_window: str
    trend_maturity: str
    trend_context_notes: str
    event_or_season_alignment: str
    reactive_vs_evergreen: str
    urgency_level: str
    optimization_tips: str

class BrandOptimizationOutput(BaseModel):
    rewritten_note: str
    mentioned_brand: str
    product_focus: str
    audience_alignment_summary: str
    creative_campaign_ideas: str
    recommended_tone: str
    CTA_examples: str
    monetization_notes: str
    brand_risks_or_misalignments: str

class ContentRemixOutput(BaseModel):
    rewritten_note: str
    original_reference_summary: str
    reuse_freshness_score: float
    remix_suggestions: str
    format_details: str
    risk_flags: str
    upgrade_opportunities: str

class ClarityFrictionOutput(BaseModel):
    rewritten_note: str
    confidence_score: float
    detected_emotion: str
    major_friction_points: str
    follow_up_questions: str
    next_agent_recommendation: str
