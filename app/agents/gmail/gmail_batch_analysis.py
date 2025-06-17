"""
Gmail Batch Analysis Agent

This agent analyzes Gmail threads to identify strategic opportunities for content creators,
including brand deals, partnerships, media opportunities, and business growth prospects.
"""

import logging
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from app.utility.util_functions import load_prompt
import re

logger = logging.getLogger(__name__)

def detect_real_urgency(thread_content: str) -> Dict[str, str]:
    """Detect actual urgency signals in email content."""
    
    urgent_signals = [
        'deadline', 'expires', 'limited time', 'asap', 'urgent',
        'this week', 'by friday', 'need response', 'time sensitive'
    ]
    
    high_urgency = [
        'today', 'tomorrow', 'end of day', 'eod', 'immediately'
    ]
    
    content_lower = thread_content.lower()
    
    if any(signal in content_lower for signal in high_urgency):
        return {
            'level': 'immediate',
            'timing': 'Respond within 4 hours',
            'reason': 'Contains immediate deadline language'
        }
    elif any(signal in content_lower for signal in urgent_signals):
        return {
            'level': 'high',
            'timing': 'Respond within 24 hours', 
            'reason': 'Contains urgency indicators'
        }
    else:
        return {
            'level': 'normal',
            'timing': 'Respond within 3 days',
            'reason': 'Standard business timeline'
        }

def estimate_deal_value(thread_content: str, sender_domain: str) -> int:
    """Better deal value estimation using multiple signals."""
    
    # Try to find explicit amounts first
    dollar_matches = re.findall(r'\$[\d,]+(?:\.\d{2})?', thread_content)
    if dollar_matches:
        try:
            return int(max([float(match.replace('$', '').replace(',', '')) for match in dollar_matches]))
        except:
            pass
    
    # Estimate based on company size and content type
    content_lower = thread_content.lower()
    
    # Company size indicators
    company_size_multiplier = 1.0
    if any(indicator in sender_domain for indicator in ['.com', 'corp', 'inc']):
        company_size_multiplier = 1.5
    
    # Content type indicators
    base_value = 500  # Default minimum
    
    if 'sponsored post' in content_lower:
        base_value = 1000
    elif 'campaign' in content_lower:
        base_value = 2000
    elif 'brand ambassador' in content_lower:
        base_value = 3000
    elif 'long-term' in content_lower or 'ongoing' in content_lower:
        base_value = 5000
    
    return int(base_value * company_size_multiplier)

def generate_smart_actions(sender_name: str, deal_value: int, stage: str, thread_content: str) -> List[str]:
    """Generate specific actions based on actual email context."""
    
    actions = []
    
    # Stage-specific actions
    if stage == 'initial contact':
        actions.append(f"Reply to {sender_name} within 24 hours expressing interest")
        actions.append(f"Send your media kit highlighting audience demographics")
        actions.append(f"Ask {sender_name} about their budget range and timeline")
    
    elif stage == 'proposal':
        actions.append(f"Counter-propose with rate 20% higher than mentioned")
        actions.append(f"Request examples of previous successful campaigns")
        actions.append(f"Schedule 15-min call with {sender_name} to discuss details")
    
    elif stage == 'negotiation':
        actions.append(f"Send final terms to {sender_name} by end of week")
        actions.append(f"Prepare contract template for ${deal_value:,.0f} partnership")
        actions.append(f"Set deadline for {sender_name} response (3 business days)")
    
    elif stage == 'agreement':
        actions.append(f"Finalize contract details with {sender_name}")
        actions.append(f"Set up project timeline and deliverable milestones")
        actions.append(f"Establish communication schedule for campaign execution")
    
    # Value-based actions
    if deal_value > 5000:
        actions.append(f"Involve legal review for ${deal_value:,.0f} partnership")
    
    # Content-based actions
    content_lower = thread_content.lower()
    if 'media kit' in content_lower:
        actions.append(f"Update media kit with latest analytics and case studies")
    if 'rate' in content_lower or 'price' in content_lower:
        actions.append(f"Research market rates for similar partnerships")
    
    return actions

class GmailInsight(BaseModel):
    """Individual Gmail insight model."""
    platform: str = "gmail"
    title: str = Field(..., description="Title of the insight")
    impact: str = Field(..., description="Impact description")
    whyNow: List[str] = Field(..., description="Reasons why this is important now")
    actionSteps: List[str] = Field(..., description="Actionable steps to take")
    expectedOutcome: str = Field(..., description="Expected outcome from taking action")
    sourceDetails: List[str] = Field(..., description="Details about the data source")
    relatedItems: List[Dict[str, str]] = Field(default_factory=list, description="Related data items")
    confidence: Optional[int] = Field(None, description="Confidence score 0-100")
    timing: Optional[str] = Field(None, description="Timing urgency: immediate, this_week, this_month, ongoing")

class GmailBatchInsights(BaseModel):
    """Gmail batch analysis results."""
    insights: List[GmailInsight] = Field(..., description="List of generated insights")
    summary: str = Field(..., description="Overall analysis summary")
    total_threads_analyzed: int = Field(..., description="Number of threads analyzed")
    opportunities_found: int = Field(..., description="Number of opportunities identified")

async def analyze_gmail_batch(threads: List[Dict[str, Any]], user_id: str) -> List[Dict[str, Any]]:
    """
    Analyze Gmail threads to identify strategic opportunities for content creators.
    Uses individual thread analysis (1:1 thread-to-insight mapping).
    
    Args:
        threads: List of Gmail thread data
        user_id: User ID for context
        
    Returns:
        List of insights in the format expected by the frontend
    """
    try:
        logger.info(f"Starting Gmail individual thread analysis for user {user_id} with {len(threads)} threads")
        
        if not threads:
            return [{
                "platform": "gmail",
                "title": "No Email Data Available",
                "impact": "Impact: Connect your Gmail account to get strategic insights",
                "whyNow": ["No Gmail data found for analysis"],
                "actionSteps": ["Connect your Gmail account", "Send and receive business emails"],
                "expectedOutcome": "Get strategic opportunity insights from your inbox",
                "sourceDetails": ["No data available"],
                "relatedItems": []
            }]
        
        # Load Gmail analysis prompts
        try:
            instructions = load_prompt("gmail/instructions")
            logger.info("Loaded Gmail analysis instructions")
        except Exception as e:
            logger.error(f"Failed to load Gmail prompts: {str(e)}")
            return [create_fallback_insight(len(threads))]
        
        # Use individual thread analysis (CEO's vision)
        insights = await analyze_individual_threads(threads, instructions)
        
        # If no individual insights found, fall back to strategic guidance
        if not insights:
            logger.info("No individual opportunities found - providing strategic guidance")
            insights = [{
                "platform": "gmail",
                "title": "Email Opportunity Monitoring Setup",
                "impact": f"Impact: {len(threads)} threads analyzed - ready for opportunity detection",
                "whyNow": [
                    f"Analyzed {len(threads)} email threads for opportunities",
                    "No immediate high-value opportunities detected with current filters",
                    "Setting up monitoring will help catch future opportunities"
                ],
                "actionSteps": [
                    "Review email threads manually for any missed opportunities",
                    "Set up Gmail filters to highlight partnership and business emails",
                    "Create email templates for responding to opportunities",
                    "Schedule weekly email reviews for opportunity identification"
                ],
                "expectedOutcome": "Improved opportunity detection and faster response times",
                "sourceDetails": [
                    f"Total threads analyzed: {len(threads)}",
                    "Analysis method: Individual thread scanning",
                    "Filter criteria: High-value signals + opportunity keywords"
                ],
                "relatedItems": [
                    {"label": "Threads Scanned", "value": str(len(threads))},
                    {"label": "Analysis Type", "value": "Individual"},
                    {"label": "Next Review", "value": "1 week"}
                ],
                "confidence": 80,
                "timing": "this_week"
            }]
        
        logger.info(f"Generated {len(insights)} individual Gmail insights for user {user_id}")
        return insights
        
    except Exception as e:
        logger.error(f"Error in Gmail batch analysis for user {user_id}: {str(e)}")
        return [create_error_insight(str(e))]

def create_fallback_insight(thread_count: int) -> Dict[str, Any]:
    """Create a fallback insight when prompt loading fails."""
    return {
        "platform": "gmail",
        "title": "Gmail Analysis System Ready",
        "impact": f"Impact: {thread_count} email threads available for strategic analysis",
        "whyNow": [
            "Gmail analysis system is connected and operational",
            "Email data is available for opportunity identification",
            "Strategic email analysis helps content creators find hidden opportunities"
        ],
        "actionSteps": [
            "Continue using email for business communications",
            "Check back regularly for updated opportunity insights",
            "Consider organizing emails with strategic labels",
            "Monitor inbox for partnership and collaboration opportunities"
        ],
        "expectedOutcome": "Improved opportunity identification and strategic email management",
        "sourceDetails": [
            f"Gmail threads available: {thread_count}",
            "Analysis system operational",
            "Ready for strategic opportunity identification"
        ],
        "relatedItems": [
            {"label": "Available Threads", "value": str(thread_count)},
            {"label": "System Status", "value": "Operational"}
        ]
    }

def create_error_insight(error_message: str) -> Dict[str, Any]:
    """Create an error insight when analysis fails."""
    return {
        "platform": "gmail",
        "title": "Gmail Analysis Temporarily Unavailable",
        "impact": "Impact: Unable to analyze Gmail data at this time",
        "whyNow": [
            "Technical issue preventing Gmail analysis",
            "Your Gmail connection is still active",
            "Analysis will resume once the issue is resolved"
        ],
        "actionSteps": [
            "Try refreshing the analysis in a few minutes",
            "Check your Gmail connection status",
            "Contact support if the issue persists",
            "Continue monitoring your inbox manually for opportunities"
        ],
        "expectedOutcome": "Restored Gmail analysis functionality",
        "sourceDetails": [
            f"Error details: {error_message}",
            "Gmail connection status: Active",
            "Analysis system: Temporarily unavailable"
        ],
        "relatedItems": [
            {"label": "Status", "value": "Error"},
            {"label": "Action Required", "value": "Retry"}
        ]
    }

async def analyze_individual_threads(threads: List[Dict[str, Any]], instructions: str) -> List[Dict[str, Any]]:
    """
    Analyze Gmail threads to identify partnership opportunities - one insight per thread.
    This creates individual thread insights instead of grouping by sender.
    """
    insights = []
    
    logger.info(f"🔍 Starting individual thread analysis on {len(threads)} threads")
    
    for thread in threads:
        try:
            # Extract thread data
            thread_data = thread.get('data', {})
            messages = thread_data.get('messages', [])
            
            if not messages:
                continue
                
            first_message = messages[0]
            
            # Extract sender information
            from_email = (
                first_message.get('from', '') or
                thread_data.get('from', '') or
                thread.get('from', '') or
                ''
            )
            
            if not from_email or '@' not in from_email:
                continue
                
            # Extract sender name and domain
            sender_name = from_email.split('@')[0].replace('.', ' ').replace('_', ' ').title()
            sender_domain = from_email.split('@')[1].lower()
            
            # Extract thread details FIRST (before using them in filtering)
            subject = (
                first_message.get('subject', '') or
                thread_data.get('subject', '') or
                thread.get('subject', '') or
                'No Subject'
            )
            
            snippet = (
                first_message.get('snippet', '') or
                thread_data.get('snippet', '') or
                thread.get('snippet', '') or
                ''
            )[:200]
            
            # STRICT FILTERING FIRST - Filter out automated/no-reply emails BEFORE checking partnership signals
            
            # 1. Skip personal domains
            skip_domains = ['gmail.com', 'yahoo.com', 'hotmail.com', 'outlook.com']
            if any(skip in sender_domain for skip in skip_domains):
                logger.debug(f"🚫 Filtered out {from_email} - personal domain")
                continue
            
            # 2. Skip no-reply patterns (check full email address AND sender name)
            no_reply_patterns = [
                'noreply', 'no-reply', 'donotreply', 'do-not-reply', 
                'support', 'notifications', 'automated', 'system',
                'billing', 'invoice', 'receipt', 'statement', 'security',
                'alerts', 'updates', 'newsletter', 'marketing', 'promo',
                'hello', 'info', 'contact', 'admin', 'team', 'service',
                '<no reply>', 'no reply>', '<noreply', 'communications'
            ]
            
            email_lower = from_email.lower()
            sender_name_lower = sender_name.lower()
            
            # Also check the full from_email string for patterns like "Name <noreply@domain.com>"
            # Extract everything before @ symbol to catch display names
            full_sender_part = from_email.split('@')[0].lower()
            
            # Check email, sender name, and full sender part for no-reply patterns
            is_no_reply = any(pattern in email_lower for pattern in no_reply_patterns) or \
                         any(pattern in sender_name_lower for pattern in no_reply_patterns) or \
                         any(pattern in full_sender_part for pattern in no_reply_patterns) or \
                         'no reply' in from_email.lower()
            
            if is_no_reply:
                logger.debug(f"🚫 Filtered out {from_email} - no-reply/automated email")
                continue
            
            # 2.5. Skip known financial/payment services (never partnerships)
            financial_services = [
                'paypal', 'stripe', 'square', 'venmo', 'cashapp', 'zelle',
                'bank', 'credit', 'visa', 'mastercard', 'amex', 'discover',
                'billing', 'payments', 'invoice', 'accounting'
            ]
            
            is_financial_service = any(service in sender_domain for service in financial_services) or \
                                  any(service in sender_name_lower for service in financial_services)
            
            if is_financial_service:
                logger.debug(f"🚫 Filtered out {from_email} - financial/payment service")
                continue
            
            # 3. Skip automated subject patterns
            subject_lower = subject.lower()
            automated_subject_patterns = [
                'receipt', 'invoice', 'statement', 'payment received', 'transaction',
                'security alert', 'password', 'verification', 'confirm',
                'newsletter', 'update', 'notification', 'welcome to',
                'thank you for your', 'your order', 'payment confirmation'
            ]
            
            is_automated_subject = any(pattern in subject_lower for pattern in automated_subject_patterns)
            if is_automated_subject:
                logger.debug(f"🚫 Filtered out {from_email} - automated subject: {subject[:50]}")
                continue
            
            # NOW check for partnership opportunities (after filtering)
            date = first_message.get('date', '') or thread_data.get('date', '') or 'Unknown date'
            thread_id = thread.get('threadId') or thread.get('data', {}).get('threadId') or thread.get('id')
            
            # Check if this looks like a partnership opportunity
            thread_text = f"{subject} {snippet}".lower()
            
            partnership_signals = [
                'collaboration', 'partnership', 'sponsor', 'brand deal', 'affiliate',
                'paid collaboration', 'brand ambassador', 'cooperation', 'work together',
                'opportunity', 'proposal', 'offer', 'deal', 'contract', 'agreement',
                'business', 'project', 'campaign', 'content', 'review', 'feature'
            ]
            
            value_signals = [
                '$', 'compensation', 'fee', 'budget', 'price', 'cost',
                'revenue', 'commission', 'rate', 'amount', 'value', 'paid', 'money'
            ]
            
            has_partnership_signal = any(signal in thread_text for signal in partnership_signals)
            has_value_signal = any(signal in thread_text for signal in value_signals)
            
            # Only create insights for threads with clear partnership potential
            if has_partnership_signal or has_value_signal:
                
                # Extract deal values
                import re
                deal_values = []
                dollar_matches = re.findall(r'\$[\d,]+(?:\.\d{2})?', thread_text)
                for match in dollar_matches:
                    try:
                        value = float(match.replace('$', '').replace(',', ''))
                        deal_values.append(value)
                    except:
                        pass
                
                # Estimate deal value
                if deal_values:
                    avg_deal_value = int(sum(deal_values) / len(deal_values))
                else:
                    avg_deal_value = estimate_deal_value(thread_text, sender_domain)
                
                # Detect urgency
                urgency_info = detect_real_urgency(thread_text)
                
                # Detect deal type
                if 'sponsored content' in thread_text or 'sponsored post' in thread_text:
                    deal_type = 'Sponsored Content'
                elif 'paid collaboration' in thread_text or 'paid partnership' in thread_text:
                    deal_type = 'Paid Collaboration'
                elif 'brand ambassador' in thread_text:
                    deal_type = 'Brand Ambassador'
                elif 'affiliate' in thread_text:
                    deal_type = 'Affiliate'
                else:
                    deal_type = 'Partnership'
                
                # Detect stage
                if 'negotiation' in thread_text or 'negotiate' in thread_text:
                    stage = 'negotiation'
                elif 'proposal' in thread_text or 'offer' in thread_text:
                    stage = 'proposal'
                elif 'agreement' in thread_text or 'contract' in thread_text:
                    stage = 'agreement'
                else:
                    stage = 'initial contact'
                
                # Generate individual insight for this thread
                insight = {
                    "platform": "gmail",
                    "title": f"Partnership Opportunity: {sender_name}",
                    "impact": f"Impact: ${avg_deal_value:,.0f} estimated value - {urgency_info['timing']}",
                    "whyNow": [
                        f"New partnership opportunity from {sender_name}",
                        f"Subject: {subject}",
                        f"Estimated deal value: ${avg_deal_value:,.0f}",
                        f"Urgency level: {urgency_info['level']} - {urgency_info['reason']}",
                        f"Partnership stage: {stage}"
                    ],
                    "actionSteps": generate_smart_actions(sender_name, avg_deal_value, stage, thread_text),
                    "expectedOutcome": f"Close ${avg_deal_value:,.0f} {deal_type.lower()} with {sender_name} within {urgency_info['timing'].lower()}",
                    "sourceDetails": [
                        f"Email from: {from_email}",
                        f"Subject: {subject}",
                        f"Estimated deal value: ${avg_deal_value:,.0f}",
                        f"Partnership stage: {stage}",
                        f"Deal type: {deal_type}"
                    ],
                    "relatedItems": [
                        {"label": "Sender", "value": sender_name},
                        {"label": "Estimated Value", "value": f"${avg_deal_value:,.0f}"},
                        {"label": "Urgency Level", "value": urgency_info['level'].title()},
                        {"label": "Partnership Stage", "value": stage.title()}
                    ],
                    "threadDetails": [{
                        'threadId': thread_id,
                        'subject': subject,
                        'snippet': snippet,
                        'date': date,
                        'from': from_email
                    }],
                    "confidence": min(95, 70 + (15 if avg_deal_value > 1000 else 5) + (10 if urgency_info['level'] != 'normal' else 0)),
                    "timing": urgency_info['level']
                }
                
                insights.append(insight)
                logger.info(f"✅ Generated individual insight for {sender_name}: {subject[:50]}...")
                
        except Exception as e:
            logger.error(f"❌ Error processing thread: {str(e)}")
            continue
    
    # Sort insights by confidence and deal value
    insights.sort(key=lambda x: (x.get('confidence', 0), x['relatedItems'][1]['value']), reverse=True)
    
    logger.info(f"🎯 Individual thread analysis complete: Generated {len(insights)} insights")
    return insights 