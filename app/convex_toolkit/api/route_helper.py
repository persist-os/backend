"""
Route Helper Utilities

This module provides convenient wrappers around the centralized route definitions
to make API calls simpler and more maintainable.
"""

from typing import Dict, Any, Optional
from .base import call_convex_api, call_convex_api_custom_query
from ..route_config import get_route_config, build_convex_call


async def call_route(route_name: str, **kwargs) -> Dict[str, Any]:
    """
    Make a Convex API call using the centralized route configuration.
    
    Args:
        route_name: Dot-separated path to route (e.g., "users.list", "chat.create_conversation")
        **kwargs: Parameters for the route
        
    Returns:
        Dict containing the API response
        
    Example:
        # Create a user
        response = await call_route("users.create", name="John", email="john@example.com")
        
        # Get user by ID
        response = await call_route("users.get_by_id", user_id="123")
        
        # Create conversation
        response = await call_route("chat.create_conversation", 
                                  user_id="123", userId="123", 
                                  title="Test", messages=[])
    """
    path, method, args = build_convex_call(route_name, **kwargs)
    return await call_convex_api(path, method, args)


class ConvexAPI:
    """
    High-level API wrapper that provides organized access to all Convex endpoints.
    
    This class organizes API calls by functionality and handles parameter validation
    automatically based on the route definitions.
    
    Usage:
        api = ConvexAPI()
        
        # User operations
        users = await api.users.list()
        user = await api.users.get_by_id("123")
        new_user = await api.users.create("John", "john@example.com")
        
        # Chat operations
        conversation = await api.chat.create_conversation("123", "Test", [])
        messages = await api.chat.list_user_conversations("123")
    """
    
    def __init__(self):
        self._users = self.Users()
        self._chat = self.Chat()
        self._api_keys = self.APIKeys()
        self._smart_notes = self.SmartNotes()
        self._analyses = self.Analyses()
        self._personas = self.Personas()
        self._persona_crystallization = self.PersonaCrystallization()
        self._projects = self.Projects()
        self._project_fingerprints = self.ProjectFingerprints()
        self._project_widgets = self.ProjectWidgets()
        self._stripe = self.Stripe()
        self._usage = self.Usage()
        self._gmail = self.Gmail()
        self._rate_limit = self.RateLimit()
    
    @property
    def users(self):
        return self._users
    
    @property
    def chat(self):
        return self._chat
    
    @property
    def api_keys(self):
        return self._api_keys
    
    @property
    def smart_notes(self):
        return self._smart_notes
    
    @property
    def analyses(self):
        return self._analyses
    
    @property
    def personas(self):
        return self._personas
    
    @property
    def persona_crystallization(self):
        return self._persona_crystallization
    
    @property
    def projects(self):
        return self._projects
    
    @property
    def project_fingerprints(self):
        return self._project_fingerprints
    
    @property
    def project_widgets(self):
        return self._project_widgets
    
    @property
    def stripe(self):
        return self._stripe
    
    @property
    def usage(self):
        return self._usage
    
    @property
    def gmail(self):
        return self._gmail
    
    @property
    def rate_limit(self):
        return self._rate_limit
    
    # ========== USER OPERATIONS ==========
    class Users:
        async def list(self) -> Dict[str, Any]:
            return await call_route("users.list")
        
        async def get_by_id(self, user_id: str) -> Dict[str, Any]:
            return await call_route("users.get_by_id", user_id=user_id)
        
        async def get_by_email(self, email: str) -> Dict[str, Any]:
            return await call_route("users.get_by_email", email=email)
        
        async def create(self, name: str, email: str, image: Optional[str] = None, 
                        user_id: Optional[str] = None) -> Dict[str, Any]:
            return await call_route("users.create", name=name, email=email, 
                                  image=image, userId=user_id)
        
        async def update(self, user_id: str, name: Optional[str] = None, 
                        email: Optional[str] = None, image: Optional[str] = None) -> Dict[str, Any]:
            return await call_route("users.update", user_id=user_id, userId=user_id,
                                  name=name, email=email, image=image)
        
        async def save_insights(self, user_id: str, insights: list) -> Dict[str, Any]:
            return await call_route("users.save_insights", user_id=user_id, insights=insights)
        
        async def get_ambient_data_bundle(self, user_id: str) -> Dict[str, Any]:
            return await call_route("users.get_ambient_data_bundle", user_id=user_id)
    
    # ========== CHAT OPERATIONS ==========
    class Chat:
        async def create_conversation(self, user_id: str, title: str, messages: list) -> Dict[str, Any]:
            return await call_route("chat.create_conversation", user_id=user_id, 
                                  userId=user_id, title=title, messages=messages)
        
        async def add_message(self, user_id: str, conversation_id: str, message: dict) -> Dict[str, Any]:
            return await call_route("chat.add_message", user_id=user_id, userId=user_id,
                                  conversationId=conversation_id, message=message)
        
        async def get_conversation(self, user_id: str, conversation_id: str) -> Dict[str, Any]:
            return await call_route("chat.get_conversation", user_id=user_id, 
                                  conversation_id=conversation_id)
        
        async def list_user_conversations(self, user_id: str, limit: Optional[int] = None) -> Dict[str, Any]:
            return await call_route("chat.list_user_conversations", user_id=user_id, limit=limit)
    
    # ========== API KEYS OPERATIONS ==========
    class APIKeys:
        async def create(self, user_id: str, key_hash: str, client_type: str = "web",
                        key_id: Optional[str] = None, scopes: Optional[list] = None, 
                        rate_tier: Optional[str] = None) -> Dict[str, Any]:
            return await call_route("api_keys.create", user_id=user_id, key_hash=key_hash,
                                  clientType=client_type, key_id=key_id, scopes=scopes, 
                                  rate_tier=rate_tier)
        
        async def validate(self, key_hash: str) -> Dict[str, Any]:
            return await call_route("api_keys.validate", key_hash=key_hash)
        
        async def list_user_keys(self, user_id: str) -> Dict[str, Any]:
            return await call_route("api_keys.list_user_keys", user_id=user_id)
        
        async def delete(self, key_id: str, user_id: Optional[str] = None) -> Dict[str, Any]:
            return await call_route("api_keys.delete", key_id=key_id, user_id=user_id)
    
    # ========== SMART NOTES OPERATIONS ==========
    class SmartNotes:
        async def create(self, user_id: str, **note_data) -> Dict[str, Any]:
            return await call_route("smart_notes.create_note", userId=user_id, **note_data)
        
        async def get(self, note_id: str, user_id: str) -> Dict[str, Any]:
            return await call_route("smart_notes.get_note", note_id=note_id, userId=user_id)
        
        async def update(self, note_id: str, user_id: str, updates: dict) -> Dict[str, Any]:
            return await call_route("smart_notes.update_note", note_id=note_id, 
                                  userId=user_id, updates=updates)
        
        async def delete(self, note_id: str, user_id: str) -> Dict[str, Any]:
            return await call_route("smart_notes.delete_note", note_id=note_id, userId=user_id)
        
        async def list_for_user(self, user_id: str, num_items: Optional[int] = None,
                               cursor: Optional[str] = None, **filters) -> Dict[str, Any]:
            return await call_route("smart_notes.list_user_notes", user_id=user_id,
                                  numItems=num_items, cursor=cursor, **filters)
        
        async def link_analysis(self, note_id: str, analysis_id: str, user_id: str) -> Dict[str, Any]:
            return await call_route("smart_notes.link_analysis", note_id=note_id,
                                  analysisId=analysis_id, userId=user_id)
        
        async def get_analyses(self, note_id: str) -> Dict[str, Any]:
            return await call_route("smart_notes.get_note_analyses", note_id=note_id)
    
    # ========== ANALYSES OPERATIONS ==========
    class Analyses:
        async def create(self, note_id: str, platform: str, output: Optional[dict] = None,
                        error: Optional[str] = None) -> Dict[str, Any]:
            return await call_route("analyses.create", noteId=note_id, platform=platform,
                                  output=output, error=error)
        
        async def get_by_user_platform(self, user_id: str, platform: str, 
                                      limit: Optional[int] = None) -> Dict[str, Any]:
            return await call_route("analyses.get_by_user_platform", userId=user_id,
                                  platform=platform, limit=limit)
        
        async def get_by_user(self, user_id: str, limit: Optional[int] = None) -> Dict[str, Any]:
            return await call_route("analyses.get_by_user", user_id=user_id, limit=limit)
    
    # ========== PERSONAS OPERATIONS ==========
    class Personas:
        async def create(self, user_id: str, **persona_data) -> Dict[str, Any]:
            return await call_route("personas.create", user_id=user_id, **persona_data)
        
        async def get(self, user_id: str) -> Dict[str, Any]:
            return await call_route("personas.get", user_id=user_id)
    
    # ========== PERSONA CRYSTALLIZATION OPERATIONS ==========
    class PersonaCrystallization:
        async def store_traces(self, user_id: str, conversation_id: str, traces: list) -> Dict[str, Any]:
            return await call_route("persona_crystallization.store_traces", user_id=user_id,
                                  conversation_id=conversation_id, traces=traces)
        
        async def store_insights(self, user_id: str, insights: list) -> Dict[str, Any]:
            return await call_route("persona_crystallization.store_insights", user_id=user_id,
                                  insights=insights)
        
        async def get_traces(self, user_id: str, limit: Optional[int] = None,
                           conversation_ids: Optional[list] = None) -> Dict[str, Any]:
            return await call_route("persona_crystallization.get_traces", user_id=user_id,
                                  limit=limit, conversation_ids=conversation_ids)
        
        async def get_insights(self, user_id: str, min_confidence: Optional[float] = None,
                             limit: Optional[int] = None) -> Dict[str, Any]:
            return await call_route("persona_crystallization.get_insights", user_id=user_id,
                                  min_confidence=min_confidence, limit=limit)
    
    # ========== PROJECTS OPERATIONS ==========
    class Projects:
        async def update(self, project_id: str, user_id: str, **updates) -> Dict[str, Any]:
            return await call_route("projects.update", projectId=project_id, userId=user_id, **updates)
        
        async def update_fingerprint_id(self, project_id: str, user_id: str, 
                                      fingerprint_id: str) -> Dict[str, Any]:
            return await call_route("projects.update_fingerprint_id", projectId=project_id,
                                  userId=user_id, fingerprintId=fingerprint_id)
        
        async def get_for_user(self, user_id: str) -> Dict[str, Any]:
            return await call_route("projects.get_user_projects", userId=user_id)
    
    # ========== PROJECT FINGERPRINTS OPERATIONS ==========
    class ProjectFingerprints:
        async def create(self, project_id: str, user_id: str, **fingerprint_data) -> Dict[str, Any]:
            return await call_route("project_fingerprints.create", projectId=project_id,
                                  userId=user_id, **fingerprint_data)
        
        async def get(self, fingerprint_id: str, user_id: str) -> Dict[str, Any]:
            return await call_route("project_fingerprints.get", fingerprintId=fingerprint_id,
                                  userId=user_id)
        
        async def get_by_project(self, project_id: str, user_id: str) -> Dict[str, Any]:
            return await call_route("project_fingerprints.get_by_project", projectId=project_id,
                                  userId=user_id)
        
        async def update(self, fingerprint_id: str, user_id: str, updates: dict) -> Dict[str, Any]:
            return await call_route("project_fingerprints.update", fingerprintId=fingerprint_id,
                                  userId=user_id, updates=updates)
        
        async def delete(self, fingerprint_id: str, user_id: str) -> Dict[str, Any]:
            return await call_route("project_fingerprints.delete", fingerprintId=fingerprint_id,
                                  userId=user_id)
    
    # ========== PROJECT WIDGETS OPERATIONS ==========
    class ProjectWidgets:
        async def create(self, **widgets_data) -> Dict[str, Any]:
            return await call_route("project_widgets.create", **widgets_data)
        
        async def get(self, widgets_id: str) -> Dict[str, Any]:
            return await call_route("project_widgets.get", widgetsId=widgets_id)
        
        async def get_by_project(self, project_id: str) -> Dict[str, Any]:
            return await call_route("project_widgets.get_by_project", projectId=project_id)
        
        async def update(self, widgets_id: str, **updates) -> Dict[str, Any]:
            return await call_route("project_widgets.update", widgetsId=widgets_id, **updates)
        
        async def delete(self, widgets_id: str) -> Dict[str, Any]:
            return await call_route("project_widgets.delete", widgetsId=widgets_id)
    
    # ========== STRIPE OPERATIONS ==========
    class Stripe:
        async def save_customer(self, user_id: str, stripe_customer_id: str) -> Dict[str, Any]:
            return await call_route("stripe.save_customer", user_id=user_id,
                                  stripeCustomerId=stripe_customer_id)
        
        async def get_customer(self, user_id: str) -> Dict[str, Any]:
            return await call_route("stripe.get_customer", user_id=user_id)
        
        async def update_customer(self, user_id: str, **updates) -> Dict[str, Any]:
            return await call_route("stripe.update_customer", user_id=user_id, **updates)
        
        async def save_subscription(self, user_id: str, **subscription_data) -> Dict[str, Any]:
            return await call_route("stripe.save_subscription", user_id=user_id, **subscription_data)
        
        async def get_subscription(self, user_id: str) -> Dict[str, Any]:
            return await call_route("stripe.get_subscription", user_id=user_id)
        
        async def update_subscription(self, subscription_id: str, data: dict) -> Dict[str, Any]:
            return await call_route("stripe.update_subscription", subscription_id=subscription_id,
                                  data=data)
        
        async def lookup_by_subscription(self, subscription_id: str) -> Dict[str, Any]:
            return await call_route("stripe.lookup_by_subscription", subscription_id=subscription_id)
        
        async def lookup_by_customer(self, customer_id: str) -> Dict[str, Any]:
            return await call_route("stripe.lookup_by_customer", customer_id=customer_id)
    
    # ========== USAGE OPERATIONS ==========
    class Usage:
        async def log_event(self, user_id: str, timestamp: int, model: str, status: str,
                           qty: int, **tracking_data) -> Dict[str, Any]:
            return await call_route("usage.log_event", user_id=user_id, userId=user_id,
                                  timestamp=timestamp, model=model, status=status, 
                                  qty=qty, **tracking_data)
        
        async def get_summary(self, user_id: str) -> Dict[str, Any]:
            return await call_route("usage.get_summary", user_id=user_id)
        
        async def reset_period(self, user_id: str, period_start: int, period_end: int,
                              included_requests: int) -> Dict[str, Any]:
            return await call_route("usage.reset_period", user_id=user_id, userId=user_id,
                                  periodStart=period_start, periodEnd=period_end,
                                  includedRequests=included_requests)
    
    # ========== GMAIL OPERATIONS ==========
    class Gmail:
        async def get_last_fetch(self, user_id: str) -> Dict[str, Any]:
            return await call_route("gmail.get_last_fetch", userId=user_id)
        
        async def update_last_fetch(self, user_id: str, timestamp: Optional[int] = None) -> Dict[str, Any]:
            return await call_route("gmail.update_last_fetch", userId=user_id, timestamp=timestamp)
    
    # ========== RATE LIMIT OPERATIONS ==========
    class RateLimit:
        async def get_data(self, rate_limit_id: str, window_start: float) -> Dict[str, Any]:
            return await call_route("rate_limit.get_data", id=rate_limit_id, window_start=window_start)
        
        async def add_request(self, rate_limit_id: str, timestamp: float) -> Dict[str, Any]:
            return await call_route("rate_limit.add_request", id=rate_limit_id, timestamp=timestamp)


# Create a global instance for convenience
convex_api = ConvexAPI()
