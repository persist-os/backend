"""
Universal Artifact Export Service

Pattern: L:VI (Innovation), PT:5 (Centralized Abstraction)
Single export service handles ALL 7 artifact types with type-specific formatters.
"""

import logging
import json
import csv
import io
from typing import Dict, Any, Optional, Literal
import pandas as pd

logger = logging.getLogger(__name__)

try:
    from reportlab.lib.pagesizes import letter, A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
    from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False
    logger.warning("reportlab not available - PDF export will return markdown")

try:
    import markdown
    MARKDOWN_AVAILABLE = True
except ImportError:
    MARKDOWN_AVAILABLE = False
    logger.warning("markdown not available - PDF export will use plain text")

from app.convex_toolkit.api.artifacts_convex import get_artifact_by_id


class ArtifactExportService:
    """
    Universal export service for all artifact types.
    
    Pattern: PT:5 (Centralized Abstraction), singleton pattern
    """
    
    def __init__(self):
        """Initialize export service."""
        pass
    
    async def export_artifact(
        self,
        artifact_id: str,
        user_id: str,
        format: Literal["pdf", "csv", "json", "markdown", "excel", "eml"]
    ) -> bytes:
        """
        Export artifact in specified format.
        
        Args:
            artifact_id: Artifact ID to export
            user_id: User ID (for auth)
            format: Export format (pdf, csv, json, markdown, excel, eml)
            
        Returns:
            Exported file content as bytes
            
        Raises:
            ValueError: If format not supported for artifact type
            FileNotFoundError: If artifact not found
        """
        # Fetch artifact from Convex
        response = await get_artifact_by_id(artifact_id, user_id)
        if not response.success or not response.data:
            raise FileNotFoundError(f"Artifact {artifact_id} not found or access denied")
        
        artifact = response.data
        artifact_type = artifact.get("type")
        
        # Get formatter for artifact type and format
        formatter = self._get_formatter(artifact_type, format)
        if not formatter:
            raise ValueError(
                f"Format '{format}' not supported for artifact type '{artifact_type}'"
            )
        
        # Format artifact
        return await formatter(artifact)
    
    def _get_formatter(
        self,
        artifact_type: str,
        format: str
    ) -> Optional[callable]:
        """
        Get formatter function for artifact type and format.
        
        Returns:
            Formatter function or None if not supported
        """
        formatters = {
            "structured_list": {
                "csv": self._format_structured_list_csv,
                "excel": self._format_structured_list_excel,
                "json": self._format_json,
            },
            "report": {
                "pdf": self._format_report_pdf,
                "markdown": self._format_markdown,
                "json": self._format_json,
            },
            "analysis": {
                "pdf": self._format_analysis_pdf,
                "json": self._format_json,
            },
            "summary": {
                "pdf": self._format_summary_pdf,
                "json": self._format_json,
            },
            "timeline": {
                "pdf": self._format_timeline_pdf,
                "json": self._format_json,
            },
            "tracker": {
                "csv": self._format_tracker_csv,
                "excel": self._format_tracker_excel,
                "json": self._format_json,
            },
            "email": {
                "pdf": self._format_email_pdf,
                "eml": self._format_email_eml,
                "json": self._format_json,
            },
        }
        
        return formatters.get(artifact_type, {}).get(format)
    
    # ============================================================================
    # FORMATTERS
    # ============================================================================
    
    async def _format_json(self, artifact: Dict[str, Any]) -> bytes:
        """Format artifact as JSON."""
        return json.dumps(artifact, indent=2, ensure_ascii=False).encode('utf-8')
    
    async def _format_markdown(self, artifact: Dict[str, Any]) -> bytes:
        """Format report artifact as Markdown."""
        data = artifact.get("data", {})
        content = data.get("content", "") if isinstance(data, dict) else str(data)
        return content.encode('utf-8')
    
    async def _format_structured_list_csv(self, artifact: Dict[str, Any]) -> bytes:
        """Format structured_list artifact as CSV."""
        data = artifact.get("data", [])
        if not isinstance(data, list) or len(data) == 0:
            return b""
        
        # Get field definitions from data_model
        data_model = artifact.get("data_model", {})
        fields = data_model.get("fields", [])
        
        # Extract field keys
        if fields:
            field_keys = [f.get("key", f.get("label", "")) for f in fields]
        else:
            # Fallback: use keys from first row
            field_keys = list(data[0].keys()) if data else []
        
        # Write CSV
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=field_keys, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(data)
        
        return output.getvalue().encode('utf-8')
    
    async def _format_structured_list_excel(self, artifact: Dict[str, Any]) -> bytes:
        """Format structured_list artifact as Excel."""
        try:
            data = artifact.get("data", [])
            if not isinstance(data, list) or len(data) == 0:
                # Return empty Excel file
                df = pd.DataFrame()
            else:
                df = pd.DataFrame(data)
            
            # Write to Excel (requires openpyxl)
            output = io.BytesIO()
            try:
                with pd.ExcelWriter(output, engine='openpyxl') as writer:
                    df.to_excel(writer, index=False, sheet_name='Data')
                return output.getvalue()
            except ImportError:
                # Fallback to CSV if openpyxl not available
                logger.warning("openpyxl not available, falling back to CSV format")
                return await self._format_structured_list_csv(artifact)
        except Exception as e:
            logger.error(f"Excel export failed: {e}", exc_info=True)
            # Fallback to CSV
            return await self._format_structured_list_csv(artifact)
    
    async def _format_tracker_csv(self, artifact: Dict[str, Any]) -> bytes:
        """Format tracker artifact as CSV."""
        data = artifact.get("data", [])
        if not isinstance(data, list) or len(data) == 0:
            return b""
        
        # Tracker data is typically list of log entries
        field_keys = list(data[0].keys()) if data else []
        
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=field_keys, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(data)
        
        return output.getvalue().encode('utf-8')
    
    async def _format_tracker_excel(self, artifact: Dict[str, Any]) -> bytes:
        """Format tracker artifact as Excel."""
        try:
            data = artifact.get("data", [])
            if not isinstance(data, list) or len(data) == 0:
                df = pd.DataFrame()
            else:
                df = pd.DataFrame(data)
            
            output = io.BytesIO()
            try:
                with pd.ExcelWriter(output, engine='openpyxl') as writer:
                    df.to_excel(writer, index=False, sheet_name='Tracker')
                return output.getvalue()
            except ImportError:
                # Fallback to CSV if openpyxl not available
                logger.warning("openpyxl not available, falling back to CSV format")
                return await self._format_tracker_csv(artifact)
        except Exception as e:
            logger.error(f"Excel export failed: {e}", exc_info=True)
            # Fallback to CSV
            return await self._format_tracker_csv(artifact)
    
    async def _format_report_pdf(self, artifact: Dict[str, Any]) -> bytes:
        """Format report artifact as PDF."""
        if not REPORTLAB_AVAILABLE:
            logger.warning("reportlab not available, returning markdown")
            return await self._format_markdown(artifact)
        
        data = artifact.get("data", {})
        content = data.get("content", "") if isinstance(data, dict) else str(data)
        
        # If sections exist, combine them
        if isinstance(data, dict) and data.get("sections"):
            sections = data.get("sections", [])
            content_parts = []
            for section in sections:
                section_title = section.get("title", "Untitled Section")
                section_content = section.get("content", section.get("markdown", ""))
                content_parts.append(f"## {section_title}\n\n{section_content}")
            content = "\n\n".join(content_parts)
        
        # Create PDF in memory
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=0.75*inch, bottomMargin=0.75*inch)
        
        # Build story (content)
        story = []
        styles = getSampleStyleSheet()
        
        # Title style
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=18,
            spaceAfter=12,
            alignment=TA_LEFT
        )
        
        # Heading styles
        h1_style = ParagraphStyle(
            'CustomH1',
            parent=styles['Heading1'],
            fontSize=16,
            spaceAfter=10,
            spaceBefore=12
        )
        h2_style = ParagraphStyle(
            'CustomH2',
            parent=styles['Heading2'],
            fontSize=14,
            spaceAfter=8,
            spaceBefore=10
        )
        
        # Body style
        body_style = ParagraphStyle(
            'CustomBody',
            parent=styles['Normal'],
            fontSize=11,
            spaceAfter=6,
            leading=14
        )
        
        # Convert markdown to plain text paragraphs (simple approach)
        lines = content.split('\n')
        for line in lines:
            line = line.strip()
            if not line:
                story.append(Spacer(1, 6))
                continue
            
            # Detect headings
            if line.startswith('# '):
                text = line[2:].strip()
                story.append(Paragraph(text, h1_style))
            elif line.startswith('## '):
                text = line[3:].strip()
                story.append(Paragraph(text, h2_style))
            elif line.startswith('### '):
                text = line[4:].strip()
                story.append(Paragraph(text, h2_style))
            else:
                # Regular paragraph - escape HTML and wrap
                # Simple text cleaning (remove markdown links, bold, etc.)
                text = line.replace('**', '').replace('*', '').replace('`', '')
                # Remove markdown links [text](url) -> text
                import re
                text = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', text)
                story.append(Paragraph(text, body_style))
        
        # Build PDF
        doc.build(story)
        buffer.seek(0)
        return buffer.getvalue()
    
    async def _format_analysis_pdf(self, artifact: Dict[str, Any]) -> bytes:
        """Format analysis artifact as PDF (with charts as images)."""
        if not REPORTLAB_AVAILABLE:
            logger.warning("reportlab not available, returning JSON")
            return await self._format_json(artifact)
        
        # For analysis, format as structured report
        data = artifact.get("data", {})
        content = data.get("content", "") if isinstance(data, dict) else str(data)
        
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=0.75*inch, bottomMargin=0.75*inch)
        story = []
        styles = getSampleStyleSheet()
        
        # Title
        title_style = ParagraphStyle('Title', parent=styles['Heading1'], fontSize=18, spaceAfter=12)
        story.append(Paragraph("Analysis Report", title_style))
        story.append(Spacer(1, 12))
        
        # Content
        body_style = ParagraphStyle('Body', parent=styles['Normal'], fontSize=11, leading=14)
        lines = str(content).split('\n')
        for line in lines:
            line = line.strip()
            if line:
                # Simple text cleaning
                import re
                text = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', line)
                text = text.replace('**', '').replace('*', '').replace('`', '')
                story.append(Paragraph(text, body_style))
                story.append(Spacer(1, 6))
        
        doc.build(story)
        buffer.seek(0)
        return buffer.getvalue()
    
    async def _format_summary_pdf(self, artifact: Dict[str, Any]) -> bytes:
        """Format summary artifact as PDF."""
        if not REPORTLAB_AVAILABLE:
            logger.warning("reportlab not available, returning JSON")
            return await self._format_json(artifact)
        
        # Similar to report format
        return await self._format_report_pdf(artifact)
    
    async def _format_timeline_pdf(self, artifact: Dict[str, Any]) -> bytes:
        """Format timeline artifact as PDF."""
        if not REPORTLAB_AVAILABLE:
            logger.warning("reportlab not available, returning JSON")
            return await self._format_json(artifact)
        
        # Format timeline as structured list
        data = artifact.get("data", [])
        if not isinstance(data, list):
            data = []
        
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=0.75*inch, bottomMargin=0.75*inch)
        story = []
        styles = getSampleStyleSheet()
        
        title_style = ParagraphStyle('Title', parent=styles['Heading1'], fontSize=18, spaceAfter=12)
        story.append(Paragraph("Timeline", title_style))
        story.append(Spacer(1, 12))
        
        body_style = ParagraphStyle('Body', parent=styles['Normal'], fontSize=11, leading=14)
        for item in data:
            if isinstance(item, dict):
                # Format timeline item
                date = item.get("date", item.get("timestamp", ""))
                title = item.get("title", item.get("name", "Event"))
                description = item.get("description", item.get("content", ""))
                
                story.append(Paragraph(f"<b>{date}: {title}</b>", body_style))
                if description:
                    story.append(Paragraph(str(description), body_style))
                story.append(Spacer(1, 12))
        
        doc.build(story)
        buffer.seek(0)
        return buffer.getvalue()
    
    async def _format_email_pdf(self, artifact: Dict[str, Any]) -> bytes:
        """Format email artifact as PDF."""
        if not REPORTLAB_AVAILABLE:
            logger.warning("reportlab not available, returning JSON")
            return await self._format_json(artifact)
        
        data = artifact.get("data", {})
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=0.75*inch, bottomMargin=0.75*inch)
        story = []
        styles = getSampleStyleSheet()
        
        title_style = ParagraphStyle('Title', parent=styles['Heading1'], fontSize=18, spaceAfter=12)
        body_style = ParagraphStyle('Body', parent=styles['Normal'], fontSize=11, leading=14)
        
        # Email metadata
        subject = data.get("subject", "No Subject")
        story.append(Paragraph(f"<b>Subject:</b> {subject}", title_style))
        story.append(Spacer(1, 6))
        
        from_addr = data.get("from", data.get("sender", ""))
        to_addr = data.get("to", data.get("recipient", ""))
        if from_addr:
            story.append(Paragraph(f"<b>From:</b> {from_addr}", body_style))
        if to_addr:
            story.append(Paragraph(f"<b>To:</b> {to_addr}", body_style))
        story.append(Spacer(1, 12))
        
        # Email body
        body = data.get("body", data.get("content", ""))
        if body:
            lines = str(body).split('\n')
            for line in lines:
                line = line.strip()
                if line:
                    story.append(Paragraph(line, body_style))
                    story.append(Spacer(1, 6))
        
        doc.build(story)
        buffer.seek(0)
        return buffer.getvalue()
    
    async def _format_email_eml(self, artifact: Dict[str, Any]) -> bytes:
        """Format email artifact as EML (RFC 822)."""
        # TODO: Implement EML generation
        # EML format: headers + body
        data = artifact.get("data", {})
        subject = data.get("subject", artifact.get("title", "No Subject"))
        body = data.get("body", data.get("content", ""))
        
        # Basic EML structure
        eml = f"""From: {data.get('from', 'unknown@example.com')}
To: {data.get('to', 'unknown@example.com')}
Subject: {subject}

{body}
"""
        return eml.encode('utf-8')


# Global singleton instance
_artifact_export_service_instance: Optional[ArtifactExportService] = None


def get_artifact_export_service() -> ArtifactExportService:
    """
    Get global artifact export service instance (singleton).
    
    Returns:
        ArtifactExportService instance
    """
    global _artifact_export_service_instance
    if _artifact_export_service_instance is None:
        _artifact_export_service_instance = ArtifactExportService()
    return _artifact_export_service_instance

