#!/bin/bash

# Test endpoint
API_URL="http://localhost:8000/api/v1/health"
# Number of requests to send (more than your rate limit)
NUM_REQUESTS=120
# User ID to test with
USER_ID="test_user_1"

echo "Testing rate limiter with $NUM_REQUESTS requests for user $USER_ID"
echo "--------------------------------------------"

for (( i=1; i<=$NUM_REQUESTS; i++ ))
do
   echo "Request $i:"
   curl -s -i -X GET "$API_URL" \
        -H "Content-Type: application/json" \
        -H "user_id: $USER_ID" | grep -E "HTTP|X-RateLimit|error"
   echo ""
   # Small delay to see output clearly
   sleep 0.1
done
