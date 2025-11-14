"""
Email Campaign Agent for AI-powered email generation.
Generates personalized email content based on user personas and campaign types.
"""

import json
import logging
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field

from agno.agent import Agent
from agno.models.google import Gemini
from app.config import GOOGLE_PROJECT_ID, GOOGLE_LOCATION
from app.agents.gemini_flash_utils import get_gemini_flash_client
from app.utility.util_functions import load_prompt

logger = logging.getLogger(__name__)

class EmailContentData(BaseModel):
    """Model for AI-generated email content data."""
    subject: str = Field(..., description="Email subject line")
    main_content: str = Field(..., description="Main email content as plain text")
    cta_text: str = Field(..., description="Call-to-action button text")

class EmailContent(BaseModel):
    """Model for final email content."""
    subject: str = Field(..., description="Email subject line")
    html_content: str = Field(..., description="HTML email content")
    text_content: str = Field(..., description="Plain text email content")

class EmailCampaignAgent:
    """AI-powered email campaign content generator."""
    
    def __init__(self):
        self.client = get_gemini_flash_client()
        self.agent = Agent(
            name="Email Campaign Agent",
            model=Gemini(
                id="gemini-2.0-flash",
                vertexai=True,
                project_id=GOOGLE_PROJECT_ID,
                location=GOOGLE_LOCATION,
                client=self.client
            ),
            description=load_prompt("email_campaigns/description"),
            instructions=load_prompt("email_campaigns/instructions"),
            add_datetime_to_instructions=True,
            debug_mode=True,
            response_model=EmailContentData,
            parse_response=True
        )
    
    def _create_html_template(self, main_content: str, cta_text: str, user_name: str) -> str:
        """Create clean, minimal HTML template with standardized styling."""
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>HeyContent Email</title>
  <style>
    body {{
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
      line-height: 1.6;
      color: #333333;
      margin: 0;
      padding: 0;
      background-color: #f8f9fa;
    }}
    .email-container {{
      max-width: 600px;
      margin: 40px auto;
      background-color: #ffffff;
      border-radius: 8px;
      box-shadow: 0 2px 10px rgba(0, 0, 0, 0.1);
      overflow: hidden;
    }}
    .header {{
      background-color: #ffffff;
      padding: 40px 40px 20px;
      text-align: center;
      border-bottom: 1px solid #e9ecef;
    }}
    .header h1 {{
      margin: 0;
      font-size: 24px;
      font-weight: 600;
      color: #1a202c;
    }}
    .header p {{
      margin: 8px 0 0;
      font-size: 14px;
      color: #6b7280;
    }}
    .main-content {{
      padding: 40px;
    }}
    .main-content h2 {{
      color: #1a202c;
      font-size: 20px;
      font-weight: 600;
      margin: 0 0 20px;
    }}
    .main-content p {{
      margin: 0 0 16px;
      color: #4a5568;
      font-size: 16px;
    }}
    .main-content p:last-child {{
      margin-bottom: 0;
    }}
    .cta-section {{
      text-align: center;
      padding: 20px 40px 40px;
    }}
    a.cta-button {{
      display: inline-block;
      padding: 12px 24px;
      background: #000;
      color: #fff !important;
      text-decoration: none;
      border-radius: 6px;
      font-weight: 500;
      font-size: 16px;
      border: 2px solid #000;
      transition: background 0.2s, color 0.2s, border 0.2s;
    }}
    a.cta-button:hover {{
      background: #fff;
      color: #000 !important;
      border: 2px solid #000;
    }}
    .footer {{
      background-color: #f8f9fa;
      padding: 30px 40px;
      border-top: 1px solid #e9ecef;
    }}
    .footer p {{
      margin: 0 0 12px;
      font-size: 14px;
      color: #6b7280;
    }}
    .footer p:last-child {{
      margin-bottom: 0;
    }}
    .footer .team-name {{
      font-weight: 600;
      color: #1a202c;
    }}
    .footer a {{
      color: #1a202c;
      text-decoration: none;
    }}
    .footer a:hover {{
      text-decoration: underline;
    }}
    @media only screen and (max-width: 600px) {{
      .email-container {{
        margin: 20px;
      }}
      .header, .main-content, .cta-section, .footer {{
        padding-left: 20px;
        padding-right: 20px;
      }}
    }}
  </style>
</head>
<body>
  <div class="email-container">
    <div class="header">
      <h1>HeyContent</h1>
      <p>Your Creative OS. Built to think with you.</p>
    </div>
    
    <div class="main-content">
      {main_content}
    </div>
    
    <div class="cta-section">
      <a href="https://www.heycontext.co/dashboard/chat" class="cta-button">{cta_text}</a>
    </div>
    
    <div class="footer">
      <p class="team-name">The HeyContent Team</p>
      <p>We're a small team passionate about helping creators succeed! Your feedback helps us improve - reply to this email anytime.</p>
      <p>Join our creator community: <a href="https://discord.gg/nfFf2vfHAA">Discord</a></p>
      <p><a href="https://heycontext.co/unsubscribe">Unsubscribe</a></p>
    </div>
  </div>
</body>
</html>"""

    def _create_text_template(self, main_content: str, cta_text: str, user_name: str) -> str:
        """Create clean text template."""
        # Convert HTML to plain text
        import re
        text_content = re.sub(r'<[^>]+>', '', main_content)
        text_content = re.sub(r'\s+', ' ', text_content).strip()
        
        return f"""HeyContent - Your Creative OS. Built to think with you.

{text_content}

{cta_text}: https://heycontext.co/dashboard

---

The HeyContent Team

We're a small team passionate about helping creators succeed! Your feedback helps us improve - reply to this email anytime.

Join our creator community: https://discord.gg/nfFf2vfHAA

Unsubscribe: https://heycontext.co/unsubscribe"""

    def validate_email_content(self, email_content: EmailContent) -> Dict[str, Any]:
        """
        Validate that generated email content contains all required elements.
        
        Args:
            email_content: The generated email content to validate
            
        Returns:
            Dict with validation results
        """
        validation_results = {
            "is_valid": True,
            "errors": [],
            "warnings": []
        }
        
        # Check HTML content for required elements
        html = email_content.html_content
        
        # Essential brand elements (case-insensitive)
        essential_elements = [
            ("HeyContent", "HeyContent branding"),
            ("The HeyContent Team", "Team signature"),
            ("discord.gg/nfFf2vfHAA", "Discord community link"),
            ("heycontext.co", "HeyContext domain")
        ]
        
        for element, description in essential_elements:
            if element.lower() not in html.lower():
                validation_results["errors"].append(f"Missing {description}")
                validation_results["is_valid"] = False
        
        # Check subject line length - more lenient
        if len(email_content.subject) > 70:
            validation_results["warnings"].append(f"Subject line very long ({len(email_content.subject)} chars)")
        
        # Check for placeholder text
        placeholders = ["[NAME]", "[PERSONA]", "[PLACEHOLDER]", "TODO", "FIXME"]
        for placeholder in placeholders:
            if placeholder in html or placeholder in email_content.text_content:
                validation_results["errors"].append(f"Contains placeholder text: {placeholder}")
                validation_results["is_valid"] = False
        
        # Check text content has required elements
        text = email_content.text_content
        if "The HeyContent Team" not in text:
            validation_results["errors"].append("Text content missing team signature")
            validation_results["is_valid"] = False
        
        if "discord.gg/nfFf2vfHAA" not in text:
            validation_results["errors"].append("Text content missing Discord link")
            validation_results["is_valid"] = False
        
        return validation_results
    
    def generate_fallback_email(self, user_name: str, email_type: str) -> EmailContent:
        """
        Generate a fallback email when AI generation fails or validation fails.
        
        Args:
            user_name: The user's name
            email_type: Type of email (welcome_email or persona_welcome_email)
            
        Returns:
            EmailContent with fallback content
        """
        if email_type == "welcome_email":
            subject = f"Welcome to HeyContent, {user_name}!"
            main_content = f"""<h2>Welcome to HeyContent, {user_name}!</h2>
<p>We're excited to have you join our community of creators using AI to build amazing content.</p>
<p>HeyContent offers powerful tools including <strong>Chat with Content</strong> for strategy advice, <strong>Smart Notes</strong> for AI-powered content planning, and <strong>Content Hub</strong> for deep platform insights to help you create engaging content and grow your audience.</p>
<p>Ready to start creating? Your dashboard is waiting for you.</p>"""
            cta_text = "Get Started"
        else:  # persona_welcome_email
            subject = f"Your persona is ready, {user_name}!"
            main_content = f"""<h2>Your persona is ready, {user_name}!</h2>
<p>Congratulations on completing your content persona! You're now ready to create content that truly reflects your unique voice and goals.</p>
<p>Your personalized dashboard is ready with <strong>Chat with Content</strong>, <strong>Smart Notes</strong>, and <strong>Content Hub</strong> tailored to your content style and audience.</p>
<p>Let's start creating content that resonates with your audience and helps you achieve your goals.</p>"""
            cta_text = "Start Creating"
        
        html_content = self._create_html_template(main_content, cta_text, user_name)
        text_content = self._create_text_template(main_content, cta_text, user_name)
        
        return EmailContent(
            subject=subject,
            html_content=html_content,
            text_content=text_content
        )
        
    def generate_welcome_email(
        self, 
        user_name: str, 
        user_email: str
    ) -> EmailContent:
        """
        Generate a personalized welcome email for new users.
        
        Args:
            user_name: The user's name
            user_email: The user's email address
            
        Returns:
            EmailContent object with subject, html_content, and text_content
        """
        try:
            user_prompt = f"""
Email Type: welcome_email

User Information:
- Name: {user_name}
- Email: {user_email}

Generate a warm, welcoming email that introduces them to HeyContent and gets them excited about creating content with AI. Focus on the community aspect and key platform features like Chat with Content, Smart Notes, Content Hub, and Partnership Hub.

Focus on what makes HeyContent special for creators and how it can help them succeed.
"""
            
            response = self.agent.run(user_prompt)
            
            # Extract content from response
            if hasattr(response, 'get_content_as_string'):
                response_text = response.get_content_as_string()
            elif hasattr(response, 'content'):
                response_text = str(response.content)
            else:
                response_text = str(response)
            
            # Parse JSON response
            try:
                email_data = json.loads(response_text)
                content_data = EmailContentData(**email_data)
                
                # Create final email using template
                html_content = self._create_html_template(content_data.main_content, content_data.cta_text, user_name)
                text_content = self._create_text_template(content_data.main_content, content_data.cta_text, user_name)
                
                email_content = EmailContent(
                    subject=content_data.subject,
                    html_content=html_content,
                    text_content=text_content
                )
                
                # Validate the generated content
                validation_results = self.validate_email_content(email_content)
                
                if validation_results["is_valid"]:
                    if validation_results["warnings"]:
                        logger.warning(f"Email validation warnings: {validation_results['warnings']}")
                    return email_content
                else:
                    logger.error(f"Email validation failed: {validation_results['errors']}")
                    logger.info("Using fallback email template")
                    return self.generate_fallback_email(user_name, "welcome_email")
                    
            except json.JSONDecodeError:
                logger.error(f"Failed to parse JSON response: {response_text}")
                logger.info("Using fallback email template")
                return self.generate_fallback_email(user_name, "welcome_email")
                
        except Exception as e:
            logger.error(f"Error generating welcome email: {str(e)}")
            logger.info("Using fallback email template")
            return self.generate_fallback_email(user_name, "welcome_email")
    
    def generate_persona_welcome_email(
        self, 
        user_name: str, 
        user_email: str,
        persona_data: Dict[str, Any]
    ) -> EmailContent:
        """
        Generate a personalized welcome email based on user's persona.
        
        Args:
            user_name: The user's name
            user_email: The user's email address
            persona_data: User's persona information
            
        Returns:
            EmailContent object with subject, html_content, and text_content
        """
        try:
            # Format persona data for the AI
            persona_info = self._format_persona_data(persona_data)
            
            user_prompt = f"""
Email Type: persona_welcome_email

User Information:
- Name: {user_name}
- Email: {user_email}

Persona Details:
{persona_info}

Generate a personalized email that celebrates their completed persona and provides specific next steps based on their content goals, audience, and preferred formats. Reference parts of their persona naturally in the email.

Make it feel personal and encouraging, like a friend congratulating them on this milestone.
"""
            
            response = self.agent.run(user_prompt)
            
            # Extract content from response
            if hasattr(response, 'get_content_as_string'):
                response_text = response.get_content_as_string()
            elif hasattr(response, 'content'):
                response_text = str(response.content)
            else:
                response_text = str(response)
            
            # Parse JSON response
            try:
                email_data = json.loads(response_text)
                content_data = EmailContentData(**email_data)
                
                # Create final email using template
                html_content = self._create_html_template(content_data.main_content, content_data.cta_text, user_name)
                text_content = self._create_text_template(content_data.main_content, content_data.cta_text, user_name)
                
                email_content = EmailContent(
                    subject=content_data.subject,
                    html_content=html_content,
                    text_content=text_content
                )
                
                # Validate the generated content
                validation_results = self.validate_email_content(email_content)
                
                if validation_results["is_valid"]:
                    if validation_results["warnings"]:
                        logger.warning(f"Email validation warnings: {validation_results['warnings']}")
                    return email_content
                else:
                    logger.error(f"Email validation failed: {validation_results['errors']}")
                    logger.info("Using fallback email template")
                    return self.generate_fallback_email(user_name, "persona_welcome_email")
                    
            except json.JSONDecodeError:
                logger.error(f"Failed to parse JSON response: {response_text}")
                logger.info("Using fallback email template")
                return self.generate_fallback_email(user_name, "persona_welcome_email")
                
        except Exception as e:
            logger.error(f"Error generating persona welcome email: {str(e)}")
            logger.info("Using fallback email template")
            return self.generate_fallback_email(user_name, "persona_welcome_email")
    
    def _format_persona_data(self, persona_data: Dict[str, Any]) -> str:
        """Format persona data for AI consumption."""
        formatted_lines = []
        
        # Basic persona info
        if persona_data.get('current_name'):
            formatted_lines.append(f"- Persona Name: {persona_data['current_name']}")
        if persona_data.get('current_description'):
            formatted_lines.append(f"- Description: {persona_data['current_description']}")
        if persona_data.get('experience_level'):
            formatted_lines.append(f"- Experience Level: {persona_data['experience_level']}")
        
        # Content style
        if persona_data.get('content_tone'):
            formatted_lines.append(f"- Content Tone: {persona_data['content_tone']}")
        if persona_data.get('content_voice'):
            formatted_lines.append(f"- Content Voice: {persona_data['content_voice']}")
        if persona_data.get('content_formats'):
            formats = ', '.join(persona_data['content_formats'])
            formatted_lines.append(f"- Content Formats: {formats}")
        
        # Topics and audience
        if persona_data.get('primary_topics'):
            topics = ', '.join(persona_data['primary_topics'])
            formatted_lines.append(f"- Primary Topics: {topics}")
        if persona_data.get('secondary_topics'):
            topics = ', '.join(persona_data['secondary_topics'])
            formatted_lines.append(f"- Secondary Topics: {topics}")
        if persona_data.get('audience_type'):
            formatted_lines.append(f"- Target Audience: {persona_data['audience_type']}")
        
        # Goals and value
        if persona_data.get('goals'):
            goals = ', '.join(persona_data['goals'])
            formatted_lines.append(f"- Goals: {goals}")
        if persona_data.get('unique_value'):
            formatted_lines.append(f"- Unique Value: {persona_data['unique_value']}")
        
        return '\n'.join(formatted_lines) if formatted_lines else "No persona data available"

# Global instance
email_campaign_agent = EmailCampaignAgent()

