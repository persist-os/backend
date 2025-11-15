"""
Email Context Storage - Thread-safe storage for email context data.

PATTERN: Pattern 4 (Atomicity & Thread Safety)
PURPOSE: Store email context from fetcher agent for other agents to use

MVF: Uses in-memory thread-safe storage (dict + threading.Lock)
FUTURE: Will add Convex persistence via Pattern 2 (Backend-to-Convex Bridge)
"""
import logging
import threading
from typing import Dict, Any, Optional, List
from datetime import datetime

logger = logging.getLogger(__name__)


class EmailContextStorage:
    """
    Thread-safe storage for email context data.
    
    PATTERN: Pattern 4 (Atomicity & Thread Safety)
    Uses threading.Lock for thread-safe access to shared storage.
    
    MVF: In-memory storage
    FUTURE: Add Convex persistence via Pattern 2
    """
    
    def __init__(self):
        # Thread-safe storage: dict keyed by "user_id:conversation_id"
        self._storage: Dict[str, Dict[str, Any]] = {}
        # Lock for thread-safe access (Pattern 4: Thread Lock)
        self._lock = threading.Lock()
    
    def store_email_context(
        self,
        user_id: str,
        conversation_id: str,
        emails: List[Dict[str, Any]],
        tool_calls_made: Optional[List[Dict[str, Any]]] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Store email context for a conversation.
        
        PATTERN: Pattern 4 (Atomicity & Thread Safety)
        Thread-safe operation using lock.
        
        Args:
            user_id: User ID
            conversation_id: Conversation ID
            emails: List of email dicts fetched
            tool_calls_made: Optional list of tool calls executed
            metadata: Optional metadata about the fetch
        
        Returns:
            bool: True if successfully stored
        """
        if not user_id or not conversation_id:
            logger.error("[EmailContextStorage] Missing user_id or conversation_id")
            return False
        
        storage_key = f"{user_id}:{conversation_id}"
        
        try:
            with self._lock:  # Pattern 4: Thread Lock
                self._storage[storage_key] = {
                    "emails": emails,
                    "tool_calls_made": tool_calls_made or [],
                    "metadata": metadata or {},
                    "stored_at": datetime.now().isoformat(),
                    "email_count": len(emails)
                }
                
                logger.info(
                    f"[EmailContextStorage] ✅ Stored email context - "
                    f"key: {storage_key}, emails: {len(emails)}"
                )
                return True
                
        except Exception as e:
            logger.error(f"[EmailContextStorage] Failed to store email context: {e}", exc_info=True)
            return False
    
    def get_email_context(
        self,
        user_id: str,
        conversation_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        Get email context for a conversation.
        
        PATTERN: Pattern 4 (Atomicity & Thread Safety)
        Thread-safe operation using lock.
        
        Args:
            user_id: User ID
            conversation_id: Conversation ID
        
        Returns:
            Dict with email context if found, None otherwise
        """
        if not user_id or not conversation_id:
            return None
        
        storage_key = f"{user_id}:{conversation_id}"
        
        try:
            with self._lock:  # Pattern 4: Thread Lock
                context = self._storage.get(storage_key)
                
                if context:
                    logger.debug(
                        f"[EmailContextStorage] ✅ Retrieved email context - "
                        f"key: {storage_key}, emails: {context.get('email_count', 0)}"
                    )
                
                return context
                
        except Exception as e:
            logger.error(f"[EmailContextStorage] Failed to get email context: {e}", exc_info=True)
            return None
    
    def has_email_context(
        self,
        user_id: str,
        conversation_id: str
    ) -> bool:
        """
        Check if email context exists for a conversation.
        
        PATTERN: Pattern 4 (Atomicity & Thread Safety)
        Thread-safe operation using lock.
        
        Args:
            user_id: User ID
            conversation_id: Conversation ID
        
        Returns:
            bool: True if email context exists
        """
        if not user_id or not conversation_id:
            return False
        
        storage_key = f"{user_id}:{conversation_id}"
        
        try:
            with self._lock:  # Pattern 4: Thread Lock
                has_context = storage_key in self._storage
                
                if has_context:
                    logger.debug(f"[EmailContextStorage] ✅ Email context exists - key: {storage_key}")
                
                return has_context
                
        except Exception as e:
            logger.error(f"[EmailContextStorage] Failed to check email context: {e}", exc_info=True)
            return False
    
    def clear_email_context(
        self,
        user_id: str,
        conversation_id: str
    ) -> bool:
        """
        Clear email context for a conversation.
        
        PATTERN: Pattern 4 (Atomicity & Thread Safety)
        Thread-safe operation using lock.
        
        Args:
            user_id: User ID
            conversation_id: Conversation ID
        
        Returns:
            bool: True if successfully cleared
        """
        if not user_id or not conversation_id:
            return False
        
        storage_key = f"{user_id}:{conversation_id}"
        
        try:
            with self._lock:  # Pattern 4: Thread Lock
                if storage_key in self._storage:
                    del self._storage[storage_key]
                    logger.info(f"[EmailContextStorage] ✅ Cleared email context - key: {storage_key}")
                    return True
                else:
                    logger.debug(f"[EmailContextStorage] Email context not found - key: {storage_key}")
                    return False
                
        except Exception as e:
            logger.error(f"[EmailContextStorage] Failed to clear email context: {e}", exc_info=True)
            return False


# Singleton instance (Pattern 4: Thread Lock for singleton)
_email_context_storage: Optional[EmailContextStorage] = None
_storage_lock = threading.Lock()


def get_email_context_storage() -> EmailContextStorage:
    """
    Get singleton email context storage instance (thread-safe).
    
    PATTERN: Pattern 4 (Atomicity & Thread Safety)
    Uses threading.Lock for singleton initialization.
    """
    global _email_context_storage
    
    if _email_context_storage is None:
        with _storage_lock:  # Pattern 4: Thread Lock
            if _email_context_storage is None:
                _email_context_storage = EmailContextStorage()
    
    return _email_context_storage

