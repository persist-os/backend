from google import genai
from google.genai import types
import os
from typing import Optional, Dict, Any, Union, Generator
from dotenv import load_dotenv
from app.utility.google_credentials import get_credentials
from pydantic import BaseModel, Field
from fastapi import HTTPException
from fastapi.responses import StreamingResponse

# Load environment variables
load_dotenv()

class SmartNoteRequest(BaseModel):
    """Request model for smart note analysis."""
    content_note: str = Field(..., description="The content creator's note to analyze")
    note_type: str = Field(..., description="Type of the content note")
    content_category: str = Field(..., description="Category of the content")
    
    model_config = {
        "json_schema_extra": {
            "required": ["content_note", "note_type", "content_category"],
            "additionalProperties": False
        }
    }

class SmartNoteResponse(BaseModel):
    """Response model for smart note analysis."""
    status: str = Field(..., description="Status of the analysis")
    analysis: Dict[str, Any] = Field(..., description="The structured analysis result")
    
    model_config = {
        "json_schema_extra": {
            "required": ["status", "analysis"],
            "additionalProperties": False
        }
    }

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
        return """You are a Content Strategist. Your task is to analyze raw content creator notes and develop a comprehensive content strategy, including platform optimization, production planning, and monetization strategies. Use the following instructions and the provided JSON template to structure your output."""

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

Integration Guidelines: (As provided in the user intent)

Make your insights: (As provided in the user intent)

DO NOT: (As provided in the user intent)

Remember to strictly adhere to the JSON format and provide specific, actionable, data-driven insights."""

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
            system_instruction=[types.Part.from_text(text=self._get_system_instruction())],
        )

    def analyze_content(self, content_note: Union[str, SmartNoteRequest]) -> SmartNoteResponse:
        """
        Analyzes the content note and returns a structured analysis.
        
        Args:
            content_note: Either a string containing the content note or a SmartNoteRequest object
            
        Returns:
            SmartNoteResponse containing the structured analysis
            
        Raises:
            HTTPException: If there's an error in the analysis process
        """
        try:
            # Handle both string and SmartNoteRequest inputs
            if isinstance(content_note, str):
                prompt = self._get_prompt_template() + "\n\nContent Creator Note:\n" + content_note
            else:
                prompt = self._get_prompt_template() + "\n\nContent Creator Note:\n" + content_note.content_note
                prompt += f"\nNote Type: {content_note.note_type}"
                prompt += f"\nContent Category: {content_note.content_category}"
            
            text_part = types.Part.from_text(text=prompt)
            contents = [types.Content(role="user", parts=[text_part])]
            
            # Generate content
            response = self.client.models.generate_content(
                model=self.model,
                contents=contents,
                config=self._get_generation_config()
            )
            
            # Process the response
            if not response.candidates or not response.candidates[0].content or not response.candidates[0].content.parts:
                raise HTTPException(status_code=404, detail="No valid response generated from Gemini")
            
            # Extract the response text
            response_text = response.candidates[0].content.parts[0].text
            
            # Try to parse the JSON response
            try:
                import json
                # Find the JSON part in the response
                start_idx = response_text.find('{')
                end_idx = response_text.rfind('}') + 1
                if start_idx != -1 and end_idx != 0:
                    json_str = response_text[start_idx:end_idx]
                    analysis_dict = json.loads(json_str)
                else:
                    # If no JSON found, create a simple dictionary with the response
                    analysis_dict = {"raw_response": response_text}
            except json.JSONDecodeError:
                # If JSON parsing fails, create a simple dictionary with the response
                analysis_dict = {"raw_response": response_text}
                
            return SmartNoteResponse(
                status="success",
                analysis=analysis_dict
            )
            
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Error analyzing content: {str(e)}")

    def _stream_generator(self, content_note: Union[str, SmartNoteRequest]) -> Generator[str, None, None]:
        """
        Generator function that yields chunks of the analysis.
        
        Args:
            content_note: Either a string containing the content note or a SmartNoteRequest object
            
        Yields:
            str: Chunks of the analysis text
        """
        try:
            # Handle both string and SmartNoteRequest inputs
            if isinstance(content_note, str):
                prompt = self._get_prompt_template() + "\n\nContent Creator Note:\n" + content_note
            else:
                prompt = self._get_prompt_template() + "\n\nContent Creator Note:\n" + content_note.content_note
                prompt += f"\nNote Type: {content_note.note_type}"
                prompt += f"\nContent Category: {content_note.content_category}"
            
            text_part = types.Part.from_text(text=prompt)
            contents = [types.Content(role="user", parts=[text_part])]
            
            # Stream the response
            for chunk in self.client.models.generate_content_stream(
                model=self.model,
                contents=contents,
                config=self._get_generation_config()
            ):
                if not chunk.candidates or not chunk.candidates[0].content or not chunk.candidates[0].content.parts:
                    continue
                yield chunk.text
                
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Error streaming content analysis: {str(e)}")

    def analyze_content_stream(self, content_note: Union[str, SmartNoteRequest]) -> StreamingResponse:
        """
        Analyzes the content note and returns a streaming response.
        
        Args:
            content_note: Either a string containing the content note or a SmartNoteRequest object
            
        Returns:
            StreamingResponse that yields chunks of the analysis
            
        Raises:
            HTTPException: If there's an error in the streaming process
        """
        return StreamingResponse(
            self._stream_generator(content_note),
            media_type="text/plain"
        )

# Example usage
if __name__ == "__main__":
    analyzer = SmartNoteGemini()
    # Example with string input
    test_note = "I want to create a series of educational videos about Python programming for beginners."
    response = analyzer.analyze_content(test_note)
    print(response)
    
    # Example with SmartNoteRequest input
    test_request = SmartNoteRequest(
        content_note="I want to create a series of educational videos about Python programming for beginners.",
        note_type="video_series",
        content_category="educational"
    )
    response = analyzer.analyze_content(test_request)
    print(response)