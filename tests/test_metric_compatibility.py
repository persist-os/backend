import asyncio
import json
import logging
import sys
import os
from typing import Dict, Any, List, Optional, Set

# Add the backend directory to the Python path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(backend_dir)

from app.instagram_toolkit.fetch_ig_data import fetch_ig_data

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# All available metrics from the configuration
ALL_METRICS = [
   "engaged_audience_demographics", "reach", "follower_count", "website_clicks", "profile_views", "online_followers",
    "accounts_engaged", "total_interactions", "likes", "comments", "shares", "saves",
    "replies",  "reached_audience_demographics",
    "follower_demographics", "follows_and_unfollows", "profile_links_taps", "views"
]

# All available periods - testing both day and lifetime
PERIODS = ["day", "lifetime"]

# All available breakdowns
BREAKDOWNS = ["country", "city", "age", "gender", "follow_type", "media_product_type", "contact_button_type"]

# All available metric types
METRIC_TYPES = ["total_value", "default", "time_series"]

# All available timeframes
TIMEFRAMES = ["this_month"]


async def test_metric_compatibility(access_token: str) -> Dict[str, Any]:
    """
    Test all metrics to determine their compatibility with breakdowns and metric types.
    
    Args:
        access_token: Instagram access token for testing
        
    Returns:
        Dictionary with test results for each metric
    """
    if not access_token:
        return {"error": "No access token provided"}
    
    # Get user ID first
    try:
        me_response = await fetch_ig_data("me", {}, access_token)
        if "error" in me_response:
            return me_response
            
        user_id = me_response.get("id")
        if not user_id:
            return {"error": "No user ID found"}
            
        logger.info(f"Testing metrics for user ID: {user_id}")
        
    except Exception as e:
        return {"error": f"Failed to get user ID: {str(e)}"}
    
    results = {}
    
    for metric in ALL_METRICS:
        logger.info(f"Testing metric: {metric}")
        results[metric] = await test_single_metric(user_id, metric, access_token)
        
        # Small delay to avoid rate limiting
        await asyncio.sleep(0.1)
    
    return results


async def test_single_metric(user_id: str, metric: str, access_token: str) -> Dict[str, Any]:
    """
    Test a single metric with all possible combinations.
    
    Args:
        user_id: Instagram user ID
        metric: Metric name to test
        access_token: Instagram access token
        
    Returns:
        Dictionary with test results for this metric
    """
    result = {
        "metric": metric,
        "compatible_breakdowns": [],
        "compatible_metric_types": [],
        "compatible_periods": [],
        "compatible_timeframes": [],
        "test_results": {}
    }
    
    # Test each period
    for period in PERIODS:
        logger.info(f"  Testing {metric} with period={period}")
        
        # Test 1: insights?metric=X&period=Y (basic call)
        basic_params = {
            "metric": metric,
            "period": period
        }
        
        basic_result = await test_api_call(user_id, basic_params, access_token)
        result["test_results"][f"basic_{period}"] = basic_result
        
        logger.info(f"    Testing insights?metric={metric}&period={period}: {'✅ SUCCESS' if basic_result['success'] else '❌ FAILED'}")
        
        if basic_result["success"]:
            result["compatible_periods"].append(period)
        
        # Test 1.5: insights?metric=X&period=Y&timeframe=Z (basic call with timeframe)
        for timeframe in TIMEFRAMES:
            timeframe_params = {
                "metric": metric,
                "period": period,
                "timeframe": timeframe
            }
            
            timeframe_result = await test_api_call(user_id, timeframe_params, access_token)
            result["test_results"][f"timeframe_{period}_{timeframe}"] = timeframe_result
            
            logger.info(f"    Testing insights?metric={metric}&period={period}&timeframe={timeframe}: {'✅ SUCCESS' if timeframe_result['success'] else '❌ FAILED'}")
            
            if timeframe_result["success"]:
                if timeframe not in result["compatible_timeframes"]:
                    result["compatible_timeframes"].append(timeframe)
        
        # Test 2: insights?metric=X&period=Y&breakdown=Z (period + breakdown)
        for breakdown in BREAKDOWNS:
            breakdown_params = {
                "metric": metric,
                "period": period,
                "breakdown": breakdown
            }
            
            breakdown_result = await test_api_call(user_id, breakdown_params, access_token)
            result["test_results"][f"breakdown_{period}_{breakdown}"] = breakdown_result
            
            logger.info(f"    Testing insights?metric={metric}&period={period}&breakdown={breakdown}: {'✅ SUCCESS' if breakdown_result['success'] else '❌ FAILED'}")
            
            if breakdown_result["success"]:
                if breakdown not in result["compatible_breakdowns"]:
                    result["compatible_breakdowns"].append(breakdown)
        
        # Test 2.5: insights?metric=X&period=Y&breakdown=Z&timeframe=W (period + breakdown + timeframe)
        for breakdown in BREAKDOWNS:
            for timeframe in TIMEFRAMES:
                breakdown_timeframe_params = {
                    "metric": metric,
                    "period": period,
                    "breakdown": breakdown,
                    "timeframe": timeframe
                }
                
                breakdown_timeframe_result = await test_api_call(user_id, breakdown_timeframe_params, access_token)
                result["test_results"][f"breakdown_timeframe_{period}_{breakdown}_{timeframe}"] = breakdown_timeframe_result
                
                logger.info(f"    Testing insights?metric={metric}&period={period}&breakdown={breakdown}&timeframe={timeframe}: {'✅ SUCCESS' if breakdown_timeframe_result['success'] else '❌ FAILED'}")
                
                if breakdown_timeframe_result["success"]:
                    if breakdown not in result["compatible_breakdowns"]:
                        result["compatible_breakdowns"].append(breakdown)
                    if timeframe not in result["compatible_timeframes"]:
                        result["compatible_timeframes"].append(timeframe)
        
        # Test 3: insights?metric=X&period=Y&metric_type=Z (period + metric_type)
        for metric_type in METRIC_TYPES:
            metric_type_params = {
                "metric": metric,
                "period": period,
                "metric_type": metric_type
            }
            
            metric_type_result = await test_api_call(user_id, metric_type_params, access_token)
            result["test_results"][f"metric_type_{period}_{metric_type}"] = metric_type_result
            
            logger.info(f"    Testing insights?metric={metric}&period={period}&metric_type={metric_type}: {'✅ SUCCESS' if metric_type_result['success'] else '❌ FAILED'}")
            
            if metric_type_result["success"]:
                if metric_type not in result["compatible_metric_types"]:
                    result["compatible_metric_types"].append(metric_type)
        
        # Test 3.5: insights?metric=X&period=Y&metric_type=Z&timeframe=W (period + metric_type + timeframe)
        for metric_type in METRIC_TYPES:
            for timeframe in TIMEFRAMES:
                metric_type_timeframe_params = {
                    "metric": metric,
                    "period": period,
                    "metric_type": metric_type,
                    "timeframe": timeframe
                }
                
                metric_type_timeframe_result = await test_api_call(user_id, metric_type_timeframe_params, access_token)
                result["test_results"][f"metric_type_timeframe_{period}_{metric_type}_{timeframe}"] = metric_type_timeframe_result
                
                logger.info(f"    Testing insights?metric={metric}&period={period}&metric_type={metric_type}&timeframe={timeframe}: {'✅ SUCCESS' if metric_type_timeframe_result['success'] else '❌ FAILED'}")
                
                if metric_type_timeframe_result["success"]:
                    if metric_type not in result["compatible_metric_types"]:
                        result["compatible_metric_types"].append(metric_type)
                    if timeframe not in result["compatible_timeframes"]:
                        result["compatible_timeframes"].append(timeframe)
        
        # Test 4: insights?metric=X&period=Y&breakdown=Z&metric_type=W (period + breakdown + metric_type)
        for breakdown in BREAKDOWNS:
            for metric_type in METRIC_TYPES:
                both_params = {
                    "metric": metric,
                    "period": period,
                    "breakdown": breakdown,
                    "metric_type": metric_type
                }
                
                both_result = await test_api_call(user_id, both_params, access_token)
                result["test_results"][f"both_{period}_{breakdown}_{metric_type}"] = both_result
                
                logger.info(f"    Testing insights?metric={metric}&period={period}&breakdown={breakdown}&metric_type={metric_type}: {'✅ SUCCESS' if both_result['success'] else '❌ FAILED'}")
                
                # If both test succeeds, add to compatible lists (since individual tests may have failed)
                if both_result["success"]:
                    if breakdown not in result["compatible_breakdowns"]:
                        result["compatible_breakdowns"].append(breakdown)
                    if metric_type not in result["compatible_metric_types"]:
                        result["compatible_metric_types"].append(metric_type)
        
        # Test 4.5: insights?metric=X&period=Y&breakdown=Z&metric_type=W&timeframe=V (period + breakdown + metric_type + timeframe)
        for breakdown in BREAKDOWNS:
            for metric_type in METRIC_TYPES:
                for timeframe in TIMEFRAMES:
                    comprehensive_params = {
                        "metric": metric,
                        "period": period,
                        "breakdown": breakdown,
                        "metric_type": metric_type,
                        "timeframe": timeframe
                    }
                    
                    comprehensive_result = await test_api_call(user_id, comprehensive_params, access_token)
                    result["test_results"][f"comprehensive_{period}_{breakdown}_{metric_type}_{timeframe}"] = comprehensive_result
                    
                    logger.info(f"    Testing insights?metric={metric}&period={period}&breakdown={breakdown}&metric_type={metric_type}&timeframe={timeframe}: {'✅ SUCCESS' if comprehensive_result['success'] else '❌ FAILED'}")
                    
                    # If comprehensive test succeeds, add to compatible lists
                    if comprehensive_result["success"]:
                        if breakdown not in result["compatible_breakdowns"]:
                            result["compatible_breakdowns"].append(breakdown)
                        if metric_type not in result["compatible_metric_types"]:
                            result["compatible_metric_types"].append(metric_type)
                        if timeframe not in result["compatible_timeframes"]:
                            result["compatible_timeframes"].append(timeframe)
    
    return result


async def test_api_call(user_id: str, params: Dict[str, Any], access_token: str) -> Dict[str, Any]:
    """
    Test a single API call and return the result.
    
    Args:
        user_id: Instagram user ID
        params: API parameters
        access_token: Instagram access token
        
    Returns:
        Dictionary with test result
    """
    try:
        response = await fetch_ig_data(f"{user_id}/insights", params, access_token)
        
        # Check if the call was successful
        success = False
        error_msg = None
        
        if "error" not in response:
            if "data" in response and response["data"]:
                # Check if the data array has actual content
                data_array = response["data"]
                if isinstance(data_array, list) and len(data_array) > 0:
                    # Check if the response contains meaningful data (not just metadata)
                    first_item = data_array[0]
                    
                    # Check if the response has actual data values
                    has_meaningful_data = False
                    
                    # Check for total_value with breakdowns (indicates meaningful data)
                    if "total_value" in first_item:
                        total_value = first_item["total_value"]
                        if isinstance(total_value, dict) and "breakdowns" in total_value:
                            breakdowns = total_value["breakdowns"]
                            if isinstance(breakdowns, list) and len(breakdowns) > 0:
                                # Check if breakdowns have actual results
                                for breakdown in breakdowns:
                                    if "results" in breakdown and isinstance(breakdown["results"], list) and len(breakdown["results"]) > 0:
                                        has_meaningful_data = True
                                        break
                    
                    # Check for values array (another form of meaningful data)
                    if "values" in first_item:
                        values = first_item["values"]
                        if isinstance(values, list) and len(values) > 0:
                            has_meaningful_data = True
                    
                    # Check for value field (simple metrics)
                    if "value" in first_item:
                        has_meaningful_data = True
                    
                    # For metrics that only return metadata (like engaged_audience_demographics without breakdown),
                    # we need to check if this is a valid response or just metadata
                    if not has_meaningful_data:
                        # If no meaningful data but we have a breakdown parameter, this might be a valid response
                        # that just doesn't have data for this specific combination
                        if "breakdown" in params:
                            # With breakdown parameter, even metadata-only response might be valid
                            # We'll consider it successful if we get a response without error
                            has_meaningful_data = True
                        else:
                            # Without breakdown, metadata-only response usually means the metric needs breakdowns
                            has_meaningful_data = False
                    
                    success = has_meaningful_data
                    if not has_meaningful_data:
                        error_msg = "Response contains only metadata, no meaningful data"
                else:
                    success = False
                    error_msg = "Empty data array - metric not supported"
            elif "data" in response and not response["data"]:
                # Empty data array - this means the metric doesn't support this combination
                success = False
                error_msg = "Empty data array - metric not supported"
            else:
                success = False
                error_msg = "No data field in response"
        else:
            success = False
            error_msg = response.get("error", {}).get("message", "Unknown error")
        
        # Debug logging for failed calls
        if not success:
            logger.info(f"API call failed for params {params}:")
            logger.info(f"  Response keys: {list(response.keys()) if isinstance(response, dict) else 'Not a dict'}")
            logger.info(f"  Has data: {'data' in response}")
            logger.info(f"  Data type: {type(response.get('data'))}")
            logger.info(f"  Data length: {len(response.get('data', []))}")
            logger.info(f"  Data truthy: {bool(response.get('data'))}")
            
            if "data" in response and response["data"]:
                data_array = response["data"]
                if isinstance(data_array, list) and len(data_array) > 0:
                    first_item = data_array[0]
                    logger.info(f"  First item keys: {list(first_item.keys()) if isinstance(first_item, dict) else 'Not a dict'}")
                    logger.info(f"  Has total_value: {'total_value' in first_item}")
                    if "total_value" in first_item:
                        total_value = first_item["total_value"]
                        logger.info(f"  Total value keys: {list(total_value.keys()) if isinstance(total_value, dict) else 'Not a dict'}")
                        logger.info(f"  Has breakdowns: {'breakdowns' in total_value}")
                        if "breakdowns" in total_value:
                            breakdowns = total_value["breakdowns"]
                            logger.info(f"  Breakdowns length: {len(breakdowns) if isinstance(breakdowns, list) else 'Not a list'}")
                            if isinstance(breakdowns, list) and len(breakdowns) > 0:
                                first_breakdown = breakdowns[0]
                                logger.info(f"  First breakdown keys: {list(first_breakdown.keys()) if isinstance(first_breakdown, dict) else 'Not a dict'}")
                                if "results" in first_breakdown:
                                    results = first_breakdown["results"]
                                    logger.info(f"  Results length: {len(results) if isinstance(results, list) else 'Not a list'}")
        
        return {
            "success": success,
            "error": error_msg,
            "params": params,
            "response_keys": list(response.keys()) if isinstance(response, dict) else [],
            "response_data_length": len(response.get("data", [])) if isinstance(response, dict) else 0
        }
        
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "params": params,
            "response_keys": [],
            "response_data_length": 0
        }


def generate_summary_report(results: Dict[str, Any]) -> str:
    """
    Generate a summary report from the test results.
    
    Args:
        results: Test results dictionary
        
    Returns:
        Formatted summary report
    """
    if "error" in results:
        return f"Error: {results['error']}"
    
    report_lines = []
    report_lines.append("=" * 80)
    report_lines.append("INSTAGRAM METRIC COMPATIBILITY TEST RESULTS")
    report_lines.append("=" * 80)
    report_lines.append("")
    
    for metric, result in results.items():
        if isinstance(result, dict) and "metric" in result:
            report_lines.append(f"Metric: {metric}")
            report_lines.append(f"  Compatible breakdowns: {result['compatible_breakdowns']}")
            report_lines.append(f"  Compatible metric types: {result['compatible_metric_types']}")
            report_lines.append(f"  Compatible periods: {result['compatible_periods']}")
            report_lines.append(f"  Compatible timeframes: {result['compatible_timeframes']}")
            report_lines.append("")
    
    return "\n".join(report_lines)


def generate_final_list(results: Dict[str, Any]) -> str:
    """
    Generate the final list in the format requested by the user.
    
    Args:
        results: Test results dictionary
        
    Returns:
        Formatted final list
    """
    if "error" in results:
        return f"Error: {results['error']}"
    
    report_lines = []
    report_lines.append("FINAL METRIC COMPATIBILITY LIST")
    report_lines.append("=" * 50)
    report_lines.append("")
    
    for metric, result in results.items():
        if isinstance(result, dict) and "metric" in result:
            # Analyze test results for this metric
            supported_periods = []
            supported_breakdowns = []
            supported_metric_types = []
            supported_timeframes = []
            supports_both_simultaneously = False
            supports_timeframe_simultaneously = False
            
            # Check which periods work (any successful call with that period)
            for test_key, test_result in result["test_results"].items():
                if test_result["success"]:
                    # Extract period from the actual parameters used in the test
                    params = test_result.get("params", {})
                    period = params.get("period")
                    if period and period not in supported_periods:
                        supported_periods.append(period)
            
            # Check which breakdowns work (individual tests + both tests)
            for test_key, test_result in result["test_results"].items():
                if (test_key.startswith("breakdown_") or test_key.startswith("both_")) and test_result["success"]:
                    # Extract breakdown from the actual parameters used in the test
                    params = test_result.get("params", {})
                    breakdown = params.get("breakdown")
                    if breakdown and breakdown not in supported_breakdowns:
                        supported_breakdowns.append(breakdown)
            
            # Check which metric types work (individual tests + both tests)
            for test_key, test_result in result["test_results"].items():
                if (test_key.startswith("metric_type_") or test_key.startswith("both_")) and test_result["success"]:
                    # Extract metric_type from the actual parameters used in the test
                    params = test_result.get("params", {})
                    metric_type = params.get("metric_type")
                    if metric_type and metric_type not in supported_metric_types:
                        supported_metric_types.append(metric_type)
            
            # Check which timeframes work (individual tests + combination tests)
            for test_key, test_result in result["test_results"].items():
                if (test_key.startswith("timeframe_") or test_key.startswith("breakdown_timeframe_") or 
                    test_key.startswith("metric_type_timeframe_") or test_key.startswith("comprehensive_")) and test_result["success"]:
                    # Extract timeframe from the actual parameters used in the test
                    params = test_result.get("params", {})
                    timeframe = params.get("timeframe")
                    if timeframe and timeframe not in supported_timeframes:
                        supported_timeframes.append(timeframe)
            
            # Check if metric supports both breakdown and metric_type simultaneously
            for test_key, test_result in result["test_results"].items():
                if test_key.startswith("both_") and test_result["success"]:
                    supports_both_simultaneously = True
                    break
            
            # Check if metric supports timeframe with other parameters simultaneously
            for test_key, test_result in result["test_results"].items():
                if (test_key.startswith("breakdown_timeframe_") or test_key.startswith("metric_type_timeframe_") or 
                    test_key.startswith("comprehensive_")) and test_result["success"]:
                    supports_timeframe_simultaneously = True
                    break
            
            # Count how many parameter types this metric supports
            param_count = 0
            if supported_breakdowns:
                param_count += 1
            if supported_metric_types:
                param_count += 1
            if supported_timeframes:
                param_count += 1
            
            # Only include metrics that support multiple parameters (MORE parameters logic)
            if param_count >= 1:  # Changed from 0 to 1 to include metrics with at least one additional parameter
                report_lines.append(f"Metric: {metric}")
                
                # Determine the output format based on what's supported
                if not supported_breakdowns and not supported_metric_types and not supported_timeframes:
                    # Only supports period
                    report_lines.append(f"  period -> {supported_periods}")
                elif not supported_metric_types and not supported_timeframes:
                    # Only supports period + breakdown
                    report_lines.append(f"  period {supported_periods} + breakdown {supported_breakdowns}")
                elif not supported_breakdowns and not supported_timeframes:
                    # Only supports period + metric_type
                    report_lines.append(f"  period {supported_periods} + metric_type {supported_metric_types}")
                elif not supported_metric_types and not supported_breakdowns:
                    # Only supports period + timeframe
                    report_lines.append(f"  period {supported_periods} + timeframe {supported_timeframes}")
                elif not supported_timeframes:
                    # Supports both metric_type and breakdown but not timeframe
                    if supports_both_simultaneously:
                        report_lines.append(f"  period {supported_periods} + metric_type {supported_metric_types} + breakdown {supported_breakdowns}")
                    else:
                        report_lines.append(f"  period {supported_periods} + metric_type {supported_metric_types}")
                        report_lines.append(f"  period {supported_periods} + breakdown {supported_breakdowns}")
                elif not supported_breakdowns:
                    # Supports metric_type and timeframe but not breakdown
                    if supports_timeframe_simultaneously:
                        report_lines.append(f"  period {supported_periods} + metric_type {supported_metric_types} + timeframe {supported_timeframes}")
                    else:
                        report_lines.append(f"  period {supported_periods} + metric_type {supported_metric_types}")
                        report_lines.append(f"  period {supported_periods} + timeframe {supported_timeframes}")
                elif not supported_metric_types:
                    # Supports breakdown and timeframe but not metric_type
                    if supports_timeframe_simultaneously:
                        report_lines.append(f"  period {supported_periods} + breakdown {supported_breakdowns} + timeframe {supported_timeframes}")
                    else:
                        report_lines.append(f"  period {supported_periods} + breakdown {supported_breakdowns}")
                        report_lines.append(f"  period {supported_periods} + timeframe {supported_timeframes}")
                else:
                    # Supports all three parameter types
                    if supports_timeframe_simultaneously and supports_both_simultaneously:
                        report_lines.append(f"  period {supported_periods} + metric_type {supported_metric_types} + breakdown {supported_breakdowns} + timeframe {supported_timeframes}")
                    elif supports_timeframe_simultaneously:
                        report_lines.append(f"  period {supported_periods} + metric_type {supported_metric_types} + timeframe {supported_timeframes}")
                        report_lines.append(f"  period {supported_periods} + breakdown {supported_breakdowns} + timeframe {supported_timeframes}")
                    elif supports_both_simultaneously:
                        report_lines.append(f"  period {supported_periods} + metric_type {supported_metric_types} + breakdown {supported_breakdowns}")
                        report_lines.append(f"  period {supported_periods} + timeframe {supported_timeframes}")
                    else:
                        report_lines.append(f"  period {supported_periods} + metric_type {supported_metric_types}")
                        report_lines.append(f"  period {supported_periods} + breakdown {supported_breakdowns}")
                        report_lines.append(f"  period {supported_periods} + timeframe {supported_timeframes}")
                
                report_lines.append("")
    
    return "\n".join(report_lines)


def save_results_to_file(results: Dict[str, Any], filename: str = "metric_compatibility_results.json"):
    """
    Save test results to a JSON file.
    
    Args:
        results: Test results dictionary
        filename: Output filename
    """
    try:
        with open(filename, 'w') as f:
            json.dump(results, f, indent=2)
        logger.info(f"Results saved to {filename}")
    except Exception as e:
        logger.error(f"Failed to save results: {str(e)}")


def save_final_list_to_file(results: Dict[str, Any], filename: str = "metric_compatibility_final_list.txt"):
    """
    Save the final list to a text file.
    
    Args:
        results: Test results dictionary
        filename: Output filename
    """
    try:
        final_list = generate_final_list(results)
        with open(filename, 'w') as f:
            f.write(final_list)
        logger.info(f"Final list saved to {filename}")
    except Exception as e:
        logger.error(f"Failed to save final list: {str(e)}")


async def run_compatibility_test(access_token: str) -> Dict[str, Any]:
    """
    Run the compatibility test programmatically.
    
    Args:
        access_token: Instagram access token
        
    Returns:
        Dictionary with test results and generated reports
    """
    print("Starting Instagram metric compatibility tests...")
    print("This may take several minutes depending on the number of metrics...")
    
    results = await test_metric_compatibility(access_token)
    
    if "error" in results:
        print(f"Error: {results['error']}")
        return results
    
    # Generate reports
    summary = generate_summary_report(results)
    final_list = generate_final_list(results)
    
    # Save to files
    save_results_to_file(results)
    save_final_list_to_file(results)
    
    return {
        "results": results,
        "summary": summary,
        "final_list": final_list
    }


async def main():
    """
    Main function to run the compatibility tests.
    """
    # You'll need to provide an access token here
    access_token = input("Please enter your Instagram access token: ").strip()
    
    if not access_token:
        print("No access token provided. Exiting.")
        return
    
    result = await run_compatibility_test(access_token)
    
    if "error" not in result:
        print("\n" + result["final_list"])
        print(f"\nDetailed results saved to metric_compatibility_results.json")
        print(f"Final list saved to metric_compatibility_final_list.txt")


if __name__ == "__main__":
    asyncio.run(main()) 