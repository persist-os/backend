"""
Chat Orchestrator System

Coordinates chat memory, user info, and agent generation
to process messages and maintain conversation state.

Side effects:
    - Interacts with Convex and Gemini APIs.
"""
import logging
import time
import os
import uuid
import re
from datetime import datetime
from typing import Optional, Dict, Any, List

from .memory_manager import MemoryManager
from app.user_persona_toolkit.user_info_fetcher import get_user_info_and_persona, format_user_info
from .agent_factory import create_agent
from .suggestion_manager import SuggestionManager
from .conversation_title_agent import ConversationTitleAgent
from app.convex_toolkit.api.chat_convex import create_conversation, add_message_to_conversation
from app.services.session_file_manager import SessionFileManager

logger = logging.getLogger(__name__)


class ChatOrchestrator:
    """
    Coordinates memory management, agent setup, and message processing for a chat session.

    Attributes:
        memory (MemoryManager): Stores and summarizes conversation history.
    """
    def __init__(self):
        self.memory = MemoryManager()
        self.suggestion_manager = SuggestionManager(self.memory)
        self.title_agent = ConversationTitleAgent()

    def extract_title_from_query(self, query: str, max_length: int = 50) -> str:
        """Generate a conversation title from the first user query"""
        if len(query) <= max_length:
            return query
        return query[:max_length-3] + "..."

    def _extract_user_question(self, input_text: str) -> str:
        """Extracts the user question from a formatted string."""
        if "User question:" in input_text:
            parts = input_text.split("User question:")
            if len(parts) > 1 and parts[-1].strip():
                return parts[-1].strip()
        return input_text

    def _prepend_notepad_content(self, user_message: str, notepad_context: Optional[Dict[str, Any]]) -> str:
        """
        Prepends notepad content to the user message to ensure AI model sees it explicitly.
        
        Args:
            user_message: The original user message
            notepad_context: Optional notepad context containing title and content
            
        Returns:
            Enhanced user message with notepad content prepended
        """
        if not notepad_context or not notepad_context.get('content'):
            return user_message
        
        notepad_title = notepad_context.get('title', 'Untitled Note')
        notepad_content = notepad_context.get('content', '')
        
        # Create enhanced message with notepad content
        enhanced_message = f"""[CURRENT NOTEPAD CONTENT]
Title: {notepad_title}
Content: {notepad_content}
[END NOTEPAD CONTENT]

User message: {user_message}"""
        
        print(f"[ChatOrchestrator] 📝 NOTEPAD CONTENT PREPENDED TO MESSAGE:")
        print(f"  - Notepad title: {notepad_title}")
        print(f"  - Notepad content length: {len(notepad_content)}")
        print(f"  - Enhanced message length: {len(enhanced_message)}")
        print(f"  - Enhanced message preview: {enhanced_message[:200]}...")
        
        return enhanced_message

    async def _process_file_attachments(self, file_attachments: Optional[List[Dict[str, Any]]], session_id: str) -> str:
        """
        Process file attachments and download them to session directory.
        
        Args:
            file_attachments: List of file attachment dictionaries
            session_id: The conversation session ID
            
        Returns:
            Formatted string with file information for AI context
        """
        if not file_attachments:
            return ""
        
        file_contexts = []
        for attachment in file_attachments:
            try:
                logger.info(f"[ChatOrchestrator] Processing file attachment: {attachment.get('original_filename', 'Unknown')}")
                # Add file to session
                local_path = SessionFileManager().add_file_to_session(session_id, attachment)
                logger.info(f"[ChatOrchestrator] File downloaded to: {local_path}")
                
                filename = attachment.get('original_filename', 'Unknown file')
                content_type = attachment.get('content_type', '')
                file_size = attachment.get('file_size', 0)
                
                # Provide file information with original filename
                file_info = f"📎 **File: {filename}** (Original: {attachment.get('original_filename', filename)}, {content_type}, {file_size} bytes)\n**Local Path:** {local_path}\n**Note:** This file has been downloaded and is available for analysis."
                file_contexts.append(file_info)
                
            except Exception as e:
                logger.error(f"Error processing file attachment: {str(e)}")
                filename = attachment.get('original_filename', 'Unknown file')
                file_info = f"📎 **File: {filename}** - Error processing file: {str(e)}"
                file_contexts.append(file_info)
        
        return "\n\n---\n\n".join(file_contexts)
    
    def _get_session_files_for_agent(self, session_id: str) -> List[Dict[str, Any]]:
        """
        Get session files for the AI agent - simplified utility method.
        
        Args:
            session_id: The conversation session ID
            
        Returns:
            List of file metadata dictionaries with content
        """
        try:
            # Create a temporary SessionFileManager instance just for this operation
            session_manager = SessionFileManager()
            return session_manager.get_files_for_agent(session_id)
        except Exception as e:
            logger.error(f"[ChatOrchestrator] Error getting session files: {str(e)}")
            return []
    
    async def _load_files_from_gcs_by_conversation(self, user_id: str, session_id: str) -> List[Dict[str, Any]]:
        """
        Load files from GCS using conversation ID as folder structure.
        
        Args:
            user_id: The user ID
            session_id: The session ID
            
        Returns:
            List of file metadata dictionaries
        """
        try:
            # Use SessionFileManager to get files (includes temp folder migration)
            session_file_manager_instance = SessionFileManager()
            files = session_file_manager_instance._get_files_from_gcs_by_session(session_id)
            
            # Add each file to the session
            loaded_files = []
            for file_metadata in files:
                try:
                    local_path = session_file_manager_instance.add_file_to_session(session_id, file_metadata)
                    logger.info(f"[ChatOrchestrator] Added file to session: {file_metadata.get('original_filename', 'unknown')} -> {local_path}")
                    loaded_files.append(file_metadata)
                except Exception as e:
                    logger.error(f"[ChatOrchestrator] Error adding file to session: {str(e)}")
            
            logger.info(f"[ChatOrchestrator] Loaded {len(loaded_files)} files from GCS for conversation {session_id}")
            return loaded_files
            
        except Exception as e:
            logger.error(f"[ChatOrchestrator] Error loading files from GCS: {str(e)}")
            import traceback
            traceback.print_exc()
            return []
    
    
    def _get_public_url(self, gcs_url: str) -> str:
        """
        Convert GCS URL to a publicly accessible URL.
        
        Args:
            gcs_url: GCS URL (gs://bucket/path)
            
        Returns:
            Publicly accessible URL
        """
        if gcs_url.startswith('gs://'):
            # Convert gs://bucket/path to https://storage.cloud.google.com/bucket/path
            path = gcs_url[5:]  # Remove 'gs://'
            return f"https://storage.cloud.google.com/{path}"
        return gcs_url

    async def process_message(self, input_text: str, user_id: str,
                        user_info: Optional[str] = None,
                        is_first_message: bool = False,
                        session_id: Optional[str] = None,
                        include_suggestions: bool = True,
                        use_vector_search: bool = True,
                        notepad_context: Optional[Dict[str, Any]] = None,
                        file_attachments: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """
        Handles the full message-processing pipeline with proper Convex integration.

        Parameters:
            input_text (str): User's message.
            user_id (str): User identifier.
            user_info (str or dict, optional): User context.
            is_first_message (bool): If it's the first message of the session.
            session_id (str, optional): Session identifier (conversation ID for continuing chats).
            include_suggestions (bool): Whether to include follow-up suggestions (default: True)
            use_vector_search (bool): Whether to use vector search for context (default: True)
            notepad_context (dict, optional): Current notepad content and title for context

        Returns:
            dict: {
                'response': str,
                'status': str,
                'session_id': str,
                'user_message': str,  # Cleaned user message for UI display
                'suggestions': List[str] (optional)
            }

        Side effects:
            - Creates/updates conversations in Convex
            - Summarizes input/output if needed.
            - Calls Gemini via Agno.
            - Updates memory.
        """
        user_question = self._extract_user_question(input_text)
        try:
            if is_first_message:
                # Fetch user info for first messages if not already provided and search is enabled
                if user_info is None and use_vector_search:
                    try:
                        user_info = await get_user_info_and_persona(user_id)
                    except Exception as e:
                        user_info = None
                elif not use_vector_search:
                    user_info = None # Explicitly clear user_info if search is disabled
                
                # Generate AI response first
                agent = create_agent(user_id, None, user_info, "chat", notepad_context)
                mem_key = self.memory.get_key(user_id, None)
                
                # Format user message with context for the agent (but don't save this to database)
                user_message_for_agent = format_user_info(input_text, user_info)
                
                # Prepend notepad content to user message if available
                enhanced_user_message = self._prepend_notepad_content(user_message_for_agent, notepad_context)
                
                # Process file attachments for first message (same as subsequent messages)
                all_files = []
                
                # Step 1: Process new file attachments if provided
                if file_attachments:
                    logger.info(f"[ChatOrchestrator] Processing {len(file_attachments)} file attachments in first message")
                    for attachment in file_attachments:
                        try:
                            # Add file to session using temporary session_id for first message
                            temp_session_id = f"temp_{user_id}"
                            local_path = SessionFileManager().add_file_to_session(temp_session_id, attachment)
                            logger.info(f"[ChatOrchestrator] First message file downloaded to: {local_path}")
                            
                            # Read raw file bytes for Agno File objects
                            content = b""
                            content_length = 0
                            try:
                                with open(local_path, 'rb') as f:
                                    raw_bytes = f.read()
                                    content = raw_bytes
                                    content_length = len(raw_bytes)
                                logger.info(f"[ChatOrchestrator] Read raw file bytes: {content_length} bytes from {attachment.get('original_filename', 'Unknown')}")
                            except Exception as e:
                                logger.error(f"Error reading raw file bytes: {str(e)}")
                                content = b""
                                content_length = 0
                            
                            # Create file info for the combined array
                            file_info = {
                                'filename': attachment.get('original_filename', 'Unknown'),
                                'original_filename': attachment.get('original_filename', 'Unknown'),
                                'content_type': attachment.get('content_type', ''),
                                'file_size': attachment.get('file_size', 0),
                                'local_path': local_path,
                                'file_id': attachment.get('file_id', ''),
                                'gcs_url': attachment.get('gcs_url', ''),
                                'content': content,
                                'content_length': content_length,
                                'is_new_file': True
                            }
                            all_files.append(file_info)
                            
                        except Exception as e:
                            logger.error(f"Error processing file attachment in first message: {str(e)}")
                
                # Step 2: Check for existing files uploaded before conversation creation
                # This handles cases where files were uploaded to temp folder before first message
                temp_session_id = f"temp_{user_id}"
                try:
                    session_manager = SessionFileManager()
                    existing_files = session_manager.get_files_for_agent(temp_session_id)
                    if existing_files:
                        logger.info(f"[ChatOrchestrator] Found {len(existing_files)} existing files in temp folder for first message")
                        for file_info in existing_files:
                            file_info['is_new_file'] = False  # These are existing files
                            all_files.append(file_info)
                except Exception as e:
                    logger.error(f"[ChatOrchestrator] Error checking for existing files in first message: {str(e)}")
                
                # Get conversation context for agent
                conversation_context = f"User: {enhanced_user_message}"
                
                # Prepare files for agent (same as subsequent messages)
                agent_files = []
                if all_files:
                    logger.info(f"[ChatOrchestrator] 🔍 [FILES DEBUG] Preparing {len(all_files)} files for first message agent")
                    for file_info_item in all_files:
                        file_content = file_info_item.get('content')
                        if file_content is not None:
                            try:
                                from agno.media import File
                                content_type = file_info_item.get('content_type', 'application/octet-stream')
                                filename = file_info_item.get('filename', 'Unknown')
                                
                                file_obj = File(
                                    name=filename,
                                    content=file_content,
                                    mime_type=content_type
                                )
                                agent_files.append(file_obj)
                                logger.info(f"[ChatOrchestrator] 🔍 [FILES DEBUG] ✅ Added agno File object for first message: {filename}")
                            except Exception as e:
                                logger.error(f"[ChatOrchestrator] 🔍 [FILES DEBUG] Failed to create File object for first message: {e}")
                
                # Generate AI response with files
                if agent_files:
                    logger.info(f"[ChatOrchestrator] 🔍 [FILES DEBUG] Calling first message agent with {len(agent_files)} files")
                    final_output = agent.run(
                        input=conversation_context,
                        files=agent_files,
                        stream=False,
                        add_to_memory=False
                    )
                else:
                    logger.info(f"[ChatOrchestrator] 🔍 [FILES DEBUG] Calling first message agent without files")
                    final_output = agent.run(
                        input=conversation_context,
                        stream=False,
                        add_to_memory=False
                    )
                ai_response = final_output.get_content_as_string() if final_output else "I apologize, but I couldn't generate a response. Please try again."
                
                # Create conversation in Convex with BOTH user and AI messages
                # Store raw user message in content, context in separate field
                title = self.title_agent.generate_title(user_question, ai_response, user_id, user_info)
                current_timestamp = int(time.time() * 1000)
                
                # Store raw user message in content, assembled context separately
                messages = [
                    {
                        "content": user_question,  # Raw user message only
                        "context": user_message_for_agent,  # Assembled context with user info
                        "role": "user",
                        "timestamp": current_timestamp
                    },
                    {
                        "content": ai_response,
                        "role": "assistant",
                        "timestamp": current_timestamp + 1  # Slight offset for ordering
                    }
                ]
                
                convex_result = await create_conversation(user_id, title, messages)
                
                # Extract conversation ID from Convex response
                conversation_id = None
                if convex_result and isinstance(convex_result, dict):
                    if convex_result.get("success") and convex_result.get("data"):
                        conversation_id = convex_result["data"]
                    elif "conversationId" in convex_result:
                        conversation_id = convex_result["conversationId"]
                    elif "_id" in convex_result:
                        conversation_id = convex_result["_id"]
                
                if not conversation_id:
                    logger.error(f"Failed to get conversation ID from Convex response: {convex_result}")
                    return {
                        "response": "Sorry, I encountered an error creating the conversation. Please try again.",
                        "status": "error",
                        "session_id": None
                    }
                
                # Update memory with the conversation (use context for AI, raw for storage)
                await self.memory.append(mem_key, "User", input_text, user_id)
                await self.memory.append(mem_key, "Assistant", ai_response, user_id)
                
                # Store conversation mapping
                self.memory.convex_conversation_ids[mem_key] = conversation_id
                
                result = {
                    "response": ai_response,
                    "status": "success", 
                    "session_id": conversation_id,  # Return REAL Convex conversation ID
                    "user_message": user_question  # Echo back cleaned user message for UI
                }
                
            else:
                if not session_id:
                    return {
                        "response": "Session ID is required for subsequent messages.",
                        "status": "error",
                        "session_id": None
                    }
                
                # CRITICAL FIX: Load conversation history from Convex before processing
                mem_key = self.memory.get_key(user_id, session_id)
                
                # Check if conversation history is already loaded in memory
                existing_transcript = self.memory.get_transcript(mem_key)
                if not existing_transcript:
                    logger.info(f"[ChatOrchestrator] No conversation history in memory for session {session_id}, loading from Convex...")
                    
                    # Load conversation history from Convex
                    history_loaded = await self.memory.load_conversation_history(user_id, session_id)
                    
                    if not history_loaded:
                        logger.error(f"[ChatOrchestrator] Failed to load conversation history for session {session_id}")
                        return {
                            "response": "I couldn't load our conversation history. Please try again or start a new conversation.",
                            "status": "error",
                            "session_id": session_id
                        }
                    
                    logger.info(f"[ChatOrchestrator] Successfully loaded conversation history for session {session_id}")
                else:
                    logger.info(f"[ChatOrchestrator] Conversation history already loaded in memory for session {session_id}")
                
                # Add user message to existing conversation
                current_timestamp = int(time.time() * 1000)
                
                # NEW LOGIC: Combine new file attachments and existing GCS files into a single array
                all_files = []
                
                # Step 1: Process new file attachments if provided
                if file_attachments:
                    logger.info(f"[ChatOrchestrator] Processing {len(file_attachments)} new file attachments")
                    logger.info(f"[ChatOrchestrator] File attachments: {file_attachments}")
                    
                    # Process and add new files to the combined array
                    for attachment in file_attachments:
                        try:
                            # Add file to session
                            local_path = SessionFileManager().add_file_to_session(session_id, attachment)
                            logger.info(f"[ChatOrchestrator] New file downloaded to: {local_path}")
                            
                            # Read raw file bytes for Agno File objects
                            content = ""
                            content_length = 0
                            try:
                                with open(local_path, 'rb') as f:
                                    raw_bytes = f.read()
                                    content = raw_bytes  # Keep as binary for Agno File objects
                                    content_length = len(raw_bytes)
                                logger.info(f"[ChatOrchestrator] Read raw file bytes: {content_length} bytes from {attachment.get('original_filename', 'Unknown')}")
                            except Exception as e:
                                logger.error(f"Error reading raw file bytes: {str(e)}")
                                content = b""
                                content_length = 0
                            
                            # Create file info for the combined array
                            file_info = {
                                'filename': attachment.get('original_filename', 'Unknown'),
                                'original_filename': attachment.get('original_filename', 'Unknown'),
                                'content_type': attachment.get('content_type', ''),
                                'file_size': attachment.get('file_size', 0),
                                'local_path': local_path,
                                'file_id': attachment.get('file_id', ''),
                                'gcs_url': attachment.get('gcs_url', ''),
                                'content': content,
                                'content_length': content_length,
                                'is_new_file': True  # Flag to identify new files
                            }
                            all_files.append(file_info)
                            
                        except Exception as e:
                            logger.error(f"Error processing new file attachment: {str(e)}")
                
                # Step 2: Get existing session files (from previous messages)
                session_files = self._get_session_files_for_agent(session_id)
                logger.info(f"[ChatOrchestrator] Found {len(session_files)} existing session files")
                
                # Step 3: Load from GCS if no session files exist (for new conversations)
                if not session_files:
                    existing_transcript = self.memory.get_transcript(mem_key)
                    if not existing_transcript:
                        logger.info(f"[ChatOrchestrator] Loading files from GCS for conversation {session_id}...")
                        loaded_files = await self._load_files_from_gcs_by_conversation(user_id, session_id)
                        if loaded_files:
                            logger.info(f"[ChatOrchestrator] Loaded {len(loaded_files)} files from GCS")
                            # Re-get session files after loading
                            session_files = self._get_session_files_for_agent(session_id)
                            logger.info(f"[ChatOrchestrator] Session files after GCS loading: {len(session_files)} files")
                
                # Step 4: Append existing GCS files to the combined array
                for file_info in session_files:
                    file_info['is_new_file'] = False  # Flag to identify existing files
                    all_files.append(file_info)
                
                # Step 5: Pass the combined array to the Agno agent
                logger.info(f"[ChatOrchestrator] COMBINED FILE ARRAY: {len(all_files)} total files")
                logger.info(f"[ChatOrchestrator] File breakdown:")
                new_count = sum(1 for f in all_files if f.get('is_new_file', False))
                existing_count = sum(1 for f in all_files if not f.get('is_new_file', False))
                logger.info(f"  - New files: {new_count}")
                logger.info(f"  - Existing files: {existing_count}")
                
                # Step 6: Create file context for the Agno agent using the combined array
                file_context = ""
                if all_files:
                    file_context = f"\n\n**UPLOADED FILES FOR ANALYSIS:**\n"
                    logger.info(f"[ChatOrchestrator] Building context for {len(all_files)} files (combined array)")
                    
                    for i, file_info in enumerate(all_files):
                        filename = file_info.get('filename', 'Unknown')
                        original_filename = file_info.get('original_filename', filename)
                        content = file_info.get('content', '')
                        content_length = file_info.get('content_length', 0)
                        is_new = file_info.get('is_new_file', False)
                        file_type = "NEW" if is_new else "EXISTING"
                        
                        logger.info(f"[ChatOrchestrator] Processing file {i+1} ({file_type}): {filename}")
                        logger.info(f"[ChatOrchestrator] Original filename: {original_filename}")
                        logger.info(f"[ChatOrchestrator] 🔍 [FILENAME DEBUG] filename='{filename}', original_filename='{original_filename}', are they different? {filename != original_filename}")
                        logger.info(f"  - Content length: {content_length}")
                        logger.info(f"  - Has content: {bool(content)}")
                        
                        # Include file metadata (binary data is passed via Agno File objects)
                        # Use original filename for context so AI sees the actual uploaded name
                        # If original filename is the same as filename (UUID), try to indicate this is a file ID
                        display_name = original_filename if original_filename != filename else f"{filename} (file ID)"
                        file_context_entry = f"📎 **FILE {i+1}: {display_name}** [{file_type}]\n"
                        file_context_entry += f"**FILE TYPE:** {file_info.get('content_type', 'Unknown')}\n"
                        file_context_entry += f"**FILE SIZE:** {file_info.get('file_size', 0)} bytes\n"
                        file_context_entry += f"**CONTENT LENGTH:** {content_length} bytes\n"
                        file_context_entry += f"**IMPORTANT: This file is available for analysis. You can reference it by name '{original_filename}' and analyze its content to answer user questions.**\n\n"
                        
                        file_context += file_context_entry
                    
                    logger.info(f"[ChatOrchestrator] Final file context length: {len(file_context)}")
                    logger.info(f"[ChatOrchestrator] File context preview: {file_context[:500]}...")
                else:
                    logger.info(f"[ChatOrchestrator] No files found for this conversation")
                
                # Combine user message with file attachments
                enhanced_user_message = input_text
                logger.info(f"[ChatOrchestrator] 🔍 [MESSAGE DEBUG] Original user message length: {len(input_text)}")
                logger.info(f"[ChatOrchestrator] 🔍 [MESSAGE DEBUG] Original user message: {input_text}")
                
                if file_context:
                    enhanced_user_message = f"{input_text}\n\n{file_context}"
                    logger.info(f"[ChatOrchestrator] 🔍 [MESSAGE DEBUG] Enhanced with file context, new length: {len(enhanced_user_message)}")
                    logger.info(f"[ChatOrchestrator] 🔍 [MESSAGE DEBUG] File context length: {len(file_context)}")
                    logger.info(f"[ChatOrchestrator] 🔍 [MESSAGE DEBUG] File context preview: {file_context[:300]}...")
                else:
                    logger.info(f"[ChatOrchestrator] 🔍 [MESSAGE DEBUG] No file context to add")
                
                # Add explicit file information to the message using combined array
                if all_files:
                    file_list = "\n".join([f"{i+1}. {f.get('original_filename', f.get('filename', 'Unknown'))} ({f.get('content_type', 'Unknown')}) [{'NEW' if f.get('is_new_file', False) else 'EXISTING'}]" for i, f in enumerate(all_files)])
                    file_list_section = f"\n\n**AVAILABLE FILES FOR ANALYSIS:**\n{file_list}\n\n**CRITICAL INSTRUCTION:** You have access to {len(all_files)} file(s) with their complete content. When the user asks about files, analyze the actual file content and provide specific answers. Reference files by their names when discussing them."
                    enhanced_user_message += file_list_section
                    logger.info(f"[ChatOrchestrator] 🔍 [MESSAGE DEBUG] Added file list section, length: {len(file_list_section)}")
                    logger.info(f"[ChatOrchestrator] 🔍 [MESSAGE DEBUG] File list: {file_list}")
                else:
                    logger.info(f"[ChatOrchestrator] 🔍 [MESSAGE DEBUG] No files to add to message")
                
                logger.info(f"[ChatOrchestrator] 🔍 [MESSAGE DEBUG] Final enhanced message length: {len(enhanced_user_message)}")
                logger.info(f"[ChatOrchestrator] 🔍 [MESSAGE DEBUG] Final enhanced message preview: {enhanced_user_message[:500]}...")
                
                # Store raw user message in content, assembled context separately
                # Format user info first, then append file context
                formatted_user_info = format_user_info(user_question, user_info)
                if file_context:
                    final_context = f"{formatted_user_info}\n\n{file_context}"
                else:
                    final_context = formatted_user_info
                
                user_message_obj = {
                    "content": user_question,  # Raw user message only
                    "context": final_context,  # Assembled context with user info and files
                    "role": "user",
                    "timestamp": current_timestamp
                }
                logger.info(f"[ChatOrchestrator] User message content: {user_question}")
                logger.info(f"[ChatOrchestrator] User message context length: {len(user_message_obj['context'])}")
                logger.info(f"[ChatOrchestrator] User message context preview: {user_message_obj['context'][:300]}...")
                
                add_user_result = await add_message_to_conversation(user_id, session_id, user_message_obj)
                
                # Update memory with enhanced user message (includes file content)
                await self.memory.append(mem_key, "User", final_context, user_id)
                
                # Get conversation transcript for context - this now includes loaded history
                transcript = self.memory.get_transcript(mem_key)
                
                if not transcript:
                    logger.error(f"[ChatOrchestrator] No transcript available even after loading history")
                    return {
                        "response": "I couldn't access our conversation history. Please try again.",
                        "status": "error",
                        "session_id": session_id
                    }
                
                # Prepend notepad content to transcript if available
                enhanced_transcript = self._prepend_notepad_content(transcript, notepad_context)
                
                logger.info(f"[ChatOrchestrator] Using transcript with {len(enhanced_transcript)} characters for LLM context")
                logger.debug(f"[ChatOrchestrator] Enhanced transcript preview: {enhanced_transcript[:200]}...")
                
                # Generate AI response using full conversation context
                agent = create_agent(user_id, session_id, user_info, "chat", notepad_context)
                
                # Prepare files for agent using combined array (new + existing files)
                agent_files = []
                if all_files:
                    logger.info(f"[ChatOrchestrator] 🔍 [FILES DEBUG] Preparing {len(all_files)} files for agent files parameter")
                    
                    for i, file_info_item in enumerate(all_files):
                        local_path = file_info_item.get('local_path')
                        filename = file_info_item.get('filename', 'Unknown')
                        original_filename = file_info_item.get('original_filename', filename)
                        is_new = file_info_item.get('is_new_file', False)
                        file_type = "NEW" if is_new else "EXISTING"
                        
                        logger.info(f"[ChatOrchestrator] 🔍 [FILES DEBUG] Processing file {i+1} ({file_type}): {filename}")
                        logger.info(f"[ChatOrchestrator] 🔍 [FILES DEBUG] Original filename: {original_filename}")
                        logger.info(f"  - Local path: {local_path}")
                        
                        # Use binary content already extracted (same for new and GCS files)
                        file_content = file_info_item.get('content')
                        if file_content is not None and len(file_content) > 0:
                            # Create agno File object using built-in File class
                            try:
                                from agno.media import File
                                
                                # Use binary content already extracted (same process for all files)
                                content_type = file_info_item.get('content_type', 'application/octet-stream')
                                logger.info(f"[ChatOrchestrator] 🔍 [FILES DEBUG] File content type: {content_type}")
                                logger.info(f"[ChatOrchestrator] 🔍 [FILES DEBUG] File size: {len(file_content)} bytes")
                                
                                # Use original filename from metadata for Agno File object
                                agno_filename = original_filename if original_filename != filename else filename
                                logger.info(f"[ChatOrchestrator] 🔍 [FILES DEBUG] Using filename for Agno: {agno_filename}")
                                
                                file_obj = File(
                                    name=agno_filename,
                                    content=file_content,
                                    mime_type=content_type
                                )
                                
                                logger.info(f"[ChatOrchestrator] 🔍 [FILES DEBUG] Created File object with supported parameters")
                                
                                agent_files.append(file_obj)
                                logger.info(f"[ChatOrchestrator] 🔍 [FILES DEBUG] ✅ Added agno File object to agent files: {agno_filename} ({len(file_content)} bytes) [{file_type}]")
                                logger.info(f"[ChatOrchestrator] 🔍 [FILES DEBUG] File object details: name='{agno_filename}', mime_type='{content_type}', content_length={len(file_content)}")
                                
                            except Exception as e:
                                logger.error(f"[ChatOrchestrator] 🔍 [FILES DEBUG] Failed to create File object: {e}")
                                continue
                        else:
                            logger.warning(f"[ChatOrchestrator] 🔍 [FILES DEBUG] ❌ File not found: {local_path}")
                    
                    logger.info(f"[ChatOrchestrator] 🔍 [FILES DEBUG] Total files for agent: {len(agent_files)}")
                else:
                    logger.info(f"[ChatOrchestrator] 🔍 [FILES DEBUG] No files available for session {session_id}")
                
                # Log the full context being sent to the AI
                logger.info(f"[ChatOrchestrator] Full transcript length: {len(enhanced_transcript)}")
                logger.info(f"[ChatOrchestrator] Full transcript preview: {enhanced_transcript[:500]}...")
                
                # Call agent with files parameter
                if agent_files:
                    logger.info(f"[ChatOrchestrator] 🔍 [FILES DEBUG] Calling agent with {len(agent_files)} files")
                    final_output = agent.run(
                        input=enhanced_transcript,
                        files=agent_files,
                        stream=False,
                        add_to_memory=False
                    )
                else:
                    logger.info(f"[ChatOrchestrator] 🔍 [FILES DEBUG] Calling agent without files")
                    final_output = agent.run(
                        input=enhanced_transcript,
                        stream=False,
                        add_to_memory=False
                    )
                ai_response = final_output.get_content_as_string() if final_output else "I apologize, but I couldn't generate a response. Please try again."
                
                # Add AI response to Convex
                ai_message_obj = {
                    "content": ai_response,
                    "role": "assistant",
                    "timestamp": current_timestamp + 1
                }
                
                add_ai_result = await add_message_to_conversation(user_id, session_id, ai_message_obj)
                
                # Update memory with AI response
                await self.memory.append(mem_key, "Assistant", ai_response, user_id)
                
                result = {
                    "response": ai_response,
                    "status": "success",
                    "session_id": session_id,  # Echo back the SAME conversation ID
                    "user_message": user_question  # Echo back cleaned user message for UI
                }
            
            # Add suggestions if requested
            if include_suggestions:
                # For continuing conversations, pass the loaded conversation history to suggestions
                conversation_history = None
                if not is_first_message and session_id:
                    # Convert transcript to conversation history format for suggestions
                    transcript = self.memory.get_transcript(self.memory.get_key(user_id, session_id))
                    if transcript:
                        conversation_history = []
                        lines = transcript.strip().split('\n')
                        for line in lines:
                            if line.startswith('User: '):
                                conversation_history.append({"role": "user", "content": line[6:]})
                            elif line.startswith('Assistant: '):
                                conversation_history.append({"role": "assistant", "content": line[11:]})
                        
                        logger.info(f"[ChatOrchestrator] Prepared {len(conversation_history)} messages for suggestions")
                
                suggestions = await self.suggestion_manager.get_conversation_suggestions(
                    mem_key if 'mem_key' in locals() else self.memory.get_key(user_id, session_id), 
                    user_id, 
                    session_id or result.get("session_id"),
                    conversation_history=conversation_history
                )
                if suggestions:
                    result["suggestions"] = suggestions
            
            return result
            
        except Exception as e:
            logger.error(f"Error in process_message: {str(e)}")
            import traceback
            traceback.print_exc()
            return {
                "response": f"Sorry, I encountered an error: {str(e)}",
                "status": "error",
                "session_id": session_id
            }

    def _format_persona_section(self, user_info: Optional[Dict[str, Any]]) -> str:
        """Format persona information into a readable section"""
        if not user_info or not isinstance(user_info, dict):
            return "Persona: Not provided\n"
            
        persona = user_info.get("persona")
        if not persona:
            return "Persona: Not provided\n"
            
        if isinstance(persona, list):
            persona_section = "Personas:\n"
            for idx, p in enumerate(persona, 1):
                persona_section += (
                    f"  Persona {idx}:\n"
                    f"    Name: {p.get('name', 'N/A')}\n"
                    f"    User ID: {p.get('userId', 'N/A')}\n"
                    f"    Current Persona: {p.get('currentPersona', {}).get('description', 'N/A')}\n"
                    f"    Future Vision: {p.get('futureVision', {}).get('description', 'N/A')}\n"
                )
        elif isinstance(persona, dict):
            # Get current persona description
            current_persona = persona.get('currentPersona', {})
            if isinstance(current_persona, str):
                current_persona_desc = current_persona
            elif isinstance(current_persona, dict):
                current_persona_desc = current_persona.get('description', 'N/A')
            else:
                current_persona_desc = 'N/A'
            
            # Get future vision description
            future_vision = persona.get('futureVision', {})
            if isinstance(future_vision, str):
                future_vision_desc = future_vision
            elif isinstance(future_vision, dict):
                future_vision_desc = future_vision.get('description', 'N/A')
            else:
                future_vision_desc = 'N/A'
            
            persona_section = (
                "Persona:\n"
                f"  Name: {persona.get('name', 'N/A')}\n"
                f"  User ID: {persona.get('userId', 'N/A')}\n"
                f"  Current Persona: {current_persona_desc}\n"
                f"  Future Vision: {future_vision_desc}\n"
            )
        else:
            persona_section = f"Persona: {str(persona)}\n"
            
        return persona_section