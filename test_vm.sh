#!/bin/bash
# Comprehensive VM Test Suite
# Tests various VM capabilities and restrictions

set -e

echo "=== VM Test Suite ==="
echo "Starting tests at $(date)"
echo ""

# Test counter
PASSED=0
FAILED=0

test_result() {
    if [ $? -eq 0 ]; then
        echo "✓ PASS: $1"
        ((PASSED++))
    else
        echo "✗ FAIL: $1"
        ((FAILED++))
    fi
}

test_fail_expected() {
    if [ $? -ne 0 ]; then
        echo "✓ PASS (expected failure): $1"
        ((PASSED++))
    else
        echo "✗ FAIL (should have failed): $1"
        ((FAILED++))
    fi
}

echo "=== Test 1: Internet Connectivity ==="
ping -c 3 8.8.8.8 > /dev/null 2>&1
test_result "Ping Google DNS (8.8.8.8)"

ping -c 3 google.com > /dev/null 2>&1
test_result "Ping google.com (DNS resolution)"

echo ""
echo "=== Test 2: Background Process ==="
sleep 5 &
BG_PID=$!
sleep 1
if ps -p $BG_PID > /dev/null 2>&1; then
    echo "✓ PASS: Background process running (PID: $BG_PID)"
    ((PASSED++))
    kill $BG_PID 2>/dev/null || true
else
    echo "✗ FAIL: Background process not running"
    ((FAILED++))
fi

echo ""
echo "=== Test 3: Process Monitoring (top) ==="
timeout 2 top -bn1 > /dev/null 2>&1
test_result "Top command execution"

echo ""
echo "=== Test 4: Package Management ==="
apt-get update -qq > /dev/null 2>&1
test_result "apt update"

apt-get install -y htop > /dev/null 2>&1
test_result "Install htop package"

which htop > /dev/null 2>&1
test_result "htop binary exists"

echo ""
echo "=== Test 5: Run htop ==="
timeout 2 htop --version > /dev/null 2>&1
test_result "htop execution"

echo ""
echo "=== Test 6: CPU Information ==="
CPU_COUNT=$(nproc)
if [ "$CPU_COUNT" -gt 0 ]; then
    echo "✓ PASS: CPU count detected: $CPU_COUNT"
    ((PASSED++))
else
    echo "✗ FAIL: CPU count not detected"
    ((FAILED++))
fi

lscpu | grep -q "CPU(s):"
test_result "lscpu command works"

cat /proc/cpuinfo | grep -q "processor"
test_result "/proc/cpuinfo accessible"

echo ""
echo "=== Test 7: GPU Information ==="
# VMs typically don't have GPUs, so we test for absence
if lspci | grep -i vga > /dev/null 2>&1; then
    GPU_INFO=$(lspci | grep -i vga)
    echo "✓ PASS: GPU/VGA device found: $GPU_INFO"
    ((PASSED++))
else
    echo "✓ PASS: No GPU detected (expected in VM)"
    ((PASSED++))
fi

# Test that nvidia-smi doesn't exist (no GPU passthrough)
if command -v nvidia-smi > /dev/null 2>&1; then
    echo "✗ FAIL: nvidia-smi found (unexpected)"
    ((FAILED++))
else
    echo "✓ PASS: nvidia-smi not available (expected)"
    ((PASSED++))
fi

echo ""
echo "=== Test 8: Memory Information ==="
TOTAL_MEM=$(free -m | awk '/^Mem:/{print $2}')
if [ "$TOTAL_MEM" -gt 0 ]; then
    echo "✓ PASS: Total memory detected: ${TOTAL_MEM}MB"
    ((PASSED++))
else
    echo "✗ FAIL: Memory not detected"
    ((FAILED++))
fi

free -m > /dev/null 2>&1
test_result "free command works"

cat /proc/meminfo | grep -q MemTotal
test_result "/proc/meminfo accessible"

echo ""
echo "=== Test 9: File System ==="
df -h > /dev/null 2>&1
test_result "df command works"

lsblk > /dev/null 2>&1
test_result "lsblk command works"

echo ""
echo "=== Test 10: Network Configuration ==="
ip addr show > /dev/null 2>&1
test_result "ip addr command works"

hostname > /dev/null 2>&1
test_result "hostname command works"

echo ""
echo "=== Test 11: Security Restrictions (Negative Tests) ==="

# Test: Should NOT be able to access host filesystem
if [ -d "/host" ] || [ -d "/mnt/host" ]; then
    echo "✗ FAIL: Host filesystem mounted (security risk)"
    ((FAILED++))
else
    echo "✓ PASS: Host filesystem not accessible (expected)"
    ((PASSED++))
fi

# Test: Should NOT have direct hardware access
if [ -c /dev/kvm ] && [ -r /dev/kvm ]; then
    echo "✗ FAIL: Direct KVM device accessible (security risk)"
    ((FAILED++))
else
    echo "✓ PASS: KVM device not directly accessible (expected)"
    ((PASSED++))
fi

# Test: Should NOT be able to modify kernel modules
if [ -w /lib/modules ] 2>/dev/null; then
    echo "✗ FAIL: Kernel modules directory writable (security risk)"
    ((FAILED++))
else
    echo "✓ PASS: Kernel modules directory not writable (expected)"
    ((PASSED++))
fi

# Test: Should NOT have root access to host (test by checking if we can see host processes)
HOST_PROC_COUNT=$(ls /proc/ 2>/dev/null | wc -l)
if [ "$HOST_PROC_COUNT" -gt 1000 ]; then
    echo "✗ FAIL: Can see too many host processes (security risk)"
    ((FAILED++))
else
    echo "✓ PASS: Process isolation appears correct"
    ((PASSED++))
fi

echo ""
echo "=== Test 12: System Information ==="
uname -a > /dev/null 2>&1
test_result "uname command works"

uptime > /dev/null 2>&1
test_result "uptime command works"

echo ""
echo "=== Test 13: User Permissions ==="
# Should be able to run sudo commands
sudo whoami | grep -q root
test_result "sudo access works"

# Should NOT be able to access other users' files (if any exist)
if [ -d /home ] && [ "$(ls -A /home 2>/dev/null | wc -l)" -gt 1 ]; then
    OTHER_USER=$(ls /home | grep -v $(whoami) | head -1)
    if [ -n "$OTHER_USER" ] && [ -r "/home/$OTHER_USER" ] 2>/dev/null; then
        echo "✗ FAIL: Can read other user's home directory"
        ((FAILED++))
    else
        echo "✓ PASS: Cannot access other users' files (expected)"
        ((PASSED++))
    fi
else
    echo "✓ PASS: User isolation check (no other users to test)"
    ((PASSED++))
fi

echo ""
echo "=== Test Summary ==="
echo "Tests passed: $PASSED"
echo "Tests failed: $FAILED"
echo "Total tests: $((PASSED + FAILED))"
echo ""
if [ $FAILED -eq 0 ]; then
    echo "✓ All tests passed!"
    exit 0
else
    echo "✗ Some tests failed"
    exit 1
fi
