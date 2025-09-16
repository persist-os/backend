"""
Centralized Convex HTTP Routes Configuration

Simple route definitions with paths, methods, and parameters.
Update routes here and they'll be used throughout the toolkit.
"""

# Route definitions: path, method, required_params, optional_params, path_params
ROUTES = {
    # ========== USER MANAGEMENT ==========
    "users.list": {
        "path": "api/users",
        "method": "GET",
        "required_params": [],
        "optional_params": [],
        "path_params": []
    },
    
    "users.get_by_id": {
        "path": "api/users/{user_id}",
        "method": "GET",
        "required_params": [],
        "optional_params": [],
        "path_params": ["user_id"]
    },
    
    "users.get_by_email": {
        "path": "api/users/email/{email}",
        "method": "GET",
        "required_params": [],
        "optional_params": [],
        "path_params": ["email"]
    },
    
    "users.create": {
        "path": "api/users",
        "method": "POST",
        "required_params": ["name", "email"],
        "optional_params": ["image", "userId"],
        "path_params": []
    },
    
    "users.update": {
        "path": "api/users/{user_id}",
        "method": "PATCH",
        "required_params": ["userId"],
        "optional_params": ["name", "email", "image"],
        "path_params": ["user_id"]
    },
    
    "users.save_insights": {
        "path": "api/users/{user_id}/save_insights",
        "method": "POST",
        "required_params": ["insights"],
        "optional_params": [],
        "path_params": ["user_id"]
    },
    
    "users.get_ambient_data_bundle": {
        "path": "api/users/{user_id}/ambient-data-bundle",
        "method": "GET",
        "required_params": [],
        "optional_params": [],
        "path_params": ["user_id"]
    },
    
    # ========== CHAT & CONVERSATIONS ==========
    "chat.create_conversation": {
        "path": "api/users/{user_id}/create_conversation",
        "method": "POST",
        "required_params": ["userId", "title", "messages"],
        "optional_params": [],
        "path_params": ["user_id"]
    },
    
    "chat.add_message": {
        "path": "api/users/{user_id}/add_message_to_conversation",
        "method": "POST",
        "required_params": ["userId", "conversationId", "message"],
        "optional_params": [],
        "path_params": ["user_id"]
    },
    
    "chat.get_conversation": {
        "path": "api/users/{user_id}/conversations/{conversation_id}",
        "method": "GET",
        "required_params": [],
        "optional_params": [],
        "path_params": ["user_id", "conversation_id"]
    },
    
    "chat.list_user_conversations": {
        "path": "api/users/{user_id}/conversations",
        "method": "GET",
        "required_params": [],
        "optional_params": ["limit"],
        "path_params": ["user_id"]
    },
    
    "chat.get_conversation_direct": {
        "path": "api/conversations/{conversation_id}",
        "method": "GET",
        "required_params": [],
        "optional_params": [],
        "path_params": ["conversation_id"]
    },
    
    "chat.get_conversation_chat": {
        "path": "api/chat/conversations/{conversation_id}",
        "method": "GET",
        "required_params": [],
        "optional_params": [],
        "path_params": ["conversation_id"]
    },
    
    # ========== API KEYS ==========
    "api_keys.create": {
        "path": "api/api-keys",
        "method": "POST",
        "required_params": ["user_id", "key_hash", "clientType"],
        "optional_params": ["key_id", "scopes", "rate_tier"],
        "path_params": []
    },
    
    "api_keys.validate": {
        "path": "api/api-keys/validate",
        "method": "POST",
        "required_params": ["key_hash"],
        "optional_params": [],
        "path_params": []
    },
    
    "api_keys.list_user_keys": {
        "path": "api/api-keys/user/{user_id}",
        "method": "GET",
        "required_params": [],
        "optional_params": [],
        "path_params": ["user_id"]
    },
    
    "api_keys.delete": {
        "path": "api/api-keys/delete",
        "method": "DELETE",
        "required_params": ["key_id"],
        "optional_params": ["user_id"],
        "path_params": []
    },
    
    # ========== RATE LIMITING ==========
    "rate_limit.get_data": {
        "path": "getRateLimitData",
        "method": "POST",
        "required_params": ["id", "window_start"],
        "optional_params": [],
        "path_params": []
    },
    
    "rate_limit.add_request": {
        "path": "addRateLimitRequest",
        "method": "POST",
        "required_params": ["id", "timestamp"],
        "optional_params": [],
        "path_params": []
    },
    
    # ========== SMART NOTES ==========
    "smart_notes.create_note": {
        "path": "api/notes",
        "method": "POST",
        "required_params": ["userId"],
        "optional_params": [],
        "path_params": []
    },
    
    "smart_notes.get_note": {
        "path": "api/notes/{note_id}",
        "method": "GET",
        "required_params": ["userId"],
        "optional_params": [],
        "path_params": ["note_id"]
    },
    
    "smart_notes.update_note": {
        "path": "api/notes/{note_id}",
        "method": "PATCH",
        "required_params": ["userId", "updates"],
        "optional_params": [],
        "path_params": ["note_id"]
    },
    
    "smart_notes.delete_note": {
        "path": "api/notes/{note_id}",
        "method": "DELETE",
        "required_params": ["userId"],
        "optional_params": [],
        "path_params": ["note_id"]
    },
    
    "smart_notes.list_user_notes": {
        "path": "api/users/{user_id}/notes",
        "method": "GET",
        "required_params": [],
        "optional_params": ["numItems", "cursor", "type", "important", "tags", "sortField", "sortOrder"],
        "path_params": ["user_id"]
    },
    
    "smart_notes.link_analysis": {
        "path": "api/notes/{note_id}/link-analysis",
        "method": "POST",
        "required_params": ["analysisId", "userId"],
        "optional_params": [],
        "path_params": ["note_id"]
    },
    
    "smart_notes.get_note_analyses": {
        "path": "api/notes/{note_id}/analyses",
        "method": "GET",
        "required_params": [],
        "optional_params": [],
        "path_params": ["note_id"]
    },
    
    # ========== ANALYSES ==========
    "analyses.create": {
        "path": "api/analyses/create",
        "method": "POST",
        "required_params": ["noteId", "platform"],
        "optional_params": ["output", "error"],
        "path_params": []
    },
    
    "analyses.get_by_user_platform": {
        "path": "api/analyses/by-user-platform",
        "method": "GET",
        "required_params": ["userId", "platform"],
        "optional_params": ["limit"],
        "path_params": []
    },
    
    "analyses.get_by_user": {
        "path": "api/analyses/by-user/{user_id}",
        "method": "GET",
        "required_params": [],
        "optional_params": ["limit"],
        "path_params": ["user_id"]
    },
    
    # ========== PERSONAS ==========
    "personas.create": {
        "path": "api/users/{user_id}/personas",
        "method": "POST",
        "required_params": [
            "current_name", "current_description", "experience_level",
            "content_formats", "content_tone", "content_voice", "content_pillars",
            "unique_value", "future_name", "future_description", "goals",
            "desired_impact", "primary_topics", "secondary_topics",
            "tone_descriptors", "style_descriptors", "audience_type", "engagement_style"
        ],
        "optional_params": [],
        "path_params": ["user_id"]
    },
    
    "personas.get": {
        "path": "api/users/{user_id}/personas",
        "method": "GET",
        "required_params": [],
        "optional_params": [],
        "path_params": ["user_id"]
    },
    
    # ========== PERSONA CRYSTALLIZATION ==========
    "persona_crystallization.store_traces": {
        "path": "api/persona-crystallization/store-traces",
        "method": "POST",
        "required_params": ["user_id", "conversation_id", "traces"],
        "optional_params": [],
        "path_params": []
    },
    
    "persona_crystallization.store_insights": {
        "path": "api/persona-crystallization/store-insights",
        "method": "POST",
        "required_params": ["user_id", "insights"],
        "optional_params": [],
        "path_params": []
    },
    
    "persona_crystallization.get_traces": {
        "path": "api/persona-crystallization/get-traces",
        "method": "GET",
        "required_params": ["user_id"],
        "optional_params": ["limit", "conversation_ids"],
        "path_params": []
    },
    
    "persona_crystallization.get_insights": {
        "path": "api/persona-crystallization/get-insights",
        "method": "GET",
        "required_params": ["user_id"],
        "optional_params": ["min_confidence", "limit"],
        "path_params": []
    },
    
    # ========== PROJECT MANAGEMENT ==========
    "projects.update": {
        "path": "api/projects/updateProject",
        "method": "POST",
        "required_params": ["projectId", "userId"],
        "optional_params": [],
        "path_params": []
    },
    
    "projects.update_fingerprint_id": {
        "path": "api/projects/updateProjectFingerprintId",
        "method": "POST",
        "required_params": ["projectId", "userId", "fingerprintId"],
        "optional_params": [],
        "path_params": []
    },
    
    "projects.get_user_projects": {
        "path": "api/projects/getProjectsForUser",
        "method": "GET",
        "required_params": ["userId"],
        "optional_params": [],
        "path_params": []
    },
    
    # ========== PROJECT FINGERPRINTS ==========
    "project_fingerprints.create": {
        "path": "api/project-fingerprint/createFingerprint",
        "method": "POST",
        "required_params": [
            "projectId", "userId", "name", "description", "domain",
            "complexity_level", "collaboration_style", "time_horizon",
            "primary_pattern", "working_style", "decision_making", "energy_patterns",
            "core_intention", "success_vision", "value_creation", "personal_growth",
            "natural_rhythm", "key_phases", "flexibility_preference",
            "tangible_deliverables", "intangible_benefits", "measurement_approach",
            "sharing_intention", "cognitive_load_preference", "information_density",
            "motivation_style", "feedback_frequency", "learning_sensitivity",
            "change_triggers", "stability_zones", "growth_edges",
            "morning_persona", "evening_persona", "event_triggers",
            "base_personality", "project_voice", "question_generation_style",
            "suggestion_approach", "clarification_method", "dynamic_dimensions",
            "user_constraints", "external_dependencies", "support_systems",
            "potential_obstacles", "intelligence_version", "status"
        ],
        "optional_params": [],
        "path_params": []
    },
    
    "project_fingerprints.get": {
        "path": "api/project-fingerprint/getFingerprint",
        "method": "POST",
        "required_params": ["fingerprintId", "userId"],
        "optional_params": [],
        "path_params": []
    },
    
    "project_fingerprints.get_by_project": {
        "path": "api/project-fingerprint/getFingerprintByProject",
        "method": "POST",
        "required_params": ["projectId", "userId"],
        "optional_params": [],
        "path_params": []
    },
    
    "project_fingerprints.update": {
        "path": "api/project-fingerprint/updateFingerprint",
        "method": "POST",
        "required_params": ["fingerprintId", "userId", "updates"],
        "optional_params": [],
        "path_params": []
    },
    
    "project_fingerprints.delete": {
        "path": "api/project-fingerprint/deleteFingerprint",
        "method": "POST",
        "required_params": ["fingerprintId", "userId"],
        "optional_params": [],
        "path_params": []
    },
    
    # ========== PROJECT WIDGETS ==========
    "project_widgets.create": {
        "path": "api/project-widgets/createProjectWidgets",
        "method": "POST",
        "required_params": [],
        "optional_params": [],
        "path_params": []
    },
    
    "project_widgets.get": {
        "path": "api/project-widgets/getProjectWidgets",
        "method": "GET",
        "required_params": ["widgetsId"],
        "optional_params": [],
        "path_params": []
    },
    
    "project_widgets.get_by_project": {
        "path": "api/project-widgets/getProjectWidgetsByProject",
        "method": "GET",
        "required_params": ["projectId"],
        "optional_params": [],
        "path_params": []
    },
    
    "project_widgets.update": {
        "path": "api/project-widgets/updateProjectWidgets",
        "method": "POST",
        "required_params": ["widgetsId"],
        "optional_params": [],
        "path_params": []
    },
    
    "project_widgets.delete": {
        "path": "api/project-widgets/deleteProjectWidgets",
        "method": "POST",
        "required_params": ["widgetsId"],
        "optional_params": [],
        "path_params": []
    },
    
    # ========== STRIPE INTEGRATION ==========
    "stripe.save_customer": {
        "path": "api/users/{user_id}/stripe/customer",
        "method": "POST",
        "required_params": ["stripeCustomerId"],
        "optional_params": [],
        "path_params": ["user_id"]
    },
    
    "stripe.get_customer": {
        "path": "api/users/{user_id}/stripe/customer",
        "method": "GET",
        "required_params": [],
        "optional_params": [],
        "path_params": ["user_id"]
    },
    
    "stripe.update_customer": {
        "path": "api/users/{user_id}/stripe/customer/update",
        "method": "POST",
        "required_params": [],
        "optional_params": [],
        "path_params": ["user_id"]
    },
    
    "stripe.save_subscription": {
        "path": "api/users/{user_id}/stripe/subscription",
        "method": "POST",
        "required_params": [
            "userId", "stripeSubscriptionId", "stripeCustomerId", "status",
            "plan", "priceId", "currentPeriodStart", "currentPeriodEnd",
            "cancelAtPeriodEnd", "includedRequests", "meteredPriceId"
        ],
        "optional_params": ["canceledAt", "subscriptionItemId"],
        "path_params": ["user_id"]
    },
    
    "stripe.get_subscription": {
        "path": "api/users/{user_id}/stripe/subscription",
        "method": "GET",
        "required_params": [],
        "optional_params": [],
        "path_params": ["user_id"]
    },
    
    "stripe.update_subscription": {
        "path": "api/stripe/subscriptions/{subscription_id}",
        "method": "PATCH",
        "required_params": ["data"],
        "optional_params": [],
        "path_params": ["subscription_id"]
    },
    
    "stripe.lookup_by_subscription": {
        "path": "api/users/lookup/subscription/{subscription_id}",
        "method": "GET",
        "required_params": [],
        "optional_params": [],
        "path_params": ["subscription_id"]
    },
    
    "stripe.lookup_by_customer": {
        "path": "api/users/lookup/customer/{customer_id}",
        "method": "GET",
        "required_params": [],
        "optional_params": [],
        "path_params": ["customer_id"]
    },
    
    # ========== USAGE TRACKING ==========
    "usage.log_event": {
        "path": "api/users/{user_id}/usage/log",
        "method": "POST",
        "required_params": ["userId", "timestamp", "model", "status", "qty"],
        "optional_params": ["endpoint", "method", "path", "statusCode", "userAgent", "ip", "requestId"],
        "path_params": ["user_id"]
    },
    
    "usage.get_summary": {
        "path": "api/users/{user_id}/usage/summary",
        "method": "GET",
        "required_params": [],
        "optional_params": [],
        "path_params": ["user_id"]
    },
    
    "usage.reset_period": {
        "path": "api/users/{user_id}/usage/reset",
        "method": "POST",
        "required_params": ["userId", "periodStart", "periodEnd", "includedRequests"],
        "optional_params": [],
        "path_params": ["user_id"]
    },
    
    # ========== GMAIL INTEGRATION ==========
    "gmail.get_last_fetch": {
        "path": "api/query/getLastGmailFetch",
        "method": "POST",
        "required_params": ["userId"],
        "optional_params": [],
        "path_params": []
    },
    
    "gmail.update_last_fetch": {
        "path": "api/mutation/updateLastGmailFetch",
        "method": "POST",
        "required_params": ["userId"],
        "optional_params": ["timestamp"],
        "path_params": []
    }
}