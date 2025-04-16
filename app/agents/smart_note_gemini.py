from google import genai
from google.genai import types
import os
from typing import Optional, Dict, Any, Union
from dotenv import load_dotenv
from app.utility.google_credentials import get_credentials
from pydantic import BaseModel, Field
from fastapi import HTTPException
from app.utility.util_functions import load_prompt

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
            project=os.getenv("GOOGLE_PROJECT_ID"),
            location=os.getenv("GOOGLE_LOCATION"),
            credentials=credentials
        )
        self.model = "gemini-2.0-flash-001"
        self._load_prompts()
        
    def _load_prompts(self) -> None:
        """Load prompts from external files."""
        self.system_instruction = load_prompt("smart_note_gemini/instructions")
        self.prompt_template = load_prompt("smart_note_gemini/description")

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
            system_instruction=[types.Part.from_text(text=self.system_instruction)],
        )

    def _prepare_prompt(self, content_note: Union[str, SmartNoteRequest]) -> str:
        """Prepare the prompt with the content note and additional information."""
        if isinstance(content_note, str):
            return self.prompt_template + "\n\nContent Creator Note:\n" + content_note
        else:
            prompt = self.prompt_template + "\n\nContent Creator Note:\n" + content_note.content_note
            prompt += f"\nNote Type: {content_note.note_type}"
            prompt += f"\nContent Category: {content_note.content_category}"
            return prompt

    def _parse_response(self, response_text: str) -> Dict[str, Any]:
        """Parse the response text into a structured dictionary."""
        try:
            import json
            # Find the JSON part in the response
            start_idx = response_text.find('{')
            end_idx = response_text.rfind('}') + 1
            if start_idx != -1 and end_idx != 0:
                json_str = response_text[start_idx:end_idx]
                return json.loads(json_str)
            return {"raw_response": response_text}
        except json.JSONDecodeError:
            return {"raw_response": response_text}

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
            prompt = self._prepare_prompt(content_note)
            text_part = types.Part.from_text(text=prompt)
            contents = [types.Content(role="user", parts=[text_part])]
            
            # Generate content
            model_response = self.client.models.generate_content(
                model=self.model,
                contents=contents,
                config=self._get_generation_config()
            )
            
            # Process the response
            if not model_response.candidates or not model_response.candidates[0].content or not model_response.candidates[0].content.parts:
                raise HTTPException(status_code=404, detail="No valid response generated from Gemini")
            
            # Extract and parse the response
            response_text = model_response.candidates[0].content.parts[0].text
            analysis_dict = self._parse_response(response_text)
                
            return SmartNoteResponse(
                status="success",
                analysis=analysis_dict
            )
            
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Error analyzing content: {str(e)}")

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