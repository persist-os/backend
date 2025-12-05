"""
Tool Enrichment Service - Centralized tool enrichment with reusable functions.

Pattern: L:VI (Innovation Principle), PT:5 (Centralized Abstraction), PT:43 (Tool Agent Separation)

This service provides single source of truth for tool enrichment logic:
- Enriches tool results (extract phone, links, emails, addresses)
- Registry of reusable enrichment functions (tool-agnostic)
- Supports multi-stage tool execution (tool chaining)
"""

import logging
import re
import inspect
from typing import Dict, Any, Optional, List, Callable, Union
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


class ToolEnrichmentService:
    """
    Centralized service for tool enrichment.
    
    Provides single source of truth for enrichment logic:
    - Enrichment functions (extractors, formatters, scrapers, generators)
    - Tool-agnostic (works for any tool type)
    - Registry pattern (reusable functions)
    
    Singleton pattern - global instance.
    """
    
    def __init__(self):
        """Initialize service with enrichment registry."""
        self._enrichment_registry: Dict[str, Callable] = {}
        self._register_default_functions()
    
    def _register_default_functions(self):
        """Register default enrichment functions."""
        # Extractors
        self.register_enrichment_function("extract_phone", self._extract_phone)
        self.register_enrichment_function("extract_links", self._extract_links)
        self.register_enrichment_function("extract_email", self._extract_email)
        self.register_enrichment_function("extract_address", self._extract_address)
        
        # Formatters
        self.register_enrichment_function("format_address", self._format_address)
        self.register_enrichment_function("format_phone", self._format_phone)
        self.register_enrichment_function("format_date", self._format_date)
        
        # Generators
        self.register_enrichment_function("get_directions_link", self._get_directions_link)
        self.register_enrichment_function("get_phone_link", self._get_phone_link)
        self.register_enrichment_function("get_email_link", self._get_email_link)
        
        # Scrapers (placeholder - Phase 5 will integrate Crawl4AI)
        self.register_enrichment_function("scrape_website", self._scrape_website_placeholder)
    
    def register_enrichment_function(self, name: str, function: Callable):
        """
        Register enrichment function in registry.
        
        Args:
            name: Function name (e.g., "extract_phone")
            function: Function to register (takes raw_results, returns enriched data)
        """
        self._enrichment_registry[name] = function
        logger.debug(f"[ToolEnrichment] Registered function: {name}")
    
    def get_enrichment_function(self, name: str) -> Optional[Callable]:
        """
        Get enrichment function from registry.
        
        Args:
            name: Function name
            
        Returns:
            Function if found, None otherwise
        """
        return self._enrichment_registry.get(name)
    
    async def enrich(
        self,
        tool_name: str,
        raw_results: Union[Dict[str, Any], List[Dict[str, Any]], str],
        enrichment_functions: List[str]
    ) -> Union[Dict[str, Any], List[Dict[str, Any]]]:
        """
        Apply enrichment functions to raw tool results.
        
        Args:
            tool_name: Name of tool (for logging)
            raw_results: Raw tool results (dict, list, or string)
            enrichment_functions: List of function names to apply
            
        Returns:
            Enriched results (same structure as input)
        """
        if not enrichment_functions:
            return raw_results
        
        enriched = raw_results
        
        for func_name in enrichment_functions:
            func = self.get_enrichment_function(func_name)
            if not func:
                logger.warning(f"[ToolEnrichment] Function not found: {func_name}")
                continue
            
            try:
                if isinstance(enriched, dict):
                    enriched = await self._apply_to_dict(enriched, func)
                elif isinstance(enriched, list):
                    enriched = await self._apply_to_list(enriched, func)
                else:
                    # String or other - try to apply directly (handle both sync and async)
                    if callable(func):
                        if inspect.iscoroutinefunction(func):
                            enriched = await func(enriched)
                        else:
                            enriched = func(enriched)
                    else:
                        enriched = enriched
            except Exception as e:
                logger.error(f"[ToolEnrichment] Error applying {func_name}: {e}")
                continue
        
        return enriched
    
    async def execute_pipeline(
        self,
        primary_tool: str,
        primary_results: Union[Dict[str, Any], List[Dict[str, Any]]],
        enrichment_tools: Optional[List[str]] = None,
        enrichment_functions: Optional[List[str]] = None,
        user_id: Optional[str] = None
    ) -> Union[Dict[str, Any], List[Dict[str, Any]]]:
        """
        Execute multi-stage enrichment pipeline.
        
        Flow:
        1. Detect enrichment needs from primary results (URLs, addresses, etc.)
        2. Execute enrichment tools if needed (e.g., Crawl4AI for URLs)
        3. Apply enrichment functions (extract_phone, extract_links, etc.)
        4. Return enriched results
        
        Args:
            primary_tool: Name of primary tool (e.g., "GoogleMapsTools")
            primary_results: Raw results from primary tool
            enrichment_tools: Optional list of enrichment tool names (e.g., ["Crawl4AITools"])
            enrichment_functions: Optional list of enrichment function names
            user_id: User ID for tool initialization (if enrichment tools needed)
            
        Returns:
            Enriched results (same structure as input)
        """
        logger.info(f"[ToolEnrichment] Starting pipeline for {primary_tool}")
        
        enriched = primary_results
        
        # Step 1: Detect enrichment needs
        detected_needs = self._detect_enrichment_needs(enriched)
        logger.debug(f"[ToolEnrichment] Detected needs: {detected_needs}")
        
        # Step 2: Execute enrichment tools if needed
        if detected_needs.get("has_urls") and enrichment_tools:
            for tool_name in enrichment_tools:
                if "Crawl4AI" in tool_name or "crawl" in tool_name.lower():
                    enriched = await self._execute_enrichment_tool(
                        tool_name=tool_name,
                        results=enriched,
                        user_id=user_id
                    )
        
        # Step 3: Apply enrichment functions
        if enrichment_functions:
            enriched = await self.enrich(
                tool_name=primary_tool,
                raw_results=enriched,
                enrichment_functions=enrichment_functions
            )
        else:
            # Auto-apply common enrichment functions based on detected needs
            auto_functions = []
            if detected_needs.get("has_urls"):
                auto_functions.append("extract_links")
            if detected_needs.get("has_addresses"):
                auto_functions.append("extract_address")
                auto_functions.append("get_directions_link")
            if detected_needs.get("has_phone"):
                auto_functions.append("extract_phone")
                auto_functions.append("get_phone_link")
            if detected_needs.get("has_email"):
                auto_functions.append("extract_email")
                auto_functions.append("get_email_link")
            
            if auto_functions:
                enriched = await self.enrich(
                    tool_name=primary_tool,
                    raw_results=enriched,
                    enrichment_functions=auto_functions
                )
        
        logger.info(f"[ToolEnrichment] Pipeline complete for {primary_tool}")
        return enriched
    
    async def add_actions_and_links(
        self,
        data_items: List[Dict[str, Any]],
        tool_name: str,
        user_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Add actions and links to data items based on extracted values.
        
        This is the key function that makes artifacts interactive by adding:
        - actions[]: Clickable buttons (get_directions, call, email, open_url)
        - links[]: Clickable links (website, phone, email, directions)
        
        Args:
            data_items: List of data items (e.g., restaurant objects from Google Maps)
            tool_name: Name of tool (for logging)
            user_id: User ID (for Crawl4AI if needed)
            
        Returns:
            List of data items with actions/links added
        """
        logger.info(f"[ToolEnrichment] Adding actions/links to {len(data_items)} items for tool: {tool_name}")
        
        enriched_items = []
        
        for item in data_items:
            if not isinstance(item, dict):
                enriched_items.append(item)
                continue
            
            item_copy = item.copy()
            actions = []
            links = []
            
            # Extract values from item
            address = item_copy.get('address') or item_copy.get('location') or item_copy.get('formatted_address')
            phone = item_copy.get('phone') or item_copy.get('phone_number') or item_copy.get('formatted_phone_number')
            email = item_copy.get('email')
            website = item_copy.get('website') or item_copy.get('url') or item_copy.get('website_url')
            
            # Extract phone from text if not direct field
            if not phone:
                phone_text = str(item_copy.get('name', '')) + ' ' + str(item_copy.get('address', ''))
                phone = self._extract_phone(phone_text)
            
            # Extract website from text if not direct field
            if not website:
                # Check all string fields for URLs
                for key, value in item_copy.items():
                    if isinstance(value, str) and ('http' in value.lower() or 'www.' in value.lower()):
                        urls = self._extract_links(value)
                        if urls:
                            website = urls[0]
                            break
            
            # Add actions based on available data
            if address:
                directions_url = self._get_directions_link(address)
                if directions_url:
                    actions.append({
                        "type": "get_directions",
                        "url": directions_url,
                        "label": "Get Directions"
                    })
                    links.append({
                        "type": "directions",
                        "url": directions_url,
                        "label": "Directions"
                    })
            
            if phone:
                phone_url = self._get_phone_link(phone)
                if phone_url:
                    actions.append({
                        "type": "call",
                        "url": phone_url,
                        "label": "Call"
                    })
                    links.append({
                        "type": "phone",
                        "url": phone_url,
                        "label": phone
                    })
            
            if email:
                email_url = self._get_email_link(email)
                if email_url:
                    actions.append({
                        "type": "email",
                        "url": email_url,
                        "label": "Email"
                    })
                    links.append({
                        "type": "email",
                        "url": email_url,
                        "label": email
                    })
            
            if website:
                actions.append({
                    "type": "open_url",
                    "url": website,
                    "label": "View Website"
                })
                links.append({
                    "type": "website",
                    "url": website,
                    "label": "Website"
                })
                
                # Trigger Crawl4AI for website scraping (if URLs detected)
                if user_id:
                    try:
                        # Check if we should scrape this website
                        detected_needs = self._detect_enrichment_needs({"url": website})
                        if detected_needs.get("has_urls"):
                            # Execute Crawl4AI enrichment tool
                            scraped_data = await self._execute_enrichment_tool(
                                tool_name="Crawl4AITools",
                                results={"url": website},
                                user_id=user_id
                            )
                            
                            # Merge scraped data (phone, menu links, etc.)
                            if isinstance(scraped_data, dict) and scraped_data.get("_scraped_data"):
                                scraped_content = scraped_data.get("_scraped_data", {}).get(website, {})
                                if scraped_content:
                                    # Extract additional phone/email from scraped content
                                    scraped_text = str(scraped_content.get("content", ""))
                                    if not phone:
                                        phone = self._extract_phone(scraped_text)
                                        if phone:
                                            phone_url = self._get_phone_link(phone)
                                            if phone_url:
                                                actions.append({
                                                    "type": "call",
                                                    "url": phone_url,
                                                    "label": "Call"
                                                })
                                    
                                    if not email:
                                        email = self._extract_email(scraped_text)
                                        if email:
                                            email_url = self._get_email_link(email)
                                            if email_url:
                                                actions.append({
                                                    "type": "email",
                                                    "url": email_url,
                                                    "label": "Email"
                                                })
                    except Exception as e:
                        logger.warning(f"[ToolEnrichment] Crawl4AI scraping failed for {website}: {e}")
                        # Continue without scraped data (graceful degradation)
            
            # Add actions/links to item
            if actions:
                item_copy['actions'] = actions
            if links:
                item_copy['links'] = links
            
            enriched_items.append(item_copy)
        
        logger.info(f"[ToolEnrichment] ✅ Added actions/links to {len(enriched_items)} items")
        return enriched_items
    
    def _detect_enrichment_needs(self, results: Union[Dict[str, Any], List[Dict[str, Any]]]) -> Dict[str, bool]:
        """
        Detect enrichment needs from results (URLs, addresses, phone, email).
        
        Returns:
            Dict with flags: has_urls, has_addresses, has_phone, has_email
        """
        needs = {
            "has_urls": False,
            "has_addresses": False,
            "has_phone": False,
            "has_email": False
        }
        
        def check_value(value: Any):
            """Recursively check value for enrichment signals."""
            if isinstance(value, str):
                # Check for URLs
                if re.search(r'https?://', value):
                    needs["has_urls"] = True
                # Check for addresses
                if re.search(r'\d+\s+[A-Za-z0-9\s]+(?:Street|St|Avenue|Ave|Road|Rd)', value, re.IGNORECASE):
                    needs["has_addresses"] = True
                # Check for phone
                if re.search(r'\+?[0-9]{1,3}[-.\s]?[0-9]{1,4}[-.\s]?[0-9]{1,4}[-.\s]?[0-9]{1,9}', value):
                    needs["has_phone"] = True
                # Check for email
                if re.search(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', value):
                    needs["has_email"] = True
            elif isinstance(value, dict):
                for v in value.values():
                    check_value(v)
            elif isinstance(value, list):
                for item in value:
                    check_value(item)
        
        check_value(results)
        return needs
    
    async def _execute_enrichment_tool(
        self,
        tool_name: str,
        results: Union[Dict[str, Any], List[Dict[str, Any]]],
        user_id: Optional[str] = None
    ) -> Union[Dict[str, Any], List[Dict[str, Any]]]:
        """
        Execute enrichment tool (e.g., Crawl4AI) on results with URLs.
        
        Args:
            tool_name: Name of enrichment tool
            results: Results containing URLs to scrape
            user_id: User ID for tool initialization
            
        Returns:
            Results with scraped content added
        """
        if not user_id:
            logger.warning(f"[ToolEnrichment] Cannot execute {tool_name} without user_id")
            return results
        
        try:
            from app.services.tool_initialization_service import initialize_tool
            tool_instance = await initialize_tool(tool_name, user_id)
            
            if not tool_instance:
                logger.warning(f"[ToolEnrichment] Failed to initialize {tool_name}")
                return results
            
            # Extract URLs from results
            urls = self._extract_all_urls(results)
            if not urls:
                logger.debug(f"[ToolEnrichment] No URLs found in results for {tool_name}")
                return results
            
            # Scrape URLs (Phase 5 will implement full Crawl4AI integration)
            # For now, use placeholder scrape_website function
            scraped_data = {}
            for url in urls[:5]:  # Limit to 5 URLs
                scrape_func = self.get_enrichment_function("scrape_website")
                if scrape_func:
                    scraped = await scrape_func(url) if inspect.iscoroutinefunction(scrape_func) else scrape_func(url)
                    if scraped:
                        scraped_data[url] = scraped
            
            # Merge scraped data into results
            enriched = self._merge_scraped_data(results, scraped_data)
            logger.info(f"[ToolEnrichment] Executed {tool_name} on {len(urls)} URLs")
            return enriched
            
        except Exception as e:
            logger.error(f"[ToolEnrichment] Error executing {tool_name}: {e}", exc_info=True)
            return results
    
    def _extract_all_urls(self, data: Union[Dict[str, Any], List[Dict[str, Any]]]) -> List[str]:
        """Extract all URLs from nested data structure."""
        urls = []
        
        def extract(value: Any):
            if isinstance(value, str):
                url_matches = re.findall(r'https?://[^\s<>"{}|\\^`\[\]]+', value)
                urls.extend(url_matches)
            elif isinstance(value, dict):
                for v in value.values():
                    extract(v)
            elif isinstance(value, list):
                for item in value:
                    extract(item)
        
        extract(data)
        return list(set(urls))  # Deduplicate
    
    def _merge_scraped_data(
        self,
        results: Union[Dict[str, Any], List[Dict[str, Any]]],
        scraped_data: Dict[str, Any]
    ) -> Union[Dict[str, Any], List[Dict[str, Any]]]:
        """Merge scraped data into results structure."""
        if isinstance(results, dict):
            # Add scraped_data to results
            enriched = results.copy()
            enriched["_scraped_data"] = scraped_data
            return enriched
        elif isinstance(results, list):
            # Add scraped_data to each item that has matching URL
            enriched = []
            for item in results:
                item_copy = item.copy() if isinstance(item, dict) else item
                if isinstance(item_copy, dict):
                    # Check if item has URL that was scraped
                    item_urls = self._extract_all_urls(item_copy)
                    for url in item_urls:
                        if url in scraped_data:
                            item_copy["_scraped_content"] = scraped_data[url]
                            break
                enriched.append(item_copy)
            return enriched
        return results
    
    async def _apply_to_dict(self, data: Dict[str, Any], func: Callable) -> Dict[str, Any]:
        """Apply enrichment function to dictionary (recursive)."""
        result = {}
        for key, value in data.items():
            if isinstance(value, dict):
                result[key] = await self._apply_to_dict(value, func)
            elif isinstance(value, list):
                result[key] = await self._apply_to_list(value, func)
            else:
                # Apply function to value (handle both sync and async functions)
                if callable(func):
                    if inspect.iscoroutinefunction(func):
                        enriched_value = await func(value)
                    else:
                        enriched_value = func(value)
                    result[key] = enriched_value if enriched_value is not None else value
                else:
                    result[key] = value
        return result
    
    async def _apply_to_list(self, data: List[Any], func: Callable) -> List[Any]:
        """Apply enrichment function to list (recursive)."""
        result = []
        for item in data:
            if isinstance(item, dict):
                result.append(await self._apply_to_dict(item, func))
            elif isinstance(item, list):
                result.append(await self._apply_to_list(item, func))
            else:
                # Apply function to item (handle both sync and async functions)
                if callable(func):
                    if inspect.iscoroutinefunction(func):
                        enriched_item = await func(item)
                    else:
                        enriched_item = func(item)
                    result.append(enriched_item if enriched_item is not None else item)
                else:
                    result.append(item)
        return result
    
    # ===== EXTRACTOR FUNCTIONS =====
    
    def _extract_phone(self, text: Any) -> Optional[str]:
        """Extract phone number from text."""
        if not isinstance(text, str):
            return None
        
        # Common phone patterns
        patterns = [
            r'\+?1?[-.\s]?\(?([0-9]{3})\)?[-.\s]?([0-9]{3})[-.\s]?([0-9]{4})',  # US format
            r'\+?[0-9]{1,3}[-.\s]?[0-9]{1,4}[-.\s]?[0-9]{1,4}[-.\s]?[0-9]{1,9}',  # International
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return match.group(0)
        return None
    
    def _extract_links(self, text: Any) -> List[str]:
        """Extract URLs from text."""
        if not isinstance(text, str):
            return []
        
        # URL pattern
        url_pattern = r'https?://[^\s<>"{}|\\^`\[\]]+'
        matches = re.findall(url_pattern, text)
        return matches
    
    def _extract_email(self, text: Any) -> Optional[str]:
        """Extract email address from text."""
        if not isinstance(text, str):
            return None
        
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
        match = re.search(email_pattern, text)
        return match.group(0) if match else None
    
    def _extract_address(self, text: Any) -> Optional[str]:
        """Extract address from text (basic pattern)."""
        if not isinstance(text, str):
            return None
        
        # Basic address pattern (street number + street name)
        address_pattern = r'\d+\s+[A-Za-z0-9\s]+(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Ln|Drive|Dr|Court|Ct|Place|Pl)'
        match = re.search(address_pattern, text, re.IGNORECASE)
        return match.group(0) if match else None
    
    # ===== FORMATTER FUNCTIONS =====
    
    def _format_address(self, address: Any) -> Optional[str]:
        """Format address string (normalize)."""
        if not isinstance(address, str):
            return None
        
        # Basic normalization (remove extra spaces, capitalize)
        normalized = ' '.join(address.split())
        return normalized
    
    def _format_phone(self, phone: Any) -> Optional[str]:
        """Format phone number (normalize)."""
        if not isinstance(phone, str):
            return None
        
        # Remove non-digit characters except +
        digits = re.sub(r'[^\d+]', '', phone)
        if digits.startswith('+'):
            return digits
        elif len(digits) == 10:
            return f"+1{digits}"  # Assume US
        elif len(digits) == 11 and digits.startswith('1'):
            return f"+{digits}"
        return phone
    
    def _format_date(self, date: Any) -> Optional[str]:
        """Format date string (placeholder - basic normalization)."""
        if not isinstance(date, str):
            return None
        return date.strip()
    
    # ===== GENERATOR FUNCTIONS =====
    
    def _get_directions_link(self, address: Any) -> Optional[str]:
        """Generate Google Maps directions link."""
        if not isinstance(address, str):
            return None
        
        # URL encode address
        from urllib.parse import quote
        encoded_address = quote(address)
        return f"https://www.google.com/maps/dir/?api=1&destination={encoded_address}"
    
    def _get_phone_link(self, phone: Any) -> Optional[str]:
        """Generate tel: link."""
        if not isinstance(phone, str):
            return None
        
        # Remove non-digit characters except +
        digits = re.sub(r'[^\d+]', '', phone)
        return f"tel:{digits}"
    
    def _get_email_link(self, email: Any) -> Optional[str]:
        """Generate mailto: link."""
        if not isinstance(email, str):
            return None
        
        return f"mailto:{email}"
    
    # ===== SCRAPER FUNCTIONS =====
    
    async def _scrape_website_placeholder(self, url: Any) -> Optional[Dict[str, Any]]:
        """
        Placeholder for website scraping (Phase 5 will integrate Crawl4AI).
        
        Returns:
            Placeholder dict indicating scraping will be implemented in Phase 5
        """
        if not isinstance(url, str):
            return None
        
        # Validate URL
        try:
            parsed = urlparse(url)
            if not parsed.scheme or not parsed.netloc:
                return None
        except Exception:
            return None
        
        logger.debug(f"[ToolEnrichment] Scrape website placeholder called for: {url}")
        return {
            "url": url,
            "status": "pending",
            "note": "Website scraping will be implemented in Phase 5 (Crawl4AI integration)"
        }
    


# Global singleton instance
_tool_enrichment_service_instance: Optional[ToolEnrichmentService] = None


def get_tool_enrichment_service() -> ToolEnrichmentService:
    """
    Get global tool enrichment service instance (singleton).
    
    Returns:
        ToolEnrichmentService instance
    """
    global _tool_enrichment_service_instance
    if _tool_enrichment_service_instance is None:
        _tool_enrichment_service_instance = ToolEnrichmentService()
    return _tool_enrichment_service_instance

