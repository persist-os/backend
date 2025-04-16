from google.genai import models, types
from google import genai
import os
from typing import Optional, Dict, Any, Union
from dotenv import load_dotenv
from app.utility.google_credentials import get_credentials
from pydantic import BaseModel, Field
from fastapi import HTTPException
from app.utility.util_functions import load_prompt

# Load environment variables
load_dotenv()

class ImageGenerationRequest(BaseModel):
    """Request model for image generation."""
    prompt: str = Field(..., description="The prompt for the image generation")
    size: str = Field(..., description="The size of the image to generate")

class ImageGenerationResponse(BaseModel):
    """Response model for image generation."""
    status: str = Field(..., description="Status of the image generation")
    image_url: Optional[str] = Field(None, description="URL of the generated image")
    error: Optional[str] = Field(None, description="Error message if generation failed")

class ImageGeneratorGemini:
    def __init__(self):
        """Initialize the Gemini client with environment variables."""
        credentials = get_credentials()
        self.client = genai.Client(
            vertexai=True,
            project=os.getenv("GOOGLE_PROJECT_ID"),
            location=os.getenv("GOOGLE_LOCATION"),
            credentials=credentials
        )
        self.model = "imagen-3.0-generate-002"  # Updated to use Imagen model
        self._load_prompts()

    def _load_prompts(self) -> None:
        """Load prompts from external files."""
        self.system_instruction = load_prompt("image_generator/instructions")
        self.prompt_template = load_prompt("image_generator/description")

    def _get_image_config(self) -> types.GenerateImagesConfig:
        """Returns the configuration for image generation."""
        return types.GenerateImagesConfig(
            number_of_images=1,
            include_rai_reason=True
        )

    def _prepare_prompt(self, request: ImageGenerationRequest) -> str:
        """Prepare the prompt for image generation."""
        base_prompt = self.prompt_template.strip()
        user_prompt = request.prompt.strip()
        return f"{base_prompt}\n\n{user_prompt}"

    async def generate_image(self, request: ImageGenerationRequest) -> ImageGenerationResponse:
        """
        Generates an image based on the provided prompt.

        Args:
            request: ImageGenerationRequest containing the prompt and size

        Returns:
            ImageGenerationResponse containing the generated image URL or error

        Raises:
            HTTPException: If there's an error in the image generation process
        """
        try:
            # Prepare the prompt
            prompt = self._prepare_prompt(request)

            # Generate the image
            response = self.client.models.generate_images(
                model=self.model,
                prompt=prompt,
                config=self._get_image_config()
            )

            # Check if we got a valid response
            if not response.generated_images:
                raise HTTPException(
                    status_code=404,
                    detail="No image was generated"
                )

            # Get the first generated image
            generated_image = response.generated_images[0]

            # Process the image data from the Gemini API response
            # The API returns image bytes that we need to save to a file

            try:
                # Try to access the image data directly
                import base64

                # Create a temporary file to save the image
                import tempfile
                import os
                from pathlib import Path

                # Create a directory for temporary images if it doesn't exist
                temp_dir = Path(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'tmp', 'images'))
                temp_dir.mkdir(parents=True, exist_ok=True)

                # Generate a unique filename
                import uuid
                filename = f"{uuid.uuid4()}.png"
                filepath = os.path.join(temp_dir, filename)

                # Save the image to a file
                with open(filepath, 'wb') as f:
                    # Try different ways to access the image data
                    if hasattr(generated_image, 'image') and hasattr(generated_image.image, 'image_bytes'):
                        f.write(generated_image.image.image_bytes)
                    elif hasattr(generated_image, 'image_bytes'):
                        f.write(generated_image.image_bytes)
                    elif hasattr(generated_image, 'image') and hasattr(generated_image.image, 'data'):
                        f.write(generated_image.image.data)
                    elif hasattr(generated_image, 'data'):
                        f.write(generated_image.data)
                    else:
                        raise ValueError("Could not find image data in the response")

                # Create a URL for the saved image
                # In a real application, this would be a proper URL
                # For now, we'll use a file path
                image_url = f"file://{filepath}"

            except Exception as e:
                print(f"Error processing image: {str(e)}")
                raise

            # Return the response
            return ImageGenerationResponse(
                status="success",
                image_url=image_url,
                error=None
            )

        except Exception as e:
            return ImageGenerationResponse(
                status="error",
                image_url=None,
                error=str(e)
            )



# Example usage
async def main():
    generator = ImageGeneratorGemini()
    request = ImageGenerationRequest(
        prompt="An urban planner trying to fix Stonestown mall in Daly City, pedestrian friendly. Incorporate the urban essence of San Francisco. Mixed housing but dense enough to solve the housing crisis but not compeltely. And has at least one pretty water feature",
        size="1024x1024"
    )
    response = await generator.generate_image(request)

    if response.status == "success":
        print(f"Image generated successfully: {response.image_url}")
    else:
        print(f"Error generating image: {response.error}")


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())