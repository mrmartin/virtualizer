#!/bin/bash

# Configuration
API_URL="https://martintech.co.uk/vm-api"
API_KEY="kk1nqhHdxHyIav-Hx5iL0RZCu0nclR2NBM8s9BSkVt4"

# Step 1: Create a new VM
echo "Creating VM..."
VM_RESPONSE=$(curl -s -X POST -H "X-API-Key: $API_KEY" "$API_URL/create")
VM_ID=$(echo $VM_RESPONSE | grep -o '"vm_id":"[^"]*"' | cut -d'"' -f4)
echo "Created VM: $VM_ID"

# Step 2: Start the VM
echo "Starting VM..."
curl -s -X POST -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
  -d "{\"vm_id\":\"$VM_ID\"}" "$API_URL/start" > /dev/null

# Step 3: Wait for VM to be ready (give it time to boot)
echo "Waiting for VM to boot..."
sleep 15

# Step 4: Create a file with the current date
echo "Creating file with date..."
# Change /tmp/ to /home/ubuntu/
DATE_CMD="echo \$(date) > /home/ubuntu/persistence_test.txt"
curl -s -X POST -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
  -d "{\"vm_id\":\"$VM_ID\",\"command\":\"$DATE_CMD\"}" "$API_URL/runcommand" > /dev/null

# Step 5: Read the file to verify it was created
echo "Reading file contents..."
# Change /tmp/ to /home/ubuntu/
READ_RESPONSE=$(curl -s -X POST -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
  -d "{\"vm_id\":\"$VM_ID\",\"command\":\"cat /home/ubuntu/persistence_test.txt\"}" "$API_URL/runcommand")
FIRST_DATE=$(echo $READ_RESPONSE | grep -o '"stdout":"[^"]*"' | cut -d'"' -f4)
echo "First date written: $FIRST_DATE"

# Step 6: Stop the VM
echo "Stopping VM..."
curl -s -X POST -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
  -d "{\"vm_id\":\"$VM_ID\"}" "$API_URL/stop" > /dev/null
sleep 5

# Step 7: Restart the VM
echo "Restarting VM..."
curl -s -X POST -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
  -d "{\"vm_id\":\"$VM_ID\"}" "$API_URL/start" > /dev/null
sleep 15

# Step 8: Read the file again to demonstrate persistence
echo "Reading file again after restart..."
# Change /tmp/ to /home/ubuntu/
READ_RESPONSE2=$(curl -s -X POST -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
  -d "{\"vm_id\":\"$VM_ID\",\"command\":\"cat /home/ubuntu/persistence_test.txt\"}" "$API_URL/runcommand")
SECOND_DATE=$(echo $READ_RESPONSE2 | grep -o '"stdout":"[^"]*"' | cut -d'"' -f4)
echo "Date after restart: $SECOND_DATE"

# Step 9: Verify persistence
if [ "$FIRST_DATE" = "$SECOND_DATE" ]; then
  echo "✓ SUCCESS: File persisted across VM restart!"
else
  echo "✗ FAILED: File contents changed or file was lost"
fi

echo "Done! VM ID: $VM_ID"
