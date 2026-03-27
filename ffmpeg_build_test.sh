#!/bin/bash

# Configuration
API_URL="https://martintech.co.uk/vm-api"
API_KEY="kk1nqhHdxHyIav-Hx5iL0RZCu0nclR2NBM8s9BSkVt4"

# Step 1: Create and Start VM
echo "Creating VM..."
VM_RESPONSE=$(curl -s -X POST -H "X-API-Key: $API_KEY" "$API_URL/create")
VM_ID=$(echo $VM_RESPONSE | grep -o '"vm_id":"[^"]*"' | cut -d'"' -f4)
echo "Created VM: $VM_ID"

echo "Starting VM..."
curl -s -X POST -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
  -d "{\"vm_id\":\"$VM_ID\"}" "$API_URL/start" > /dev/null

echo "Waiting 15s for VM to boot..."
sleep 15

# Step 2: Dispatch the build command in the background
# We gather dependencies, do a shallow clone to save time, compile, and write "DONE" to status.txt
echo "Dispatching FFmpeg build job to VM..."
BUILD_CMD="nohup bash -c 'export DEBIAN_FRONTEND=noninteractive && sudo apt-get update -y && sudo apt-get install -y git build-essential yasm pkg-config && git clone --depth 1 https://github.com/FFmpeg/FFmpeg.git /home/ubuntu/ffmpeg && cd /home/ubuntu/ffmpeg && ./configure && make -j\$(nproc) && echo DONE > /home/ubuntu/status.txt' > /home/ubuntu/build.log 2>&1 &"

curl -s -X POST -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
  -d "{\"vm_id\":\"$VM_ID\",\"command\":\"$BUILD_CMD\"}" "$API_URL/runcommand" > /dev/null

# Step 3: Iteratively poll log file for progress
echo "Monitoring build progress..."
while true; do
  # Tail the last line of the build log. 
  # Note: We use sed to strip any double quotes (\x22) from the log output so we don't break the local grep JSON parsing.
  TAIL_RESP=$(curl -s -X POST -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
    -d "{\"vm_id\":\"$VM_ID\",\"command\":\"tail -n 1 /home/ubuntu/build.log 2>/dev/null | sed 's/\\\\x22//g'\"}" "$API_URL/runcommand")
  
  LOG_LINE=$(echo "$TAIL_RESP" | grep -o '"stdout":"[^"]*"' | cut -d'"' -f4 | sed 's/\\n//g')
  
  if [ -n "$LOG_LINE" ]; then
    echo "Progress: $LOG_LINE"
  fi

  # Check if the status file contains DONE
  STATUS_RESP=$(curl -s -X POST -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
    -d "{\"vm_id\":\"$VM_ID\",\"command\":\"cat /home/ubuntu/status.txt 2>/dev/null\"}" "$API_URL/runcommand")
  
  if echo "$STATUS_RESP" | grep -q "DONE"; then
    echo "✓ SUCCESS: FFmpeg build complete!"
    break
  fi

  # Wait a few seconds before hitting the API again
  sleep 5
done

# Step 4: Run FFmpeg version check
echo "Checking FFmpeg version..."
VERSION_RESP=$(curl -s -X POST -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
  -d "{\"vm_id\":\"$VM_ID\",\"command\":\"/home/ubuntu/ffmpeg/ffmpeg -version | head -n 1\"}" "$API_URL/runcommand")

FFMPEG_VER=$(echo "$VERSION_RESP" | grep -o '"stdout":"[^"]*"' | cut -d'"' -f4 | sed 's/\\n//g')
echo "Installed Version: $FFMPEG_VER"

echo "Done! VM ID: $VM_ID"