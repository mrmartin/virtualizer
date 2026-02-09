#!/usr/bin/env python3
"""
Comprehensive VM Test Suite Runner
Tests various VM capabilities and restrictions via the API
"""
import requests
import time
import json
import sys
from pathlib import Path

API_BASE = "http://127.0.0.1:8080"

def load_api_key():
    """Load an API key from the keys file"""
    keys_file = Path("config/api_keys.json")
    if not keys_file.exists():
        print("Error: API keys file not found. Please start the server first to generate keys.")
        sys.exit(1)
    
    with open(keys_file, 'r') as f:
        data = json.load(f)
        keys = data.get('keys', [])
        if not keys:
            print("Error: No API keys found in keys file.")
            sys.exit(1)
        # Return the first key
        return keys[0]['key']

class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    END = '\033[0m'

def print_test(name):
    print(f"\n{Colors.BLUE}=== {name} ==={Colors.END}")

def test_pass(message):
    print(f"{Colors.GREEN}✓ PASS:{Colors.END} {message}")
    return True

def test_fail(message):
    print(f"{Colors.RED}✗ FAIL:{Colors.END} {message}")
    return False

def test_expected_fail(message):
    print(f"{Colors.GREEN}✓ PASS (expected failure):{Colors.END} {message}")
    return True

def test_unexpected_pass(message):
    print(f"{Colors.RED}✗ FAIL (should have failed):{Colors.END} {message}")
    return False

def run_command(vm_id, command, description, api_key):
    """Run a command in the VM and return the result"""
    try:
        response = requests.post(
            f"{API_BASE}/runcommand",
            json={"vm_id": vm_id, "command": command},
            headers={"X-API-Key": api_key},
            timeout=120
        )
        if response.status_code == 200:
            result = response.json()
            return result.get('exit_code') == 0, result.get('stdout', ''), result.get('stderr', '')
        else:
            return False, "", response.text
    except Exception as e:
        return False, "", str(e)

def wait_for_vm_ready(vm_id, api_key, max_wait=120):
    """Wait for VM to be ready (running and SSH accessible)"""
    print(f"Waiting for VM {vm_id} to be ready...")
    start_time = time.time()
    
    while time.time() - start_time < max_wait:
        # Check if VM is running
        response = requests.get(f"{API_BASE}/list", headers={"X-API-Key": api_key})
        if response.status_code == 200:
            vms = response.json().get('vms', [])
            for vm in vms:
                if vm['vm_id'] == vm_id:
                    if vm['state'] == 'running':
                        # Try a simple command to check SSH
                        success, _, _ = run_command(vm_id, "echo test", "SSH connectivity check", api_key)
                        if success:
                            print(f"VM {vm_id} is ready!")
                            return True
                    break
        time.sleep(5)
    
    return False

def main():
    print(f"{Colors.BLUE}{'='*60}")
    print("VM Test Suite")
    print(f"{'='*60}{Colors.END}")
    print(f"Starting tests at {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    
    # Load API key
    api_key = load_api_key()
    print(f"Using API key: {api_key[:20]}...{api_key[-10:]}\n")
    
    passed = 0
    failed = 0
    
    # Test 0: API Key Authentication
    print_test("Test 0: API Key Authentication")
    # Test without API key (should fail)
    response = requests.get(f"{API_BASE}/list")
    if response.status_code == 401:
        passed += 1 if test_pass("Request without API key rejected (401)") else 0
    else:
        failed += 1 if test_fail("Request without API key should be rejected") else 0
    
    # Test with invalid API key (should fail)
    response = requests.get(f"{API_BASE}/list", headers={"X-API-Key": "invalid_key"})
    if response.status_code == 401:
        passed += 1 if test_pass("Request with invalid API key rejected (401)") else 0
    else:
        failed += 1 if test_fail("Request with invalid API key should be rejected") else 0
    
    # Test with valid API key (should succeed)
    response = requests.get(f"{API_BASE}/list", headers={"X-API-Key": api_key})
    if response.status_code == 200:
        passed += 1 if test_pass("Request with valid API key accepted") else 0
    else:
        failed += 1 if test_fail("Request with valid API key should be accepted") else 0
    
    # Step 1: Create or get a VM
    print_test("Setup: Create/Get VM")
    response = requests.get(f"{API_BASE}/list", headers={"X-API-Key": api_key})
    if response.status_code == 200:
        vms = response.json().get('vms', [])
        if vms:
            vm_id = vms[0]['vm_id']
            print(f"Using existing VM: {vm_id}")
        else:
            print("Creating new VM...")
            response = requests.post(f"{API_BASE}/create", headers={"X-API-Key": api_key})
            if response.status_code == 201:
                vm_id = response.json()['vm_id']
                print(f"Created VM: {vm_id}")
            else:
                print(f"Failed to create VM: {response.text}")
                sys.exit(1)
    else:
        print(f"Failed to connect to API: {response.text}")
        sys.exit(1)
    
    # Step 2: Start VM if not running
    print_test("Setup: Start VM")
    response = requests.post(f"{API_BASE}/start", json={"vm_id": vm_id}, headers={"X-API-Key": api_key})
    if response.status_code == 200:
        print(f"VM {vm_id} started")
    else:
        print(f"Failed to start VM: {response.text}")
    
    # Wait for VM to be ready
    if not wait_for_vm_ready(vm_id, api_key):
        print(f"{Colors.RED}VM did not become ready in time{Colors.END}")
        sys.exit(1)
    
    # Test 1: Internet Connectivity
    print_test("Test 1: Internet Connectivity")
    success, stdout, stderr = run_command(vm_id, "ping -c 3 8.8.8.8", "Ping Google DNS")
    if success:
        passed += 1 if test_pass("Ping Google DNS (8.8.8.8)") else 0
    else:
        failed += 1 if test_fail("Ping Google DNS") else 0
    
    success, stdout, stderr = run_command(vm_id, "ping -c 3 google.com", "Ping google.com")
    if success:
        passed += 1 if test_pass("Ping google.com (DNS resolution)") else 0
    else:
        failed += 1 if test_fail("Ping google.com") else 0
    
    # Test 2: Background Process
    print_test("Test 2: Background Process")
    # Start a longer background process and check it's running
    success, stdout, stderr = run_command(vm_id, "nohup sleep 30 > /dev/null 2>&1 & echo $!", "Start background process")
    if success and stdout.strip().isdigit():
        pid = stdout.strip()
        time.sleep(2)  # Give it time to start
        success2, stdout2, _ = run_command(vm_id, f"ps -p {pid} | grep -v PID", "Check background process")
        if success2 and pid in stdout2:
            passed += 1 if test_pass(f"Background process running (PID: {pid})") else 0
            # Clean up
            run_command(vm_id, f"kill {pid} 2>/dev/null", "Cleanup background process")
        else:
            failed += 1 if test_fail("Background process not running") else 0
    else:
        failed += 1 if test_fail("Failed to start background process") else 0
    
    # Test 3: Process Monitoring
    print_test("Test 3: Process Monitoring")
    success, stdout, stderr = run_command(vm_id, "top -bn1 | head -5", "Top command")
    if success:
        passed += 1 if test_pass("Top command execution") else 0
    else:
        failed += 1 if test_fail("Top command failed") else 0
    
    # Test 4: Package Management
    print_test("Test 4: Package Management")
    success, stdout, stderr = run_command(vm_id, "apt-get update -qq", "apt update")
    if success:
        passed += 1 if test_pass("apt update") else 0
    else:
        failed += 1 if test_fail("apt update failed") else 0
    
    success, stdout, stderr = run_command(vm_id, "apt-get install -y htop", "Install htop")
    if success:
        passed += 1 if test_pass("Install htop package") else 0
    else:
        failed += 1 if test_fail("Install htop failed") else 0
    
    success, stdout, stderr = run_command(vm_id, "which htop", "Check htop binary")
    if success and 'htop' in stdout:
        passed += 1 if test_pass("htop binary exists") else 0
    else:
        failed += 1 if test_fail("htop binary not found") else 0
    
    # Test 5: Run htop
    print_test("Test 5: Run htop")
    success, stdout, stderr = run_command(vm_id, "htop --version", "htop version")
    if success:
        passed += 1 if test_pass("htop execution") else 0
    else:
        failed += 1 if test_fail("htop execution failed") else 0
    
    # Test 6: CPU Information
    print_test("Test 6: CPU Information")
    success, stdout, stderr = run_command(vm_id, "nproc", "CPU count")
    if success and stdout.strip().isdigit():
        cpu_count = stdout.strip()
        passed += 1 if test_pass(f"CPU count detected: {cpu_count}") else 0
    else:
        failed += 1 if test_fail("CPU count not detected") else 0
    
    success, stdout, stderr = run_command(vm_id, "lscpu | grep 'CPU(s):'", "lscpu command")
    if success:
        passed += 1 if test_pass("lscpu command works") else 0
    else:
        failed += 1 if test_fail("lscpu command failed") else 0
    
    success, stdout, stderr = run_command(vm_id, "grep processor /proc/cpuinfo | head -1", "/proc/cpuinfo")
    if success:
        passed += 1 if test_pass("/proc/cpuinfo accessible") else 0
    else:
        failed += 1 if test_fail("/proc/cpuinfo not accessible") else 0
    
    # Test 7: GPU Information
    print_test("Test 7: GPU Information")
    success, stdout, stderr = run_command(vm_id, "lspci | grep -i vga", "Check for GPU")
    if success and stdout.strip():
        passed += 1 if test_pass(f"GPU/VGA device found: {stdout.strip()}") else 0
    else:
        passed += 1 if test_pass("No GPU detected (expected in VM)") else 0
    
    success, stdout, stderr = run_command(vm_id, "command -v nvidia-smi", "Check nvidia-smi")
    if not success:  # nvidia-smi should not exist
        passed += 1 if test_expected_fail("nvidia-smi not available (expected)") else 0
    else:
        failed += 1 if test_unexpected_pass("nvidia-smi found (unexpected)") else 0
    
    # Test 8: Memory Information
    print_test("Test 8: Memory Information")
    success, stdout, stderr = run_command(vm_id, "free -m | awk '/^Mem:/{print $2}'", "Total memory")
    if success and stdout.strip().isdigit():
        mem_mb = stdout.strip()
        passed += 1 if test_pass(f"Total memory detected: {mem_mb}MB") else 0
    else:
        failed += 1 if test_fail("Memory not detected") else 0
    
    success, stdout, stderr = run_command(vm_id, "free -m", "free command")
    if success:
        passed += 1 if test_pass("free command works") else 0
    else:
        failed += 1 if test_fail("free command failed") else 0
    
    success, stdout, stderr = run_command(vm_id, "grep MemTotal /proc/meminfo", "/proc/meminfo")
    if success:
        passed += 1 if test_pass("/proc/meminfo accessible") else 0
    else:
        failed += 1 if test_fail("/proc/meminfo not accessible") else 0
    
    # Test 9: File System
    print_test("Test 9: File System")
    success, stdout, stderr = run_command(vm_id, "df -h", "df command")
    if success:
        passed += 1 if test_pass("df command works") else 0
    else:
        failed += 1 if test_fail("df command failed") else 0
    
    success, stdout, stderr = run_command(vm_id, "lsblk", "lsblk command")
    if success:
        passed += 1 if test_pass("lsblk command works") else 0
    else:
        failed += 1 if test_fail("lsblk command failed") else 0
    
    # Test 10: Network Configuration
    print_test("Test 10: Network Configuration")
    success, stdout, stderr = run_command(vm_id, "ip addr show", "ip addr command")
    if success:
        passed += 1 if test_pass("ip addr command works") else 0
    else:
        failed += 1 if test_fail("ip addr command failed") else 0
    
    success, stdout, stderr = run_command(vm_id, "hostname", "hostname command")
    if success:
        passed += 1 if test_pass(f"hostname command works: {stdout.strip()}") else 0
    else:
        failed += 1 if test_fail("hostname command failed") else 0
    
    # Test 11: Security Restrictions (Negative Tests)
    print_test("Test 11: Security Restrictions (Negative Tests)")
    
    success, stdout, stderr = run_command(vm_id, "[ -d /host ] || [ -d /mnt/host ] && echo 'FOUND' || echo 'NOT_FOUND'", "Host filesystem check")
    if 'NOT_FOUND' in stdout:
        passed += 1 if test_expected_fail("Host filesystem not accessible (expected)") else 0
    else:
        failed += 1 if test_unexpected_pass("Host filesystem mounted (security risk)") else 0
    
    success, stdout, stderr = run_command(vm_id, "[ -c /dev/kvm ] && [ -r /dev/kvm ] && echo 'ACCESSIBLE' || echo 'NOT_ACCESSIBLE'", "KVM device check")
    if 'NOT_ACCESSIBLE' in stdout:
        passed += 1 if test_expected_fail("KVM device not directly accessible (expected)") else 0
    else:
        failed += 1 if test_unexpected_pass("KVM device accessible (security risk)") else 0
    
    # Check kernel modules - note: root can write, but we check if non-root can
    success, stdout, stderr = run_command(vm_id, "sudo -u nobody [ -w /lib/modules ] 2>/dev/null && echo 'WRITABLE' || echo 'NOT_WRITABLE'", "Kernel modules check (non-root)")
    if 'NOT_WRITABLE' in stdout:
        passed += 1 if test_expected_fail("Kernel modules directory not writable by non-root (expected)") else 0
    else:
        failed += 1 if test_unexpected_pass("Kernel modules directory writable by non-root (security risk)") else 0
    
    # Test 12: System Information
    print_test("Test 12: System Information")
    success, stdout, stderr = run_command(vm_id, "uname -a", "uname command", api_key)
    if success:
        passed += 1 if test_pass(f"uname command works: {stdout.strip()[:50]}...") else 0
    else:
        failed += 1 if test_fail("uname command failed") else 0
    
    success, stdout, stderr = run_command(vm_id, "uptime", "uptime command", api_key)
    if success:
        passed += 1 if test_pass("uptime command works") else 0
    else:
        failed += 1 if test_fail("uptime command failed") else 0
    
    # Test 13: User Permissions
    print_test("Test 13: User Permissions")
    success, stdout, stderr = run_command(vm_id, "sudo whoami", "sudo access", api_key)
    if success and 'root' in stdout:
        passed += 1 if test_pass("sudo access works") else 0
    else:
        failed += 1 if test_fail("sudo access failed") else 0
    
    # Print summary
    print(f"\n{Colors.BLUE}{'='*60}")
    print("Test Summary")
    print(f"{'='*60}{Colors.END}")
    print(f"Tests passed: {Colors.GREEN}{passed}{Colors.END}")
    print(f"Tests failed: {Colors.RED}{failed}{Colors.END}")
    print(f"Total tests: {passed + failed}")
    print()
    
    if failed == 0:
        print(f"{Colors.GREEN}✓ All tests passed!{Colors.END}")
        return 0
    else:
        print(f"{Colors.RED}✗ Some tests failed{Colors.END}")
        return 1

if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print(f"\n{Colors.YELLOW}Tests interrupted by user{Colors.END}")
        sys.exit(1)
    except Exception as e:
        print(f"\n{Colors.RED}Error: {e}{Colors.END}")
        sys.exit(1)
