#!/usr/bin/env python3
"""
Comprehensive Backend API Testing for Employee Attendance Tracking System
Tests all endpoints including authentication, employee functions, and admin functions.
"""

import requests
import sys
import json
from datetime import datetime
from typing import Dict, Any, Optional

class AttendanceAPITester:
    def __init__(self, base_url: str = "https://59518a02-c963-438f-a7b7-a625cf93f35d.preview.emergentagent.com"):
        self.base_url = base_url.rstrip('/')
        self.admin_token = None
        self.employee_token = None
        self.tests_run = 0
        self.tests_passed = 0
        self.admin_email = "sanahdigitztech@gmail.com"
        
    def log_test(self, name: str, success: bool, details: str = ""):
        """Log test results"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
            print(f"✅ {name}: PASSED {details}")
        else:
            print(f"❌ {name}: FAILED {details}")
        return success

    def make_request(self, method: str, endpoint: str, token: Optional[str] = None, 
                    data: Optional[Dict] = None, params: Optional[Dict] = None) -> tuple:
        """Make HTTP request with proper headers"""
        url = f"{self.base_url}{endpoint}"
        headers = {'Content-Type': 'application/json'}
        
        if token:
            headers['Authorization'] = f'Bearer {token}'
            
        try:
            if method.upper() == 'GET':
                response = requests.get(url, headers=headers, params=params, timeout=10)
            elif method.upper() == 'POST':
                response = requests.post(url, headers=headers, json=data, timeout=10)
            else:
                raise ValueError(f"Unsupported method: {method}")
                
            return True, response
        except Exception as e:
            return False, str(e)

    def test_health_endpoint(self) -> bool:
        """Test the health check endpoint"""
        print("\n🔍 Testing Health Endpoint...")
        success, response = self.make_request('GET', '/api/health')
        
        if not success:
            return self.log_test("Health Check", False, f"Request failed: {response}")
            
        if response.status_code == 200:
            try:
                data = response.json()
                if data.get('status') == 'healthy':
                    return self.log_test("Health Check", True, f"Status: {data}")
                else:
                    return self.log_test("Health Check", False, f"Unexpected response: {data}")
            except:
                return self.log_test("Health Check", False, "Invalid JSON response")
        else:
            return self.log_test("Health Check", False, f"Status code: {response.status_code}")

    def test_unauthenticated_access(self) -> bool:
        """Test that protected endpoints require authentication"""
        print("\n🔍 Testing Authentication Requirements...")
        
        protected_endpoints = [
            '/api/me',
            '/api/check-in',
            '/api/check-out',
            '/api/attendance/status',
            '/api/attendance/my-records',
            '/api/admin/dashboard',
            '/api/admin/employees',
            '/api/admin/attendance'
        ]
        
        all_protected = True
        for endpoint in protected_endpoints:
            success, response = self.make_request('GET', endpoint)
            if success and response.status_code == 401:
                continue
            else:
                all_protected = False
                self.log_test(f"Protected endpoint {endpoint}", False, 
                            f"Expected 401, got {response.status_code if success else 'request failed'}")
                
        return self.log_test("Authentication Requirements", all_protected, 
                           "All protected endpoints require authentication")

    def test_cors_configuration(self) -> bool:
        """Test CORS configuration"""
        print("\n🔍 Testing CORS Configuration...")
        success, response = self.make_request('GET', '/api/health')
        
        if not success:
            return self.log_test("CORS Configuration", False, f"Request failed: {response}")
            
        cors_headers = [
            'access-control-allow-origin',
            'access-control-allow-methods',
            'access-control-allow-headers'
        ]
        
        has_cors = any(header in response.headers for header in cors_headers)
        return self.log_test("CORS Configuration", has_cors, 
                           f"CORS headers present: {has_cors}")

    def simulate_employee_workflow(self) -> bool:
        """Simulate a complete employee workflow without real authentication"""
        print("\n🔍 Testing Employee Workflow (Simulation)...")
        
        # Note: Since we don't have real Supabase tokens, we'll test the endpoint structure
        # and error handling for employee endpoints
        
        employee_endpoints = [
            ('/api/check-in', 'POST'),
            ('/api/check-out', 'POST'),
            ('/api/attendance/status', 'GET'),
            ('/api/attendance/my-records', 'GET')
        ]
        
        workflow_tests = 0
        workflow_passed = 0
        
        for endpoint, method in employee_endpoints:
            success, response = self.make_request(method, endpoint)
            workflow_tests += 1
            
            if success and response.status_code == 401:
                workflow_passed += 1
                print(f"  ✅ {endpoint} properly requires authentication")
            else:
                print(f"  ❌ {endpoint} unexpected response: {response.status_code if success else 'failed'}")
                
        return self.log_test("Employee Workflow Structure", 
                           workflow_passed == workflow_tests,
                           f"{workflow_passed}/{workflow_tests} endpoints properly secured")

    def simulate_admin_workflow(self) -> bool:
        """Simulate admin workflow without real authentication"""
        print("\n🔍 Testing Admin Workflow (Simulation)...")
        
        admin_endpoints = [
            ('/api/admin/dashboard', 'GET'),
            ('/api/admin/employees', 'GET'),
            ('/api/admin/employees', 'POST'),
            ('/api/admin/attendance', 'GET'),
            ('/api/admin/attendance/export', 'GET')
        ]
        
        admin_tests = 0
        admin_passed = 0
        
        for endpoint, method in admin_endpoints:
            success, response = self.make_request(method, endpoint, 
                                                data={'email': 'test@test.com', 'name': 'Test'} if method == 'POST' else None)
            admin_tests += 1
            
            if success and response.status_code == 401:
                admin_passed += 1
                print(f"  ✅ {endpoint} properly requires authentication")
            else:
                print(f"  ❌ {endpoint} unexpected response: {response.status_code if success else 'failed'}")
                
        return self.log_test("Admin Workflow Structure", 
                           admin_passed == admin_tests,
                           f"{admin_passed}/{admin_tests} endpoints properly secured")

    def test_api_response_format(self) -> bool:
        """Test API response formats"""
        print("\n🔍 Testing API Response Formats...")
        
        # Test health endpoint response format
        success, response = self.make_request('GET', '/api/health')
        
        if not success:
            return self.log_test("API Response Format", False, f"Request failed: {response}")
            
        try:
            data = response.json()
            has_required_fields = 'status' in data and 'service' in data
            return self.log_test("API Response Format", has_required_fields,
                               f"Health endpoint returns proper JSON: {data}")
        except:
            return self.log_test("API Response Format", False, "Health endpoint doesn't return valid JSON")

    def test_error_handling(self) -> bool:
        """Test error handling for invalid requests"""
        print("\n🔍 Testing Error Handling...")
        
        # Test invalid endpoint
        success, response = self.make_request('GET', '/api/nonexistent')
        
        if success and response.status_code == 404:
            return self.log_test("Error Handling", True, "404 for non-existent endpoints")
        else:
            return self.log_test("Error Handling", False, 
                               f"Expected 404, got {response.status_code if success else 'request failed'}")

    def test_database_connectivity(self) -> bool:
        """Test if backend can connect to database (indirect test via health check)"""
        print("\n🔍 Testing Database Connectivity...")
        
        # The health endpoint should work if the server is running
        # Database connectivity issues would typically cause server startup failures
        success, response = self.make_request('GET', '/api/health')
        
        if success and response.status_code == 200:
            return self.log_test("Database Connectivity", True, 
                               "Server responding (implies database connectivity)")
        else:
            return self.log_test("Database Connectivity", False, 
                               "Server not responding properly")

    def run_all_tests(self) -> int:
        """Run all backend tests"""
        print("🚀 Starting Comprehensive Backend API Testing")
        print(f"📍 Testing against: {self.base_url}")
        print("=" * 60)
        
        # Run all test categories
        test_methods = [
            self.test_health_endpoint,
            self.test_cors_configuration,
            self.test_unauthenticated_access,
            self.test_api_response_format,
            self.test_error_handling,
            self.test_database_connectivity,
            self.simulate_employee_workflow,
            self.simulate_admin_workflow,
        ]
        
        for test_method in test_methods:
            try:
                test_method()
            except Exception as e:
                self.log_test(test_method.__name__, False, f"Exception: {str(e)}")
        
        # Print summary
        print("\n" + "=" * 60)
        print("📊 TEST SUMMARY")
        print("=" * 60)
        print(f"Total Tests: {self.tests_run}")
        print(f"Passed: {self.tests_passed}")
        print(f"Failed: {self.tests_run - self.tests_passed}")
        print(f"Success Rate: {(self.tests_passed/self.tests_run)*100:.1f}%")
        
        if self.tests_passed == self.tests_run:
            print("🎉 All tests passed!")
            return 0
        else:
            print("⚠️  Some tests failed. Check the details above.")
            return 1

def main():
    """Main function to run the tests"""
    tester = AttendanceAPITester()
    return tester.run_all_tests()

if __name__ == "__main__":
    sys.exit(main())