# from vertexai.preview.vision_models import ImageGenerationModel, Image, ImageGenerationResponse
# import vertexai
# import os
# from dotenv import load_dotenv
# from typing import Optional
# from pydantic import BaseModel, Field
# from app.utility.google_credentials import get_credentials
#
# # Load environment variables
# load_dotenv()
#
# credentials = get_credentials()
# vertexai.init(
#     project=os.getenv("GOOGLE_PROJECT_ID"),
#     location=os.getenv("GOOGLE_LOCATION"),
#     credentials=credentials,
# )
#
# # Default bucket for image storage
# default_gcs_bucket = os.getenv("IMAGE_GCS_BUCKET") or "content-image-storage"
#
# print(f"[DEBUG] Using GCS bucket: {default_gcs_bucket}")
#
# def make_gcs_uri(filename: str) -> str:
#     """
#     Helper to construct a GCS URI for the output image.
#     """
#     if filename.startswith("gs://"):
#         return filename
#     bucket = default_gcs_bucket
#     if bucket.startswith("gs://"):
#         bucket = bucket[5:]
#     return f"gs://{bucket.rstrip('/')}/{filename.lstrip('/')}"
#
# class ImageEditorRequest(BaseModel):
#     prompt: str = Field(..., description="The prompt for the image generation or editing")
#     base_image: Optional[Image] = Field(None, description="The base image for editing (optional for generation)")
#     output_gcs_uri: Optional[str] = Field(None, description="The Google Cloud Storage URI for output image")
#     # You can add more fields as needed (e.g., aspect_ratio, etc.)
#
#     class Config:
#         arbitrary_types_allowed = True
#
# class ImageEditor:
#     def __init__(self):
#         self.generation_model = ImageGenerationModel.from_pretrained("imagen-3.0-generate-002")
#
#     async def edit_image(self, request: ImageEditorRequest) -> ImageGenerationResponse:
#         if not request.base_image:
#             raise ValueError("base_image must be provided for editing.")
#         output_gcs_uri = request.output_gcs_uri or make_gcs_uri("edited_image.png")
#         image = self.generation_model.edit_image(
#             prompt=request.prompt,
#             base_image=request.base_image,
#             output_gcs_uri=output_gcs_uri
#         )
#         return image
#
#     async def generate_image(self, request: ImageEditorRequest) -> ImageGenerationResponse:
#         output_gcs_uri = request.output_gcs_uri or make_gcs_uri("generated_image.png")
#         print(f"[DEBUG] Using output_gcs_uri: {output_gcs_uri}")
#         if not output_gcs_uri.startswith("gs://") or output_gcs_uri.endswith("/"):
#             raise ValueError(f"Invalid output_gcs_uri: {output_gcs_uri}. Must be a full GCS URI including a filename, e.g., gs://bucket/filename.png")
#         try:
#             image = self.generation_model.generate_images(
#                 prompt=request.prompt,
#                 number_of_images=1,
#                 output_gcs_uri=output_gcs_uri
#             )
#             return image
#         except Exception as e:
#             print(f"[ERROR] Failed to generate image: {e}")
#             raise
#
# # Example usage
# def main():
#     import asyncio
#     generator = ImageEditor()
#     # Example: Generate image
#     gen_filename = "futuristic_city.png"
#     gen_gcs_uri = make_gcs_uri(gen_filename)
#     gen_request = ImageEditorRequest(
#         prompt="A futuristic cityscape at sunset."
#     )
#     gen_response = asyncio.run(generator.generate_image(gen_request))
#     print("Generated image response:", gen_response)
#
#     # # Now edit the image we just generated, loading it from GCS
#     # edited_filename = "futuristic_city_urban.png"
#     # edited_gcs_uri = make_gcs_uri(edited_filename)
#     # Load the generated image from GCS as base_image
#     # base_image = Image.load_from_file(gen_gcs_uri)
#     # edit_request = ImageEditorRequest(
#     #     prompt="Make this image more urban.",
#     #     base_image=base_image,
#     #     output_gcs_uri=edited_gcs_uri
#     # )
#     # edit_response = asyncio.run(generator.edit_image(edit_request))
#     # print("Edited image response:", edit_response)
#
# if __name__ == "__main__":
#     main()
