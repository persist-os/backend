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
        if not isinstance(data, dict):
            data = {}
        
        # CRITICAL: Reports use data.markdown (not data.content)
        # Priority: markdown > sections > content (fallback)
        content = ""
        
        # Priority 1: Check for markdown field (primary field for reports)
        if data.get("markdown"):
            content = data.get("markdown", "")
        
        # Priority 2: If no markdown, check for sections
        elif data.get("sections") and isinstance(data.get("sections"), list):
            sections = data.get("sections", [])
            content_parts = []
            for section in sections:
                if isinstance(section, dict):
                    section_title = section.get("title", "Untitled Section")
                    section_content = section.get("content", section.get("markdown", ""))
                    if section_content:
                        content_parts.append(f"## {section_title}\n\n{section_content}")
            if content_parts:
                content = "\n\n".join(content_parts)
        
        # Priority 3: Fallback to content field (legacy support)
        elif data.get("content"):
            content = data.get("content", "")
        
        # If still empty, use artifact title or default message
        if not content or not content.strip():
            artifact_title = artifact.get("title", "Report")
            content = f"# {artifact_title}\n\nNo content available for this report."
            logger.warning(f"Report artifact {artifact.get('_id', 'unknown')} has no content - using fallback")
        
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
        if not isinstance(data, dict):
            data = {}
        
        # CRITICAL: Reports use data.markdown (not data.content)
        # Priority: markdown > sections > content (fallback)
        content = ""
        
        # Priority 1: Check for markdown field (primary field for reports)
        if data.get("markdown"):
            content = data.get("markdown", "")
        
        # Priority 2: If no markdown, check for sections
        elif data.get("sections") and isinstance(data.get("sections"), list):
            sections = data.get("sections", [])
            content_parts = []
            for section in sections:
                if isinstance(section, dict):
                    section_title = section.get("title", "Untitled Section")
                    section_content = section.get("content", section.get("markdown", ""))
                    if section_content:
                        content_parts.append(f"## {section_title}\n\n{section_content}")
            if content_parts:
                content = "\n\n".join(content_parts)
        
        # Priority 3: Fallback to content field (legacy support)
        elif data.get("content"):
            content = data.get("content", "")
        
        # If still empty, use artifact title or default message
        if not content or not content.strip():
            artifact_title = artifact.get("title", "Report")
            content = f"# {artifact_title}\n\nNo content available for this report."
            logger.warning(f"Report artifact {artifact.get('_id', 'unknown')} has no content - using fallback")
        
        # Create PDF in memory
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=0.75*inch, bottomMargin=0.75*inch)
        
        # Build story (content)
        story = []
        styles = getSampleStyleSheet()
        
        # Add artifact title if available
        artifact_title = artifact.get("title", "Report")
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=18,
            spaceAfter=12,
            alignment=TA_LEFT
        )
        story.append(Paragraph(artifact_title, title_style))
        story.append(Spacer(1, 12))
        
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
        if content:
            lines = content.split('\n')
            for line in lines:
                line = line.strip()
                if not line:
                    story.append(Spacer(1, 6))
                    continue
                
                # Detect headings
                if line.startswith('# '):
                    text = line[2:].strip()
                    if text:  # Only add if not empty
                        story.append(Paragraph(text, h1_style))
                elif line.startswith('## '):
                    text = line[3:].strip()
                    if text:
                        story.append(Paragraph(text, h2_style))
                elif line.startswith('### '):
                    text = line[4:].strip()
                    if text:
                        story.append(Paragraph(text, h2_style))
                else:
                    # Regular paragraph - escape HTML and wrap
                    # Simple text cleaning (remove markdown links, bold, etc.)
                    import re
                    # Remove markdown links [text](url) -> text
                    text = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', line)
                    # Remove markdown formatting
                    text = text.replace('**', '').replace('*', '').replace('`', '')
                    if text:  # Only add if not empty after cleaning
                        story.append(Paragraph(text, body_style))
        
        # Ensure we have at least some content
        if not story or len(story) <= 1:  # Only title, no content
            story.append(Paragraph("No content available.", body_style))
        
        # Build PDF
        try:
            doc.build(story)
            buffer.seek(0)
            pdf_bytes = buffer.getvalue()
            buffer.close()  # Close buffer after reading
            
            # Verify PDF is not empty and has valid structure
            if len(pdf_bytes) < 100:  # PDF header is ~100 bytes minimum
                logger.error(f"Generated PDF is too small ({len(pdf_bytes)} bytes) - likely empty")
                # Fallback to markdown
                return await self._format_markdown(artifact)
            
            # Verify PDF structure (must start with %PDF and end with %%EOF)
            if not pdf_bytes.startswith(b'%PDF'):
                logger.error(f"Generated PDF has invalid header: {pdf_bytes[:20]}")
                return await self._format_markdown(artifact)
            
            if b'%%EOF' not in pdf_bytes[-100:]:
                logger.error(f"Generated PDF missing EOF marker")
                return await self._format_markdown(artifact)
            
            logger.info(f"Successfully generated PDF: {len(pdf_bytes)} bytes")
            return pdf_bytes
        except Exception as e:
            logger.error(f"PDF generation failed: {e}", exc_info=True)
            # Fallback to markdown
            return await self._format_markdown(artifact)
        finally:
            # Ensure buffer is closed
            if not buffer.closed:
                buffer.close()
    
    async def _format_analysis_pdf(self, artifact: Dict[str, Any]) -> bytes:
        """Format analysis artifact as PDF (with charts as images)."""
        if not REPORTLAB_AVAILABLE:
            logger.warning("reportlab not available, returning JSON")
            return await self._format_json(artifact)
        
        # For analysis, format as structured report
        data = artifact.get("data", {})
        if not isinstance(data, dict):
            data = {}
        
        # Analysis artifacts have data.insights (array of insight objects)
        insights = data.get("insights", [])
        if not isinstance(insights, list):
            insights = []
        
        # Fallback to content/markdown if no insights
        content = data.get("content", "") or data.get("markdown", "")
        
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=0.75*inch, bottomMargin=0.75*inch)
        story = []
        styles = getSampleStyleSheet()
        
        # Title
        artifact_title = artifact.get("title", "Analysis Report")
        title_style = ParagraphStyle('Title', parent=styles['Heading1'], fontSize=18, spaceAfter=12)
        story.append(Paragraph(artifact_title, title_style))
        story.append(Spacer(1, 12))
        
        # Content styles
        body_style = ParagraphStyle('Body', parent=styles['Normal'], fontSize=11, leading=14)
        h1_style = ParagraphStyle('H1', parent=styles['Heading1'], fontSize=16, spaceAfter=10, spaceBefore=12)
        h2_style = ParagraphStyle('H2', parent=styles['Heading2'], fontSize=14, spaceAfter=8, spaceBefore=10)
        bold_style = ParagraphStyle('Bold', parent=styles['Normal'], fontSize=11, leading=14, fontName='Helvetica-Bold')
        
        # Format insights if available
        if insights and len(insights) > 0:
            # Group insights by category if available
            categories = {}
            uncategorized = []
            
            for insight in insights:
                if isinstance(insight, dict):
                    category = insight.get("category")
                    if category:
                        if category not in categories:
                            categories[category] = []
                        categories[category].append(insight)
                    else:
                        uncategorized.append(insight)
            
            # Add categorized insights
            for category, category_insights in categories.items():
                story.append(Paragraph(f"<b>{category}</b>", h2_style))
                story.append(Spacer(1, 6))
                
                for insight in category_insights:
                    title = insight.get("title", "Insight")
                    description = insight.get("description", "")
                    impact = insight.get("impact", "")
                    metric = insight.get("metric", "")
                    value = insight.get("value", "")
                    
                    # Insight title with impact
                    impact_text = f" ({impact.upper()} impact)" if impact else ""
                    story.append(Paragraph(f"<b>{title}{impact_text}</b>", bold_style))
                    
                    # Description
                    if description:
                        story.append(Paragraph(description, body_style))
                    
                    # Metric and value if available
                    if metric and value:
                        story.append(Paragraph(f"<b>Metric:</b> {metric} = {value}", body_style))
                    elif metric:
                        story.append(Paragraph(f"<b>Metric:</b> {metric}", body_style))
                    
                    story.append(Spacer(1, 8))
            
            # Add uncategorized insights
            if uncategorized:
                if categories:
                    story.append(Paragraph("<b>Other Insights</b>", h2_style))
                    story.append(Spacer(1, 6))
                
                for insight in uncategorized:
                    title = insight.get("title", "Insight")
                    description = insight.get("description", "")
                    impact = insight.get("impact", "")
                    metric = insight.get("metric", "")
                    value = insight.get("value", "")
                    
                    # Insight title with impact
                    impact_text = f" ({impact.upper()} impact)" if impact else ""
                    story.append(Paragraph(f"<b>{title}{impact_text}</b>", bold_style))
                    
                    # Description
                    if description:
                        story.append(Paragraph(description, body_style))
                    
                    # Metric and value if available
                    if metric and value:
                        story.append(Paragraph(f"<b>Metric:</b> {metric} = {value}", body_style))
                    elif metric:
                        story.append(Paragraph(f"<b>Metric:</b> {metric}", body_style))
                    
                    story.append(Spacer(1, 8))
        
        # Fallback to content/markdown if no insights
        elif content:
            lines = str(content).split('\n')
            for line in lines:
                line = line.strip()
                if not line:
                    story.append(Spacer(1, 6))
                    continue
                
                # Detect headings
                if line.startswith('# '):
                    text = line[2:].strip()
                    if text:
                        story.append(Paragraph(text, h1_style))
                elif line.startswith('## '):
                    text = line[3:].strip()
                    if text:
                        story.append(Paragraph(text, h2_style))
                else:
                    # Simple text cleaning
                    import re
                    text = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', line)
                    text = text.replace('**', '').replace('*', '').replace('`', '')
                    if text:
                        story.append(Paragraph(text, body_style))
                        story.append(Spacer(1, 6))
        
        # Ensure we have content
        if len(story) <= 1:  # Only title
            story.append(Paragraph("No content available for this analysis.", body_style))
        
        try:
            doc.build(story)
            buffer.seek(0)
            pdf_bytes = buffer.getvalue()
            buffer.close()
            
            # Verify PDF structure
            if len(pdf_bytes) < 100:
                logger.error(f"Generated PDF is too small ({len(pdf_bytes)} bytes)")
                return await self._format_json(artifact)
            
            if not pdf_bytes.startswith(b'%PDF'):
                logger.error(f"Generated PDF has invalid header: {pdf_bytes[:20]}")
                return await self._format_json(artifact)
            
            if b'%%EOF' not in pdf_bytes[-100:]:
                logger.error(f"Generated PDF missing EOF marker")
                return await self._format_json(artifact)
            
            logger.info(f"Successfully generated analysis PDF: {len(pdf_bytes)} bytes")
            return pdf_bytes
        except Exception as e:
            logger.error(f"PDF generation failed: {e}", exc_info=True)
            return await self._format_json(artifact)
        finally:
            if not buffer.closed:
                buffer.close()
    
    async def _format_summary_pdf(self, artifact: Dict[str, Any]) -> bytes:
        """Format summary artifact as PDF."""
        if not REPORTLAB_AVAILABLE:
            logger.warning("reportlab not available, returning JSON")
            return await self._format_json(artifact)
        
        # Summary artifacts may have different structure - check for keyMetrics
        data = artifact.get("data", {})
        if not isinstance(data, dict):
            data = {}
        
        # Check for summary-specific fields
        if data.get("keyMetrics"):
            # Format as metrics report
            key_metrics = data.get("keyMetrics", {})
            summary_text = data.get("summaryText", data.get("summary", ""))
            
            buffer = io.BytesIO()
            doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=0.75*inch, bottomMargin=0.75*inch)
            story = []
            styles = getSampleStyleSheet()
            
            artifact_title = artifact.get("title", "Summary")
            title_style = ParagraphStyle('Title', parent=styles['Heading1'], fontSize=18, spaceAfter=12)
            story.append(Paragraph(artifact_title, title_style))
            story.append(Spacer(1, 12))
            
            body_style = ParagraphStyle('Body', parent=styles['Normal'], fontSize=11, leading=14)
            h2_style = ParagraphStyle('H2', parent=styles['Heading2'], fontSize=14, spaceAfter=8, spaceBefore=10)
            
            # Add metrics
            if key_metrics:
                story.append(Paragraph("Key Metrics", h2_style))
                for key, value in key_metrics.items():
                    if value:
                        story.append(Paragraph(f"<b>{key}:</b> {value}", body_style))
                story.append(Spacer(1, 12))
            
            # Add summary text
            if summary_text:
                story.append(Paragraph("Summary", h2_style))
                lines = str(summary_text).split('\n')
                for line in lines:
                    line = line.strip()
                    if line:
                        story.append(Paragraph(line, body_style))
                        story.append(Spacer(1, 6))
            
            if len(story) <= 1:
                story.append(Paragraph("No content available.", body_style))
            
            try:
                doc.build(story)
                buffer.seek(0)
                pdf_bytes = buffer.getvalue()
                buffer.close()
                
                # Verify PDF structure
                if len(pdf_bytes) < 100 or not pdf_bytes.startswith(b'%PDF') or b'%%EOF' not in pdf_bytes[-100:]:
                    logger.error(f"Generated PDF is invalid")
                    return await self._format_json(artifact)
                
                logger.info(f"Successfully generated summary PDF: {len(pdf_bytes)} bytes")
                return pdf_bytes
            except Exception as e:
                logger.error(f"Summary PDF generation failed: {e}", exc_info=True)
                return await self._format_json(artifact)
            finally:
                if not buffer.closed:
                    buffer.close()
        
        # Fallback to report format
        return await self._format_report_pdf(artifact)
    
    async def _format_timeline_pdf(self, artifact: Dict[str, Any]) -> bytes:
        """Format timeline artifact as PDF."""
        if not REPORTLAB_AVAILABLE:
            logger.warning("reportlab not available, returning JSON")
            return await self._format_json(artifact)
        
        # Timeline artifacts have data.events (not data as array)
        data = artifact.get("data", {})
        if not isinstance(data, dict):
            data = {}
        
        # Extract events from data.events
        events = data.get("events", [])
        if not isinstance(events, list):
            events = []
        
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=0.75*inch, bottomMargin=0.75*inch)
        story = []
        styles = getSampleStyleSheet()
        
        artifact_title = artifact.get("title", "Timeline")
        title_style = ParagraphStyle('Title', parent=styles['Heading1'], fontSize=18, spaceAfter=12)
        story.append(Paragraph(artifact_title, title_style))
        story.append(Spacer(1, 12))
        
        body_style = ParagraphStyle('Body', parent=styles['Normal'], fontSize=11, leading=14)
        
        if events:
            for item in events:
                if isinstance(item, dict):
                    # Format timeline item
                    timestamp = item.get("timestamp", item.get("date", ""))
                    if timestamp:
                        # Format timestamp if it's a number
                        if isinstance(timestamp, (int, float)):
                            from datetime import datetime
                            try:
                                date_str = datetime.fromtimestamp(timestamp / 1000 if timestamp > 1e10 else timestamp).strftime("%Y-%m-%d %H:%M")
                            except:
                                date_str = str(timestamp)
                        else:
                            date_str = str(timestamp)
                    else:
                        date_str = "No date"
                    
                    title = item.get("title", item.get("name", "Event"))
                    description = item.get("description", item.get("content", ""))
                    
                    story.append(Paragraph(f"<b>{date_str}: {title}</b>", body_style))
                    if description:
                        story.append(Paragraph(str(description), body_style))
                    story.append(Spacer(1, 12))
        else:
            story.append(Paragraph("No timeline events available.", body_style))
        
        try:
            doc.build(story)
            buffer.seek(0)
            pdf_bytes = buffer.getvalue()
            buffer.close()
            
            # Verify PDF structure
            if len(pdf_bytes) < 100:
                logger.error(f"Generated PDF is too small ({len(pdf_bytes)} bytes)")
                return await self._format_json(artifact)
            
            if not pdf_bytes.startswith(b'%PDF'):
                logger.error(f"Generated PDF has invalid header: {pdf_bytes[:20]}")
                return await self._format_json(artifact)
            
            if b'%%EOF' not in pdf_bytes[-100:]:
                logger.error(f"Generated PDF missing EOF marker")
                return await self._format_json(artifact)
            
            logger.info(f"Successfully generated timeline PDF: {len(pdf_bytes)} bytes")
            return pdf_bytes
        except Exception as e:
            logger.error(f"PDF generation failed: {e}", exc_info=True)
            return await self._format_json(artifact)
        finally:
            if not buffer.closed:
                buffer.close()
    
    async def _format_email_pdf(self, artifact: Dict[str, Any]) -> bytes:
        """Format email artifact as PDF."""
        if not REPORTLAB_AVAILABLE:
            logger.warning("reportlab not available, returning JSON")
            return await self._format_json(artifact)
        
        data = artifact.get("data", {})
        if not isinstance(data, dict):
            data = {}
        
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=0.75*inch, bottomMargin=0.75*inch)
        story = []
        styles = getSampleStyleSheet()
        
        title_style = ParagraphStyle('Title', parent=styles['Heading1'], fontSize=18, spaceAfter=12)
        body_style = ParagraphStyle('Body', parent=styles['Normal'], fontSize=11, leading=14)
        h2_style = ParagraphStyle('H2', parent=styles['Heading2'], fontSize=14, spaceAfter=8, spaceBefore=10)
        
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
        body = data.get("body", data.get("content", data.get("markdown", "")))
        if body:
            lines = str(body).split('\n')
            for line in lines:
                line = line.strip()
                if line:
                    # Clean markdown formatting
                    import re
                    text = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', line)
                    text = text.replace('**', '').replace('*', '').replace('`', '')
                    if text:
                        story.append(Paragraph(text, body_style))
                        story.append(Spacer(1, 6))
        else:
            story.append(Paragraph("No email body content.", body_style))
        
        try:
            doc.build(story)
            buffer.seek(0)
            pdf_bytes = buffer.getvalue()
            buffer.close()
            
            # Verify PDF structure
            if len(pdf_bytes) < 100:
                logger.error(f"Generated PDF is too small ({len(pdf_bytes)} bytes)")
                return await self._format_json(artifact)
            
            if not pdf_bytes.startswith(b'%PDF'):
                logger.error(f"Generated PDF has invalid header: {pdf_bytes[:20]}")
                return await self._format_json(artifact)
            
            if b'%%EOF' not in pdf_bytes[-100:]:
                logger.error(f"Generated PDF missing EOF marker")
                return await self._format_json(artifact)
            
            logger.info(f"Successfully generated email PDF: {len(pdf_bytes)} bytes")
            return pdf_bytes
        except Exception as e:
            logger.error(f"PDF generation failed: {e}", exc_info=True)
            return await self._format_json(artifact)
        finally:
            if not buffer.closed:
                buffer.close()
    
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

