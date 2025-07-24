"""
Email Draft Formatter Utility

Provides functions for formatting email drafts as structured markdown content
for smart notes and extracting email data from markdown content.
"""

import re
from datetime import datetime
from typing import Optional


def format_email_draft_content(
    to: str,
    subject: str,
    html_body: str,
    draft_id: str,
    thread_id: Optional[str] = None
) -> str:
    """
    Format email draft data as structured markdown content for smart notes.
    
    Args:
        to: Recipient email address
        subject: Email subject line
        html_body: HTML email body content
        draft_id: Gmail draft ID
        thread_id: Optional Gmail thread ID for replies
        
    Returns:
        Structured markdown content with metadata header and HTML body
    """
    # Create timestamp in UTC
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M UTC')
    
    # Build metadata lines
    metadata_lines = [
        f"**To:** {to}",
        f"**Subject:** {subject}",
        f"**Gmail Draft ID:** {draft_id}",
        f"**Status:** draft",
        f"**Created:** {timestamp}"
    ]
    
    if thread_id:
        metadata_lines.append(f"**Thread ID:** {thread_id}")
    
    # Format as structured markdown
    return f"""---
{chr(10).join(metadata_lines)}
---

{html_body}"""


def extract_email_body(content: str) -> str:
    """
    Extract the HTML email body from smart note markdown content.
    
    Args:
        content: Markdown content from smart note
        
    Returns:
        The HTML body content as string, or empty string if not found
    """
    if not content:
        return ""
    
    # Split on metadata separator
    parts = content.split('---')
    
    # Handle cases where content might not have proper separator
    if len(parts) >= 3:
        # Format: --- metadata --- body
        return parts[2].strip()
    elif len(parts) == 2:
        # Format: metadata --- body (missing leading ---)
        return parts[1].strip()
    else:
        # No separator found, return entire content
        return content.strip()


def extract_draft_metadata(content: str) -> dict:
    """
    Extract email metadata from smart note markdown content.
    
    Args:
        content: Markdown content from smart note
        
    Returns:
        Dictionary with extracted metadata fields
    """
    metadata = {
        'to': '',
        'subject': '',
        'gmail_draft_id': '',
        'thread_id': '',
        'status': '',
        'created': ''
    }
    
    if not content:
        return metadata
    
    # Extract metadata section (between first set of ---)
    parts = content.split('---')
    if len(parts) >= 2:
        metadata_section = parts[1] if len(parts) >= 3 else parts[0]
        
        # Extract fields using regex
        patterns = {
            'to': r'\*\*To:\*\*\s*(.+)',
            'subject': r'\*\*Subject:\*\*\s*(.+)',
            'gmail_draft_id': r'\*\*Gmail Draft ID:\*\*\s*(.+)',
            'thread_id': r'\*\*Thread ID:\*\*\s*(.+)',
            'status': r'\*\*Status:\*\*\s*(.+)',
            'created': r'\*\*Created:\*\*\s*(.+)'
        }
        
        for field, pattern in patterns.items():
            match = re.search(pattern, metadata_section)
            if match:
                metadata[field] = match.group(1).strip()
    
    return metadata


def extract_gmail_draft_id(content: str) -> Optional[str]:
    """
    Extract Gmail draft ID from smart note markdown content.
    
    Args:
        content: Markdown content from smart note
        
    Returns:
        The Gmail draft ID as string, or None if not found
    """
    if not content:
        return None
    
    # Use regex to find "**Gmail Draft ID:** [id]" pattern
    pattern = r'\*\*Gmail Draft ID:\*\*\s*(.+)'
    match = re.search(pattern, content)
    
    if match:
        return match.group(1).strip()
    
    return None


def extract_email_metadata(content: str) -> dict:
    """
    Extract all email metadata from smart note markdown content.
    
    Args:
        content: Markdown content from smart note
        
    Returns:
        Dictionary with email metadata fields, None for missing optional fields
    """
    metadata = {
        'to': None,
        'subject': None,
        'draft_id': None,
        'thread_id': None,
        'status': None
    }
    
    if not content:
        return metadata
    
    # Extract metadata section (between first set of ---)
    parts = content.split('---')
    if len(parts) >= 2:
        metadata_section = parts[1] if len(parts) >= 3 else parts[0]
        
        # Extract fields using regex with graceful handling of missing fields
        patterns = {
            'to': r'\*\*To:\*\*\s*(.+)',
            'subject': r'\*\*Subject:\*\*\s*(.+)',
            'draft_id': r'\*\*Gmail Draft ID:\*\*\s*(.+)',
            'thread_id': r'\*\*Thread ID:\*\*\s*(.+)',
            'status': r'\*\*Status:\*\*\s*(.+)'
        }
        
        for field, pattern in patterns.items():
            match = re.search(pattern, metadata_section)
            if match:
                value = match.group(1).strip()
                metadata[field] = value if value else None
    
    return metadata


def update_draft_content_with_gmail_id(existing_content: str, gmail_draft_id: str) -> str:
    """
    Update the Gmail Draft ID in existing markdown content.
    
    Args:
        existing_content: Existing markdown content from smart note
        gmail_draft_id: New Gmail draft ID to insert/update
        
    Returns:
        Updated markdown content with new Gmail draft ID, preserving all other content
    """
    if not existing_content:
        return existing_content
    
    # Check if Gmail Draft ID already exists
    existing_id = extract_gmail_draft_id(existing_content)
    
    if existing_id:
        # Replace existing Gmail Draft ID
        pattern = r'(\*\*Gmail Draft ID:\*\*\s*)(.+)'
        replacement = f'\\1{gmail_draft_id}'
        return re.sub(pattern, replacement, existing_content)
    else:
        # Add Gmail Draft ID to metadata section
        parts = existing_content.split('---')
        
        if len(parts) >= 3:
            # Format: --- metadata --- body
            metadata_section = parts[1]
            
            # Add Gmail Draft ID after subject if it exists, otherwise at the end of metadata
            if '**Subject:**' in metadata_section:
                # Insert after subject line
                subject_pattern = r'(\*\*Subject:\*\*\s*.+\n?)'
                replacement = f'\\1**Gmail Draft ID:** {gmail_draft_id}\n'
                updated_metadata = re.sub(subject_pattern, replacement, metadata_section)
            else:
                # Add at the end of metadata section
                updated_metadata = metadata_section.rstrip() + f'\n**Gmail Draft ID:** {gmail_draft_id}\n'
            
            parts[1] = updated_metadata
            return '---'.join(parts)
        
        else:
            # No proper metadata structure, append at the beginning
            return f"**Gmail Draft ID:** {gmail_draft_id}\n\n{existing_content}" 