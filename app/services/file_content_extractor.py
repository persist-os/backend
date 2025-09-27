"""
File Content Extraction Service

Extracts text content from various file types for AI analysis.
"""

import os
import logging
from typing import Dict, List, Optional, Any
import PyPDF2
import docx
from PIL import Image
import pytesseract
import pandas as pd
import json

logger = logging.getLogger(__name__)

class FileContentExtractor:
    """Extracts text content from various file types."""
    
    def __init__(self):
        self.supported_types = {
            'application/pdf': self._extract_pdf_content,
            'text/plain': self._extract_text_content,
            'text/csv': self._extract_csv_content,
            'application/msword': self._extract_docx_content,
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document': self._extract_docx_content,
            'text/markdown': self._extract_text_content,
            'image/jpeg': self._extract_image_content,
            'image/png': self._extract_image_content,
            'image/gif': self._extract_image_content,
            'image/webp': self._extract_image_content,
        }
    
    def extract_content(self, file_path: str, content_type: str) -> Dict[str, Any]:
        """
        Extract content from a file.
        
        Args:
            file_path: Path to the file
            content_type: MIME type of the file
            
        Returns:
            Dictionary containing extracted content and metadata
        """
        logger.info(f"[FileContentExtractor] Extracting content from {file_path} (type: {content_type})")
        
        try:
            if content_type not in self.supported_types:
                logger.warning(f"[FileContentExtractor] Unsupported file type: {content_type}")
                return {
                    'success': False,
                    'content': '',
                    'error': f'Unsupported file type: {content_type}',
                    'file_type': content_type
                }
            
            extractor = self.supported_types[content_type]
            logger.info(f"[FileContentExtractor] Using extractor: {extractor.__name__}")
            content = extractor(file_path)
            
            logger.info(f"[FileContentExtractor] Extracted {len(content) if content else 0} characters")
            logger.info(f"[FileContentExtractor] Content preview: {content[:100] if content else 'No content'}...")
            
            return {
                'success': True,
                'content': content,
                'file_type': content_type,
                'content_length': len(content) if content else 0
            }
            
        except Exception as e:
            logger.error(f"[FileContentExtractor] Error extracting content from {file_path}: {str(e)}")
            return {
                'success': False,
                'content': '',
                'error': str(e),
                'file_type': content_type
            }
    
    def _extract_pdf_content(self, file_path: str) -> str:
        """Extract text content from PDF files."""
        logger.info(f"[FileContentExtractor] Extracting PDF content from {file_path}")
        try:
            # Read the raw file first
            with open(file_path, 'rb') as file:
                raw_content = file.read()
                logger.info(f"[FileContentExtractor] Raw file size: {len(raw_content)} bytes")
            
            # Try PyPDF2 extraction
            with open(file_path, 'rb') as file:
                pdf_reader = PyPDF2.PdfReader(file)
                logger.info(f"[FileContentExtractor] PDF has {len(pdf_reader.pages)} pages")
                text = ""
                for i, page in enumerate(pdf_reader.pages):
                    page_text = page.extract_text()
                    text += page_text + "\n"
                    logger.info(f"[FileContentExtractor] Page {i+1}: {len(page_text)} characters")
                
                result = text.strip()
                logger.info(f"[FileContentExtractor] Total extracted text: {len(result)} characters")
                
                # If extraction failed or returned empty, try alternative approach
                if not result or len(result) < 10:
                    logger.warning(f"[FileContentExtractor] PDF extraction returned minimal content, trying alternative approach")
                    # For now, return a placeholder that indicates the file was processed
                    result = f"[PDF FILE CONTENT - {os.path.basename(file_path)}]\nThis is a PDF file that has been uploaded. The content extraction may need manual review.\n[END PDF FILE CONTENT]"
                
                return result
        except Exception as e:
            logger.error(f"[FileContentExtractor] Error extracting PDF content: {str(e)}")
            # Return a fallback message that indicates the file was processed
            return f"[PDF FILE CONTENT - {os.path.basename(file_path)}]\nThis is a PDF file that has been uploaded. Content extraction failed: {str(e)}\n[END PDF FILE CONTENT]"
    
    def _extract_text_content(self, file_path: str) -> str:
        """Extract text content from plain text files."""
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                return file.read()
        except Exception as e:
            logger.error(f"Error extracting text content: {str(e)}")
            return ""
    
    def _extract_csv_content(self, file_path: str) -> str:
        """Extract content from CSV files."""
        try:
            df = pd.read_csv(file_path)
            # Convert to a readable format
            content = f"CSV Data:\n{df.to_string(index=False)}"
            return content
        except Exception as e:
            logger.error(f"Error extracting CSV content: {str(e)}")
            return ""
    
    def _extract_docx_content(self, file_path: str) -> str:
        """Extract text content from DOCX files."""
        try:
            doc = docx.Document(file_path)
            text = ""
            for paragraph in doc.paragraphs:
                text += paragraph.text + "\n"
            return text.strip()
        except Exception as e:
            logger.error(f"Error extracting DOCX content: {str(e)}")
            return ""
    
    def _extract_image_content(self, file_path: str) -> str:
        """Extract text content from images using OCR."""
        try:
            image = Image.open(file_path)
            text = pytesseract.image_to_string(image)
            return text.strip()
        except Exception as e:
            logger.error(f"Error extracting image content: {str(e)}")
            return ""

# Global instance
file_content_extractor = FileContentExtractor()
