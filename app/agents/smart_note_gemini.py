from google import genai
from google.genai import types
import os
from typing import Optional, Dict, Any
from dotenv import load_dotenv
from app.utility.google_credentials import get_credentials

# Load environment variables
load_dotenv()

class SmartNoteGemini:
    def __init__(self):
        """Initialize the Gemini client with environment variables."""
        credentials = get_credentials()
        self.client = genai.Client(
            vertexai=True,
            project=os.getenv("GOOGLE_PROJECT_ID", "content-454219"),
            location=os.getenv("GOOGLE_LOCATION", "us-central1"),
            credentials=credentials
        )
        self.model = "gemini-2.0-flash-001"
        
    def _get_system_instruction(self) -> str:
        """Returns the system instruction for the content strategist role."""
        return """You are a Content Strategist. Your task is to analyze raw content creator notes and develop a comprehensive content strategy, including platform optimization, production planning, and monetization strategies. You have access to a "news agent" teammate to help you with Google searches for trend analysis. Use the following instructions and the provided JSON template to structure your output."""

    def _get_prompt_template(self) -> str:
        """Returns the prompt template for content analysis."""
        return """You will be provided with the following:

Content Creator Note: 

Workflow Process:

1. **Categorization and Analysis:** Analyze the content creator note and determine the following:
    * Content Category (from the provided list)
    * Core Themes
    * Content Type (from the provided list)
    * Content Stage (from the provided list)
    * Trend Analysis (using your news agent teammate and any other available data)
    * Target Audience
    * Competitive Landscape

2. **Platform Optimization:** Based on the categorization and analysis, develop platform-specific recommendations, including:
    * Optimal Platforms
    * Content Timing and Scheduling
    * Platform-Specific Optimization Strategies

3. **Production Planning:**  Outline the resources, timelines, and team required for content production:
    * Resource Requirements
    * Production Timeline
    * Team Roles and Responsibilities

4. **Monetization and Growth:** Develop a strategy for revenue generation and audience growth:
    * Monetization Opportunities
    * Audience Growth Tactics
    * Revenue and Audience Projections

5. **Final Report Compilation:** Combine all insights into the following JSON format:

```json
{
  "contentStrategy": {
    "overview": {
      "category": string,
      "coreIdea": string,
      "contentType": string,
      "stage": string
    },
    "marketAnalysis": {
      "trends": object[],
      "audience": object,
      "competition": object
    }
  },
  "platformStrategy": {
    "platforms": object[],
    "timing": object,
    "optimization": object
  },
  "productionPlan": {
    "resources": object,
    "timeline": object,
    "team": object
  },
  "growthStrategy": {
    "monetization": object,
    "audience": object,
    "projections": object
  },
  "recommendations": {
    "immediate": string[],
    "shortTerm": string[],
    "longTerm": string[]
  },
  "metrics": {
    "kpis": object[],
    "targets": object,
    "tracking": object
  }
}
```

Note Types and Categories:  (As provided in the user intent)

Instructions for your news agent teammate: (As provided in the user intent)

Integration Guidelines: (As provided in the user intent)

Make your insights: (As provided in the user intent)

DO NOT: (As provided in the user intent)

Remember to strictly adhere to the JSON format and provide specific, actionable, data-driven insights. Use your news agent teammate effectively for trend analysis."""

    def _get_generation_config(self) -> types.GenerateContentConfig:
        """Returns the configuration for content generation."""
        return types.GenerateContentConfig(
            temperature=1,
            top_p=0.95,
            max_output_tokens=8192,
            response_modalities=["TEXT"],
            safety_settings=[
                types.SafetySetting(category="HARM_CATEGORY_HATE_SPEECH", threshold="OFF"),
                types.SafetySetting(category="HARM_CATEGORY_DANGEROUS_CONTENT", threshold="OFF"),
                types.SafetySetting(category="HARM_CATEGORY_SEXUALLY_EXPLICIT", threshold="OFF"),
                types.SafetySetting(category="HARM_CATEGORY_HARASSMENT", threshold="OFF")
            ],
            tools=[types.Tool(google_search=types.GoogleSearch())],
            system_instruction=[types.Part.from_text(text=self._get_system_instruction())],
        )

    def analyze_content(self, content_note: str) -> Dict[str, Any]:
        """
        Analyzes the content note and returns a structured analysis.
        
        Args:
            content_note: The content creator's note to analyze
            
        Returns:
            Dict containing the structured analysis
        """
        try:
            # Prepare the content
            text_part = types.Part.from_text(text=self._get_prompt_template() + "\n\nContent Creator Note:\n" + content_note)
            contents = [types.Content(role="user", parts=[text_part])]
            
            # Generate content
            response = self.client.models.generate_content(
                model=self.model,
                contents=contents,
                config=self._get_generation_config()
            )
            
            # Process the response
            if not response.candidates or not response.candidates[0].content or not response.candidates[0].content.parts:
                raise ValueError("No valid response generated from Gemini")
                
            return response.candidates[0].content.parts[0].text
            
        except Exception as e:
            raise Exception(f"Error analyzing content: {str(e)}")

    def analyze_content_stream(self, content_note: str) -> None:
        """
        Analyzes the content note and streams the response.
        
        Args:
            content_note: The content creator's note to analyze
        """
        try:
            # Prepare the content
            text_part = types.Part.from_text(text=self._get_prompt_template() + "\n\nContent Creator Note:\n" + content_note)
            contents = [types.Content(role="user", parts=[text_part])]
            
            # Stream the response
            for chunk in self.client.models.generate_content_stream(
                model=self.model,
                contents=contents,
                config=self._get_generation_config()
            ):
                if not chunk.candidates or not chunk.candidates[0].content or not chunk.candidates[0].content.parts:
                    continue
                print(chunk.text, end="")
                
        except Exception as e:
            raise Exception(f"Error streaming content analysis: {str(e)}")

# Example usage
if __name__ == "__main__":
    analyzer = SmartNoteGemini()
    test_note = "I want to create a series of educational videos about Python programming for beginners."
    analyzer.analyze_content_stream(test_note)