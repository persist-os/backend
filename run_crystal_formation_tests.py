#!/usr/bin/env python3
"""
Crystal Formation System Test Runner

This script runs the comprehensive test suite for the Crystal Formation System
with maximum verbosity and detailed reporting.

Usage:
    python run_crystal_formation_tests.py [--component] [--performance] [--error-handling] [--all]
"""

import sys
import os
import subprocess
import argparse
import time
from pathlib import Path

def print_header(title, char="=", width=100):
    """Print a formatted header"""
    print("\n" + char * width)
    print(f"{title:^{width}}")
    print(char * width)

def print_section(title, char="-", width=80):
    """Print a formatted section header"""
    print(f"\n{char * width}")
    print(f"{title}")
    print(f"{char * width}")

def run_test_file(test_file, description):
    """Run a specific test file with verbose output"""
    print_section(f"🧪 RUNNING: {description}")
    
    # Change to the backend directory
    backend_dir = Path(__file__).parent
    os.chdir(backend_dir)
    
    # Construct pytest command with maximum verbosity
    cmd = [
        sys.executable, "-m", "pytest",
        test_file,
        "-v",                    # Verbose output
        "-s",                    # Don't capture stdout (show print statements)
        "--tb=long",             # Long traceback format
        "--capture=no",          # Don't capture output
        "--color=yes",           # Colored output
        "--durations=10",        # Show 10 slowest tests
        "--disable-warnings",    # Disable warnings for cleaner output
    ]
    
    print(f"📋 Command: {' '.join(cmd)}")
    print(f"📁 Working directory: {backend_dir}")
    print(f"🚀 Starting test execution...\n")
    
    start_time = time.time()
    
    try:
        result = subprocess.run(cmd, capture_output=False, text=True)
        end_time = time.time()
        duration = end_time - start_time
        
        if result.returncode == 0:
            print(f"\n✅ {description} PASSED (Duration: {duration:.2f}s)")
            return True, duration
        else:
            print(f"\n❌ {description} FAILED (Duration: {duration:.2f}s)")
            print(f"   Exit code: {result.returncode}")
            return False, duration
            
    except Exception as e:
        end_time = time.time()
        duration = end_time - start_time
        print(f"\n💥 {description} CRASHED (Duration: {duration:.2f}s)")
        print(f"   Error: {e}")
        return False, duration

def run_component_tests():
    """Run component and unit tests"""
    return run_test_file(
        "tests/test_crystal_formation_comprehensive.py",
        "Component & Integration Tests"
    )

def run_performance_tests():
    """Run performance and cost optimization tests"""
    return run_test_file(
        "tests/test_crystal_formation_performance.py", 
        "Performance & Cost Optimization Tests"
    )

def run_error_handling_tests():
    """Run error handling and resilience tests"""
    return run_test_file(
        "tests/test_crystal_formation_error_handling.py",
        "Error Handling & Resilience Tests"
    )

def run_system_validation():
    """Run the comprehensive system validation test"""
    return run_test_file(
        "tests/test_crystal_formation_comprehensive.py::TestSuiteRunner::test_complete_system_validation",
        "Comprehensive System Validation"
    )

def main():
    """Main test runner function"""
    parser = argparse.ArgumentParser(description="Crystal Formation System Test Runner")
    parser.add_argument("--component", action="store_true", help="Run component tests only")
    parser.add_argument("--performance", action="store_true", help="Run performance tests only")
    parser.add_argument("--error-handling", action="store_true", help="Run error handling tests only")
    parser.add_argument("--validation", action="store_true", help="Run system validation only")
    parser.add_argument("--all", action="store_true", help="Run all tests (default)")
    
    args = parser.parse_args()
    
    # If no specific test type is selected, run all
    if not any([args.component, args.performance, args.error_handling, args.validation]):
        args.all = True
    
    print_header("🔮 CRYSTAL FORMATION SYSTEM - COMPREHENSIVE TEST SUITE")
    print("📋 Validating all claims from CRYSTAL_FORMATION_SYSTEM_REPORT.md")
    print("🧪 Running tests with maximum verbosity and detailed reporting")
    print("📊 Test Categories: Component, Performance, Error Handling, System Validation")
    
    test_results = []
    total_start_time = time.time()
    
    # Run selected test categories
    if args.all or args.component:
        success, duration = run_component_tests()
        test_results.append(("Component Tests", success, duration))
    
    if args.all or args.performance:
        success, duration = run_performance_tests()
        test_results.append(("Performance Tests", success, duration))
    
    if args.all or args.error_handling:
        success, duration = run_error_handling_tests()
        test_results.append(("Error Handling Tests", success, duration))
    
    if args.all or args.validation:
        success, duration = run_system_validation()
        test_results.append(("System Validation", success, duration))
    
    total_end_time = time.time()
    total_duration = total_end_time - total_start_time
    
    # Print comprehensive summary
    print_header("🎯 CRYSTAL FORMATION SYSTEM TEST RESULTS SUMMARY")
    
    print(f"\n📊 TEST EXECUTION SUMMARY:")
    print(f"   🕐 Total execution time: {total_duration:.2f} seconds")
    print(f"   🧪 Test categories run: {len(test_results)}")
    
    all_passed = True
    for test_name, success, duration in test_results:
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"   {status} {test_name:<30} ({duration:.2f}s)")
        if not success:
            all_passed = False
    
    print(f"\n🔮 OVERALL SYSTEM STATUS:")
    if all_passed:
        print(f"   ✅ ALL TESTS PASSED")
        print(f"   🚀 Crystal Formation System is FULLY OPERATIONAL")
        print(f"   📋 All claims from CRYSTAL_FORMATION_SYSTEM_REPORT.md validated")
        print(f"   💎 System ready for production deployment")
        exit_code = 0
    else:
        failed_tests = [name for name, success, _ in test_results if not success]
        print(f"   ❌ SOME TESTS FAILED")
        print(f"   ⚠️  Failed categories: {', '.join(failed_tests)}")
        print(f"   🔧 System requires attention before production use")
        print(f"   📋 Review test output above for specific issues")
        exit_code = 1
    
    print_header("🔮 CRYSTAL FORMATION SYSTEM TESTING COMPLETE")
    
    return exit_code

if __name__ == "__main__":
    sys.exit(main())
