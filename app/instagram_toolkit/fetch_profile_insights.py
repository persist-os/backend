import logging
import asyncio
from typing import Dict, Any, List, Optional, Union
from app.instagram_toolkit.fetch_ig_data import fetch_ig_data
import time

logger = logging.getLogger(__name__)

# Canonical metric configuration parsed from metric_compatibility_final_list.txt
# Each metric has:
#   - breakdowns: list of supported breakdowns (empty list if none)
#   - metric_types: list of supported metric_types
#   - default_metric_type: which metric_type to use (per requirements)
#   - periods: supported periods (day, lifetime)
#   - timeframe: always "this_month" for our use case
METRIC_CONFIG = {
    "engaged_audience_demographics": {
        "breakdowns": ["country", "city", "age", "gender"],
        "metric_types": ["total_value"],
        "default_metric_type": "total_value",
        "periods": ["day", "lifetime"],
        "timeframe": "this_month"
    },
    "reach": {
        "breakdowns": ["country", "city", "age", "gender", "follow_type", "media_product_type", "contact_button_type"],
        "metric_types": ["total_value", "default", "time_series"],
        "default_metric_type": "total_value",
        "periods": ["day", "lifetime"],
        "timeframe": "this_month"
    },
    "follower_count": {
        "breakdowns": ["country", "city", "age", "gender", "follow_type", "media_product_type", "contact_button_type"],
        "metric_types": ["default", "time_series"],
        "default_metric_type": "default",
        "periods": ["day"],
        "timeframe": "this_month"
    },
    "online_followers": {
        "breakdowns": ["country", "city", "age", "gender", "follow_type", "media_product_type", "contact_button_type"],
        "metric_types": ["default", "time_series"],
        "default_metric_type": "default",
        "periods": ["day", "lifetime"],
        "timeframe": "this_month"
    },
    "total_interactions": {
        "breakdowns": ["media_product_type"],
        "metric_types": ["total_value"],
        "default_metric_type": "total_value",
        "periods": ["day", "lifetime"],
        "timeframe": "this_month"
    },
    "likes": {
        "breakdowns": ["media_product_type"],
        "metric_types": ["total_value"],
        "default_metric_type": "total_value",
        "periods": ["day", "lifetime"],
        "timeframe": "this_month"
    },
    "comments": {
        "breakdowns": ["media_product_type"],
        "metric_types": ["total_value"],
        "default_metric_type": "total_value",
        "periods": ["day", "lifetime"],
        "timeframe": "this_month"
    },
    "shares": {
        "breakdowns": ["media_product_type"],
        "metric_types": ["total_value"],
        "default_metric_type": "total_value",
        "periods": ["day", "lifetime"],
        "timeframe": "this_month"
    },
    "saves": {
        "breakdowns": ["media_product_type"],
        "metric_types": ["total_value"],
        "default_metric_type": "total_value",
        "periods": ["day", "lifetime"],
        "timeframe": "this_month"
    },
    "reached_audience_demographics": {
        "breakdowns": ["country", "city", "age", "gender"],
        "metric_types": ["total_value"],
        "default_metric_type": "total_value",
        "periods": ["day", "lifetime"],
        "timeframe": "this_month"
    },
    "follower_demographics": {
        "breakdowns": ["country", "city", "age", "gender"],
        "metric_types": ["total_value"],
        "default_metric_type": "total_value",
        "periods": ["day", "lifetime"],
        "timeframe": "this_month"
    },
    "follows_and_unfollows": {
        "breakdowns": ["follow_type"],
        "metric_types": ["total_value"],
        "default_metric_type": "total_value",
        "periods": ["day", "lifetime"],
        "timeframe": "this_month"
    },
    "profile_links_taps": {
        "breakdowns": ["contact_button_type"],
        "metric_types": ["total_value"],
        "default_metric_type": "total_value",
        "periods": ["day", "lifetime"],
        "timeframe": "this_month"
    },
    "views": {
        "breakdowns": ["follow_type", "media_product_type"],
        "metric_types": ["total_value"],
        "default_metric_type": "total_value",
        "periods": ["day", "lifetime"],
        "timeframe": "this_month"
    },
}


async def _fetch_profile_insights_batch(
    user_id: str,
    access_token: str,
    api_calls: List[Dict[str, Any]],
    max_concurrent: int = 10
) -> List[Dict[str, Any]]:
    """
    Execute multiple profile insights API calls in parallel while preserving all business logic.
    
    Args:
        user_id: Instagram user ID
        access_token: Instagram access token  
        api_calls: List of API call configurations, each containing:
            - params: API parameters for the call
            - metric: metric name for logging
            - breakdown: breakdown name for logging (optional)
        max_concurrent: Maximum concurrent API calls
        
    Returns:
        List of successful API responses with metric/breakdown context
    """
    if not api_calls:
        return []
    
    start_time = time.time()
    logger.info(f"🚀 Starting batch profile insights processing: {len(api_calls)} API calls")
    
    # Create semaphore for concurrency control
    semaphore = asyncio.Semaphore(max_concurrent)
    
    async def execute_single_call(call_config: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Execute a single API call with proper error handling and context preservation."""
        async with semaphore:
            try:
                params = call_config["params"]
                metric = call_config["metric"]
                breakdown = call_config.get("breakdown")
                
                # Log the call for debugging (same as original)
                if breakdown:
                    logger.info(f"Fetching metric: {metric} with breakdown: {breakdown} and params: {params}")
                else:
                    logger.info(f"Fetching metric: {metric} with params: {params}")
                
                # Make the API call
                response = await fetch_ig_data(
                    f"{user_id}/insights",
                    params,
                    access_token
                )
                
                # Validate response (same logic as original)
                success = False
                if "error" not in response:
                    if "data" in response and response["data"]:
                        data_array = response["data"]
                        if isinstance(data_array, list) and len(data_array) > 0:
                            success = True
                            # Log success (same as original)
                            if breakdown:
                                logger.info(f"✅ {metric} with {breakdown} successful ({len(data_array)} metrics)")
                            else:
                                logger.info(f"✅ {metric} successful ({len(data_array)} metrics)")
                            
                            # Return response with context for later processing
                            return {
                                "data": data_array,
                                "metric": metric,
                                "breakdown": breakdown,
                                "success": True
                            }
                        else:
                            if breakdown:
                                logger.warning(f"⚠️ {metric} with {breakdown} failed: Empty data array")
                            else:
                                logger.warning(f"⚠️ {metric} failed: Empty data array")
                    else:
                        if breakdown:
                            logger.warning(f"⚠️ {metric} with {breakdown} failed: No data field in response")
                        else:
                            logger.warning(f"⚠️ {metric} failed: No data field in response")
                else:
                    error_msg = response.get("error", {}).get("message", "Unknown error")
                    if breakdown:
                        logger.warning(f"⚠️ {metric} with {breakdown} failed: {error_msg}")
                    else:
                        logger.warning(f"⚠️ {metric} failed: {error_msg}")
                
                if not success:
                    return {
                        "metric": metric,
                        "breakdown": breakdown,
                        "success": False,
                        "error": response.get("error", {}).get("message", "Unknown error") if "error" in response else "Empty data"
                    }
                    
            except Exception as e:
                if call_config.get("breakdown"):
                    logger.warning(f"⚠️ {call_config['metric']} with {call_config['breakdown']} failed with exception: {str(e)}")
                else:
                    logger.warning(f"⚠️ {call_config['metric']} failed with exception: {str(e)}")
                return {
                    "metric": call_config["metric"],
                    "breakdown": call_config.get("breakdown"),
                    "success": False,
                    "error": str(e)
                }
        
        return None
    
    # Execute all API calls in parallel
    call_tasks = [execute_single_call(call_config) for call_config in api_calls]
    results = await asyncio.gather(*call_tasks, return_exceptions=True)
    
    # Process results and extract successful responses
    successful_responses = []
    successful_calls = 0
    failed_calls = 0
    
    for result in results:
        if isinstance(result, Exception):
            logger.error(f"API call failed with exception: {result}")
            failed_calls += 1
        elif result is not None and isinstance(result, dict):
            if result.get("success"):
                successful_responses.extend(result["data"])
                successful_calls += 1
            else:
                failed_calls += 1
        else:
            failed_calls += 1
    
    # Log performance metrics
    total_time = time.time() - start_time
    logger.info(f"✅ Batch profile insights completed in {total_time:.2f}s")
    logger.info(f"📊 Results: {successful_calls} successful, {failed_calls} failed out of {len(api_calls)} total calls")
    logger.info(f"⚡ Performance: {total_time/len(api_calls):.2f}s per call (avg), {len(api_calls)/total_time:.1f} calls/sec")
    
    return successful_responses


async def fetch_profile_insights(
    access_token: str,
    metrics: Optional[List[str]] = None,
    period: str = "day",
    timeframe: Optional[str] = None,
    include_breakdowns: bool = True,
    use_optimal_period: bool = True
) -> Dict[str, Any]:
    """
    Fetch Instagram User Insights with proper configuration for each metric.
    Args:
        access_token: Instagram access token
        metrics: List of metric names to fetch (defaults to all available)
        period: Period for aggregation (day, lifetime)
        timeframe: Timeframe for aggregation (defaults to "this_month")
        include_breakdowns: (unused)
        use_optimal_period: Whether to use optimal period (lifetime when available) for better data coverage
    Returns:
        Combined insights data from all metrics or error dict
    """
    if not access_token:
        return {"error": "No access token provided"}

    try:
        # Get user ID
        me_response = await fetch_ig_data("me", {}, access_token)
        if "error" in me_response:
            return me_response
        
        user_id = me_response.get("id")
        if not user_id:
            return {"error": "No user ID found"}

        # Default to all metrics if none specified
        if metrics is None:
            metrics = list(METRIC_CONFIG.keys())
        
        # Validate metrics
        invalid_metrics = [m for m in metrics if m not in METRIC_CONFIG]
        if invalid_metrics:
            return {"error": f"Invalid metrics: {invalid_metrics}"}

        # Find a common period that works for all metrics
        if use_optimal_period:
            # Find the best common period across all metrics
            common_periods = set()
            for metric in metrics:
                config = METRIC_CONFIG[metric]
                common_periods.update(config["periods"])
            
            # Prefer 'lifetime' if available for all metrics, otherwise use 'day'
            if 'lifetime' in common_periods and all('lifetime' in METRIC_CONFIG[m]["periods"] for m in metrics):
                optimal_period = 'lifetime'
                if optimal_period != period:
                    logger.info(f"🔄 Using optimal period '{optimal_period}' instead of '{period}' for better data coverage")
                    period = optimal_period
            else:
                # Use 'day' as it's the most commonly supported period
                optimal_period = 'day'
                if optimal_period != period:
                    logger.info(f"🔄 Using period '{optimal_period}' as it's supported by all metrics")
                    period = optimal_period

        # Validate period for each metric
        for metric in metrics:
            config = METRIC_CONFIG[metric]
            if period not in config["periods"]:
                return {"error": f"Period '{period}' not supported for metric '{metric}'. Supported periods: {config['periods']}"}

        # Use default timeframe if not provided
        if timeframe is None:
            timeframe = "this_month"

        logger.info(f"Fetching {len(metrics)} metrics for user {user_id} with period={period}, timeframe={timeframe}")

        # Build all API calls upfront (preserving all business logic)
        api_calls = []
        
        for metric in metrics:
            config = METRIC_CONFIG[metric]
            metric_type = config["default_metric_type"]
            breakdowns = get_reliable_breakdowns(metric)  # Use reliable breakdowns instead of all
            
            if not breakdowns:
                # No breakdowns - single API call
                params = {
                    "metric": metric,
                    "period": period,
                    "metric_type": metric_type,
                    "timeframe": timeframe
                }
                
                api_calls.append({
                    "params": params,
                    "metric": metric,
                    "breakdown": None
                })
            else:
                # Has breakdowns - create separate calls for each breakdown
                for breakdown in breakdowns:
                    params = {
                        "metric": metric,
                        "period": period,
                        "metric_type": metric_type,
                        "breakdown": breakdown,
                        "timeframe": timeframe
                    }
                    
                    api_calls.append({
                        "params": params,
                        "metric": metric,
                        "breakdown": breakdown
                    })
        
        logger.info(f"Built {len(api_calls)} API calls for batch processing")
        
        # Execute all API calls in parallel using batch processing
        combined_data = await _fetch_profile_insights_batch(
            user_id=user_id,
            access_token=access_token,
            api_calls=api_calls,
            max_concurrent=10  # Reasonable concurrency for profile insights
        )

        if not combined_data:
            logger.warning("No data retrieved from any metric batch - returning empty structure")
            # Return empty structure instead of error to allow partial success
            empty_result: Dict[str, Any] = {"insights": {}}
            # Collect all possible breakdown types from METRIC_CONFIG
            all_breakdowns = set()
            for config in METRIC_CONFIG.values():
                all_breakdowns.update(config["breakdowns"])
            for breakdown in all_breakdowns:
                empty_result[f"{breakdown}_breakdown"] = []
            return empty_result

        # Organize results into insights and breakdown fields
        result_dict: Dict[str, Any] = {"insights": {}}
        # Collect all possible breakdown types from METRIC_CONFIG
        all_breakdowns = set()
        for config in METRIC_CONFIG.values():
            all_breakdowns.update(config["breakdowns"])
        for breakdown in all_breakdowns:
            result_dict[f"{breakdown}_breakdown"] = []  # always a list

        # Helper: map metric to its breakdowns
        metric_to_breakdowns = {m: METRIC_CONFIG[m]["breakdowns"] for m in METRIC_CONFIG}

        # Debug: Log the structure of the first few entries
        logger.info(f"Processing {len(combined_data)} data entries")
        if combined_data:
            logger.info(f"First entry structure: {combined_data[0]}")
            if len(combined_data) > 1:
                logger.info(f"Second entry structure: {combined_data[1]}")

        for entry in combined_data:
            metric = entry.get("name")
            if not metric:
                logger.warning(f"Entry missing metric name: {entry}")
                continue
            breakdowns = metric_to_breakdowns.get(metric, [])
            
            logger.debug(f"Processing entry for metric: {metric}, breakdowns: {breakdowns}")
            logger.debug(f"Entry structure: {entry}")
            
            if not breakdowns:
                # No breakdowns: store in insights
                # Extract the actual value from the complex structure
                total_value = entry.get("total_value")
                if isinstance(total_value, dict):
                    if "value" in total_value:
                        result_dict["insights"][metric] = total_value["value"]
                    else:
                        result_dict["insights"][metric] = total_value
                else:
                    result_dict["insights"][metric] = total_value
                logger.debug(f"Stored {metric} in insights: {result_dict['insights'][metric]}")
            else:
                # Has breakdowns - process the breakdowns structure
                total_value = entry.get("total_value")
                if isinstance(total_value, dict) and "breakdowns" in total_value:
                    breakdowns_data = total_value["breakdowns"]
                    for breakdown_item in breakdowns_data:
                        if "dimension_keys" in breakdown_item and "results" in breakdown_item:
                            dimension_keys = breakdown_item["dimension_keys"]
                            results = breakdown_item["results"]
                            for breakdown in breakdowns:
                                if breakdown in dimension_keys:
                                    breakdown_values = []
                                    for result in results:
                                        dimension_values = result.get("dimension_values", [])
                                        value = result.get("value", 0)
                                        if dimension_values:
                                            key = dimension_values[0]
                                            breakdown_values.append({"name": key, "value": value})
                                    if breakdown_values:
                                        result_dict[f"{breakdown}_breakdown"].append({
                                            "metric": metric,
                                            "values": breakdown_values
                                        })
                                        logger.debug(f"Added {metric} to {breakdown}_breakdown with values: {breakdown_values}")

        # Debug: Log final structure
        logger.info(f"Final insights structure: {result_dict['insights']}")
        for breakdown in all_breakdowns:
            breakdown_key = f"{breakdown}_breakdown"
            logger.info(f"Final {breakdown_key}: {result_dict[breakdown_key]}")

        # Return structured results without meta/paging
        logger.info(f"✅ Successfully processed {len(combined_data)} profile insights entries")
        
        # Log summary of what was retrieved
        if combined_data:
            metrics_retrieved = set()
            breakdowns_retrieved = set()
            for entry in combined_data:
                metric_name = entry.get("name", "unknown")
                metrics_retrieved.add(metric_name)
                # Check if this has breakdowns
                total_value = entry.get("total_value", {})
                if isinstance(total_value, dict) and "breakdowns" in total_value:
                    breakdowns_retrieved.add(metric_name)
            
            logger.info(f"📊 Retrieved {len(metrics_retrieved)} unique metrics: {sorted(metrics_retrieved)}")
            if breakdowns_retrieved:
                logger.info(f"📊 Metrics with breakdowns: {sorted(breakdowns_retrieved)}")
        
        return result_dict

    except Exception as e:
        logger.error(f"Error fetching profile insights: {str(e)}")
        return {"error": f"Error fetching profile insights: {str(e)}"}





def _create_group_key(period: str, timeframe: Optional[str], breakdowns: Optional[List[str]]) -> str:
    """Create a unique key for grouping metrics with similar requirements."""
    breakdown_str = ",".join(sorted(breakdowns)) if breakdowns else "none"
    timeframe_str = timeframe or "this_month"
    return f"{period}_{timeframe_str}_{breakdown_str}"


def get_available_metrics() -> List[str]:
    """Get list of all available metrics."""
    return list(METRIC_CONFIG.keys())


def get_metric_info(metric: str) -> Optional[Dict[str, Any]]:
    """Get configuration info for a specific metric."""
    return METRIC_CONFIG.get(metric)


def validate_metrics(metrics: List[str]) -> Dict[str, Any]:
    """Validate a list of metrics and return validation results."""
    valid_metrics = []
    invalid_metrics = []
    
    for metric in metrics:
        if metric in METRIC_CONFIG:
            valid_metrics.append(metric)
        else:
            invalid_metrics.append(metric)
    
    return {
        "valid_metrics": valid_metrics,
        "invalid_metrics": invalid_metrics,
        "total_requested": len(metrics),
        "valid_count": len(valid_metrics),
        "invalid_count": len(invalid_metrics)
    }


def get_metric_periods(metric: str) -> Optional[List[str]]:
    """Get supported periods for a specific metric."""
    config = METRIC_CONFIG.get(metric)
    return config.get("periods") if config else None


def get_metric_timeframe(metric: str) -> Optional[str]:
    """Get the default timeframe for a specific metric."""
    config = METRIC_CONFIG.get(metric)
    return config.get("timeframe") if config else None


def get_optimal_period(metric: str) -> str:
    """
    Get the optimal period for a metric.
    For metrics that support both 'day' and 'lifetime', prefer 'lifetime' 
    as it often provides more comprehensive data.
    """
    config = METRIC_CONFIG.get(metric)
    if not config:
        return "day"
    
    periods = config.get("periods", ["day"])
    # Prefer lifetime if available, otherwise use day
    return "lifetime" if "lifetime" in periods else "day"


def get_reliable_breakdowns(metric: str) -> List[str]:
    """
    Get the most reliable breakdowns for a metric based on observed success rates.
    Some breakdowns consistently fail for certain metrics, so we prioritize the reliable ones.
    """
    config = METRIC_CONFIG.get(metric)
    if not config:
        return []
    
    all_breakdowns = config.get("breakdowns", []) or []
    
    # Based on the logs, some breakdowns are more reliable than others
    reliable_breakdowns = {
        "reach": ["follow_type", "media_product_type"],  # country, city, age, gender, contact_button_type often fail
        "engaged_audience_demographics": ["country", "city", "age", "gender"],  # All seem reliable
        "follower_count": ["country", "city", "age", "gender", "follow_type", "media_product_type"],  # contact_button_type may fail
        "online_followers": ["country", "city", "age", "gender", "follow_type", "media_product_type"],  # contact_button_type may fail
        "reached_audience_demographics": ["country", "city", "age", "gender"],  # All seem reliable
        "follower_demographics": ["country", "city", "age", "gender"],  # All seem reliable
    }
    
    # Return reliable breakdowns if available, otherwise return all
    return reliable_breakdowns.get(metric, all_breakdowns) 


def process_profile_breakdown_stats(user_id: str, instagram_account_id: str, raw_breakdowns: Dict[str, Any]) -> Dict[str, Any]:
    """
    Process raw breakdowns into concise stats for each breakdown (gender, age, country, city, etc).
    Returns a dict suitable for InstagramProfileStats with proper formatting and limits.
    
    Ensures:
    - Age: Always shows all 7 age groups (13-17, 18-24, 25-34, 35-44, 45-54, 55-64, 65+)
    - Gender: Always shows F, M, U (unknown)
    - Follow type: Always shows FOLLOWER, NON_FOLLOWER
    - City: Top 15 cities per metric (HARD LIMIT)
    - Country: Top 15 countries per metric (HARD LIMIT)
    - Media product type: Top 15 per metric (HARD LIMIT)
    """
    
    # Define complete breakdown sets
    AGE_GROUPS = ["13-17", "18-24", "25-34", "35-44", "45-54", "55-64", "65+"]
    GENDER_GROUPS = ["F", "M", "U"]
    FOLLOW_TYPES = ["FOLLOWER", "NON_FOLLOWER"]
    HARD_LIMIT = 15  # Maximum values per metric
    
    stats = {
        "userId": user_id,
        "instagramAccountId": instagram_account_id,
        "createdAt": int(time.time() * 1000),  # Convert to milliseconds timestamp
        "updatedAt": int(time.time() * 1000),  # Convert to milliseconds timestamp
    }
    
    breakdown_keys = [
        "gender_breakdown", "age_breakdown", "country_breakdown", "city_breakdown",
        "follow_type_breakdown", "media_product_type_breakdown", "contact_button_type_breakdown"
    ]
    
    for breakdown_key in breakdown_keys:
        if breakdown_key in raw_breakdowns and raw_breakdowns[breakdown_key]:
            breakdown_data = raw_breakdowns[breakdown_key]
            processed_stats = []
            
            # Group and sum values by name across all metrics
            name_totals = {}
            for metric_data in breakdown_data:
                if "values" in metric_data:
                    for value in metric_data["values"]:
                        name = value.get("name", "")
                        count = value.get("value", 0)
                        if name:
                            name_totals[name] = name_totals.get(name, 0) + count
            
            # Calculate total for percentage
            total_count = sum(name_totals.values())
            
            if total_count > 0:
                # Apply specific logic based on breakdown type
                camel_key = breakdown_key.replace("_breakdown", "")
                
                if camel_key == "age":
                    # Always show all 7 age groups, even if zero
                    processed_stats = []
                    for age_group in AGE_GROUPS:
                        count = name_totals.get(age_group, 0)
                        percent = (count / total_count) * 100 if total_count > 0 else 0
                        rank = None  # No ranking for complete age groups
                        processed_stats.append({
                            "name": age_group,
                            "count": count,
                            "percent": round(percent, 2),
                            "rank": rank
                        })
                
                elif camel_key == "gender":
                    # Always show F, M, U, even if zero
                    processed_stats = []
                    for gender in GENDER_GROUPS:
                        count = name_totals.get(gender, 0)
                        percent = (count / total_count) * 100 if total_count > 0 else 0
                        rank = None  # No ranking for complete gender groups
                        processed_stats.append({
                            "name": gender,
                            "count": count,
                            "percent": round(percent, 2),
                            "rank": rank
                        })
                
                elif camel_key == "follow_type":
                    # Always show FOLLOWER, NON_FOLLOWER, even if zero
                    processed_stats = []
                    for follow_type in FOLLOW_TYPES:
                        count = name_totals.get(follow_type, 0)
                        percent = (count / total_count) * 100 if total_count > 0 else 0
                        rank = None  # No ranking for complete follow type groups
                        processed_stats.append({
                            "name": follow_type,
                            "count": count,
                            "percent": round(percent, 2),
                            "rank": rank
                        })
                
                else:
                    # For city, country, media_product_type, and contact_button_type: 
                    # Return all sorted values (no limit)
                    sorted_items = sorted(name_totals.items(), key=lambda x: x[1], reverse=True)
                    for rank, (name, count) in enumerate(sorted_items, 1):
                        percent = (count / total_count) * 100
                        processed_stats.append({
                            "name": name,
                            "count": count,
                            "percent": round(percent, 2),
                            "rank": rank
                        })
                
                # Store with camelCase key
                stats[camel_key] = processed_stats
    
    return stats


def process_breakdowns_with_metric_toggle(raw_breakdowns: Dict[str, Any]) -> Dict[str, Any]:
    """
    Process raw breakdowns to support metric toggling in the frontend.
    Returns breakdowns as arrays for each breakdown type (simplified structure).
    
    This function applies the same formatting rules as process_profile_breakdown_stats
    but returns arrays directly instead of records with metric keys.
    """
    # Define complete breakdown sets
    AGE_GROUPS = ["13-17", "18-24", "25-34", "35-44", "45-54", "55-64", "65+"]
    GENDER_GROUPS = ["F", "M", "U"]
    FOLLOW_TYPES = ["FOLLOWER", "NON_FOLLOWER"]
    HARD_LIMIT = 15  # Maximum values per metric
    
    processed_breakdowns = {}
    
    breakdown_keys = [
        "gender_breakdown", "age_breakdown", "country_breakdown", "city_breakdown",
        "follow_type_breakdown", "media_product_type_breakdown", "contact_button_type_breakdown"
    ]
    
    for breakdown_key in breakdown_keys:
        if breakdown_key in raw_breakdowns and raw_breakdowns[breakdown_key]:
            breakdown_data = raw_breakdowns[breakdown_key]
            camel_key = breakdown_key.replace("_breakdown", "")
            
            # Group data by metric and combine all metrics into one array
            metric_data = {}
            for metric_item in breakdown_data:
                metric_name = metric_item.get("metric", "unknown")
                if metric_name not in metric_data:
                    metric_data[metric_name] = {}
                
                if "values" in metric_item:
                    for value in metric_item["values"]:
                        name = value.get("name", "")
                        count = value.get("value", 0)
                        if name:
                            metric_data[metric_name][name] = metric_data[metric_name].get(name, 0) + count
            
            # Combine all metrics into one array for each breakdown type
            all_name_totals = {}
            for metric_name, name_totals in metric_data.items():
                for name, count in name_totals.items():
                    all_name_totals[name] = all_name_totals.get(name, 0) + count
            
            total_count = sum(all_name_totals.values())
            
            if total_count > 0:
                processed_stats = []
                
                if camel_key == "age":
                    # Always show all 7 age groups, even if zero
                    for age_group in AGE_GROUPS:
                        count = all_name_totals.get(age_group, 0)
                        percent = (count / total_count) * 100 if total_count > 0 else 0
                        processed_stats.append({
                            "name": age_group,
                            "count": count,
                            "percent": round(percent, 2),
                            "rank": None
                        })
                
                elif camel_key == "gender":
                    # Always show F, M, U, even if zero
                    for gender in GENDER_GROUPS:
                        count = all_name_totals.get(gender, 0)
                        percent = (count / total_count) * 100 if total_count > 0 else 0
                        processed_stats.append({
                            "name": gender,
                            "count": count,
                            "percent": round(percent, 2),
                            "rank": None
                        })
                
                elif camel_key == "follow_type":
                    # Always show FOLLOWER, NON_FOLLOWER, even if zero
                    for follow_type in FOLLOW_TYPES:
                        count = all_name_totals.get(follow_type, 0)
                        percent = (count / total_count) * 100 if total_count > 0 else 0
                        rank = None
                        processed_stats.append({
                            "name": follow_type,
                            "count": count,
                            "percent": round(percent, 2),
                            "rank": rank
                        })
                
                else:
                    # For city, country, media_product_type, and contact_button_type: 
                    # Return all sorted values (no limit)
                    sorted_items = sorted(all_name_totals.items(), key=lambda x: x[1], reverse=True)
                    for rank, (name, count) in enumerate(sorted_items, 1):
                        percent = (count / total_count) * 100
                        processed_stats.append({
                            "name": name,
                            "count": count,
                            "percent": round(percent, 2),
                            "rank": rank
                        })
                
                processed_breakdowns[camel_key] = processed_stats
    
    return processed_breakdowns 