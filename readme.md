# VM Control API (KVM / libvirt)

## Overview

This project provides a **local HTTP API** for managing isolated virtual machines on an Ubuntu host using **KVM/QEMU via libvirt**.  
Each virtual machine is fully isolated from the host and can be created, started, stopped, queried, and controlled through a small set of API endpoints.

The API is intended to run **locally** on an Ubuntu machine and expose VM management functionality to other local services or applications.

---

## Architecture

- **Host OS**: Ubuntu (20.04+ recommended)
- **Virtualization**: KVM + QEMU
- **VM Manager**: libvirt (`qemu:///system`)
- **API Layer**: HTTP REST API (implementation-agnostic)
- **Network Model**: libvirt NAT (`default` network)

The API process runs on the host and interacts with libvirt to manage VMs.  
Commands are executed **inside the VM** via SSH and `sudo`.

---

## Virtual Machine Specification

Each VM created by the API has the following fixed resources:

| Resource | Value |
|--------|------|
| Disk   | 25 GB (qcow2) |
| RAM    | 5 GB |
| vCPUs  | 1 CPU thread |
| OS     | Ubuntu Server (22.04 recommended) |
| Network | NAT (outbound internet access) |

---

## API Authentication

**All endpoints require API key authentication.** API keys are stored in `config/api_keys.json` as plaintext.

### Setting Up API Keys

Before running the server, you must set up API keys:

1. **Copy the example file**:
   ```bash
   cp config/api_keys.json.example config/api_keys.json
   ```

2. **Generate secure API keys** and replace the example keys in `config/api_keys.json`. You can generate random keys using:
   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(32))"
   ```
   Run this twice to generate two different keys.

3. **Edit `config/api_keys.json`** and replace the example keys with your generated keys:
   ```json
   {
     "keys": [
       {
         "key": "YOUR_FIRST_GENERATED_KEY_HERE",
         "description": "API Key 1"
       },
       {
         "key": "YOUR_SECOND_GENERATED_KEY_HERE",
         "description": "API Key 2"
       }
     ]
   }
   ```

**Important**: The `api_keys.json` file contains sensitive credentials and is excluded from git. Never commit this file to version control.

### Using API Keys

Include the API key in requests using one of these methods:

1. **HTTP Header** (recommended):
   ```bash
   curl -H "X-API-Key: kk1nqhHdxHyIav-Hx5iL0RZCu0nclR2NBM8s9BSkVt4" http://127.0.0.1:8080/list
   ```

2. **Query Parameter**:
   ```bash
   curl "http://127.0.0.1:8080/list?api_key=kk1nqhHdxHyIav-Hx5iL0RZCu0nclR2NBM8s9BSkVt4"
   ```

Requests without a valid API key will return `401 Unauthorized`.

---

## API Endpoints

All endpoints are exposed locally (e.g. `http://127.0.0.1:8080`) and **require API key authentication**.

### `POST /create`

Creates a new virtual machine.

**Authentication**: Required (API key)

**Request Headers**:
```
X-API-Key: <api_key>
```

**Behavior**
- Generates a unique VM ID
- Creates a qcow2 disk image (25 GB)
- Defines a libvirt domain
- VM is created in **stopped** state
- Returns the VM ID

**Response**
```json
{
  "vm_id": "vm-abc123"
}
```

**Example**:
```bash
curl -X POST \
  -H "X-API-Key: YOUR_API_KEY_HERE" \
  http://127.0.0.1:8080/create
```

---

### `GET /list`

Lists all managed VMs and their current state.

**Authentication**: Required (API key)

**Request Headers**:
```
X-API-Key: <api_key>
```

**Response**

```json
{
  "vms": [
    {
      "vm_id": "vm-abc123",
      "state": "running"
    },
    {
      "vm_id": "vm-def456",
      "state": "shut off"
    }
  ]
}
```

Possible states are those reported by libvirt, e.g.:

* `running`
* `shut off`
* `paused`
* `crashed`

**Example**:
```bash
curl -H "X-API-Key: YOUR_API_KEY_HERE" \
  http://127.0.0.1:8080/list
```

---

### `POST /start`

Starts a VM by ID.

**Authentication**: Required (API key)

**Request Headers**:
```
X-API-Key: <api_key>
```

**Request Body**:

```json
{
  "vm_id": "vm-abc123"
}
```

**Behavior**

* Boots the VM if it is not running
* No-op if already running

**Response**

```json
{
  "status": "started"
}
```

**Example**:
```bash
curl -X POST \
  -H "X-API-Key: YOUR_API_KEY_HERE" \
  -H "Content-Type: application/json" \
  -d '{"vm_id": "vm-abc123"}' \
  http://127.0.0.1:8080/start
```

---

### `POST /stop`

Stops a VM by ID.

**Authentication**: Required (API key)

**Request Headers**:
```
X-API-Key: <api_key>
```

**Request Body**:

```json
{
  "vm_id": "vm-abc123"
}
```

**Behavior**

* Graceful shutdown via ACPI
* May fall back to force stop if needed

**Response**

```json
{
  "status": "stopped"
}
```

**Example**:
```bash
curl -X POST \
  -H "X-API-Key: YOUR_API_KEY_HERE" \
  -H "Content-Type: application/json" \
  -d '{"vm_id": "vm-abc123"}' \
  http://127.0.0.1:8080/stop
```

---

### `POST /runcommand`

Executes a command **inside the VM** with `sudo`.

**Authentication**: Required (API key)

**Request Headers**:
```
X-API-Key: <api_key>
```

**Request Body**:

```json
{
  "vm_id": "vm-abc123",
  "command": "apt update && apt install -y htop"
}
```

**Behavior**

* Connects to the VM via SSH
* Executes the command as root (`sudo`)
* Captures stdout, stderr, and exit code

**Response**

```json
{
  "stdout": "...",
  "stderr": "",
  "exit_code": 0
}
```

**Example**:
```bash
curl -X POST \
  -H "X-API-Key: YOUR_API_KEY_HERE" \
  -H "Content-Type: application/json" \
  -d '{"vm_id": "vm-abc123", "command": "date"}' \
  http://127.0.0.1:8080/runcommand
```

---

### `POST /sendfile`

Uploads a file **to the target VM** and stores it in `~/uploads` on the VM.

**Authentication**: Required (API key)

**Request Headers**:
```
X-API-Key: <api_key>
```

**Request Form** (multipart/form-data):
- `vm_id`: VM id (e.g. `"vm-abc123"`)
- `file`: file to upload (multipart file field)

**Behavior**
- Connects to the VM via SSH (starts the VM if needed)
- Uploads the file using SFTP
- Saves the file to `~/uploads/<filename>`

**Response**
```json
{
  "status": "uploaded",
  "remote_path": "/home/ubuntu/uploads/myfile.txt"
}
```

**Example**:
```bash
curl -X POST \
  -H "X-API-Key: YOUR_API_KEY_HERE" \
  -F "vm_id=vm-abc123" \
  -F "file=@/path/to/localfile.txt" \
  http://127.0.0.1:8080/sendfile
```

---

### `GET /health`

Health check endpoint.

**Authentication**: Required (API key)

**Request Headers**:
```
X-API-Key: <api_key>
```

**Response**

```json
{
  "status": "ok"
}
```

---

### `GET /logs`

Retrieve API request logs.

**Authentication**: Required (API key)

**Request Headers**:
```
X-API-Key: <api_key>
```

**Query Parameters**:
- `limit` (optional): Maximum number of log entries to return (default: 100)

**Response**

```json
{
  "total": 50,
  "logs": [
    {
      "timestamp": "2026-02-09T16:30:45.123456Z",
      "api_key": "kk1nqhHd...kVt4",
      "origin_ip": "127.0.0.1",
      "method": "POST",
      "endpoint": "/create",
      "full_url": "http://127.0.0.1:8080/create",
      "content": {
        "json": {}
      },
      "user_agent": "curl/7.68.0"
    }
  ]
}
```

**Example**:
```bash
curl -H "X-API-Key: YOUR_API_KEY_HERE" \
  "http://127.0.0.1:8080/logs?limit=50"
```

**Note**: API keys in logs are masked (only first 8 and last 4 characters shown) for security.

---

## VM Access Model

* Each VM runs an SSH server
* API uses SSH key-based authentication
* Commands are executed non-interactively
* No X / GUI access is required

---

## Directory Layout

```text
project-root/
├── api/
│   ├── __init__.py
│   ├── server.py
│   ├── routes.py
│   ├── vm_manager.py
│   ├── ssh_manager.py
│   └── auth.py
├── images/
│   ├── vm-disks/
│   └── ubuntu-22.04-server-cloudimg-amd64.img
├── cloud-init/
│   └── user-data.yaml
├── config/
│   ├── settings.yaml
│   ├── api_keys.json.example
│   ├── api_keys.json (copy from example, not in git)
│   └── vm_ssh_key (generated, not in git)
├── logs/
│   └── api_requests.jsonl (request logs, not in git)
├── main.py
├── run_tests.py
├── requirements.txt
└── README.md
```

---

## Host Requirements

### Hardware

* CPU with VT-x or AMD-V
* ≥ 8 GB RAM (more recommended)
* Sufficient disk space for VM images

### Software

```bash
sudo apt install \
  qemu-kvm \
  libvirt-daemon-system \
  libvirt-clients \
  virt-install \
  openssh-client
```

Verify virtualization:

```bash
egrep -c '(vmx|svm)' /proc/cpuinfo
```

---

## Security Model

* VMs run under `libvirt-qemu`
* No shared folders or devices
* NAT networking only
* Root access inside VM does **not** grant host access
* API is exposed locally only by default
* **All API endpoints require authentication via API keys**
* API keys are stored as plaintext in `config/api_keys.json` (copy from `api_keys.json.example`)
* The `api_keys.json` file is excluded from git for security
* **All API requests are logged** to `logs/api_requests.jsonl` with:
  * Timestamp
  * Masked API key (first 8 + last 4 characters)
  * Origin IP address
  * Request method and endpoint
  * Request content (JSON body, query params, form data)
  * User agent
* SSH keys for VM access are automatically generated and stored in `config/vm_ssh_key`
* When the API server is stopped (Ctrl+C or kill), all running VMs are automatically stopped

---

## Operational Notes

* VM IDs map 1:1 to libvirt domain names
* VM lifecycle is fully controlled via libvirt
* VM disk images persist across restarts
* API does not assume graphical access
* **API keys must be set up manually** by copying `api_keys.json.example` to `api_keys.json` and replacing with secure keys
* The first VM creation will download the Ubuntu 22.04 cloud image (~600MB)
* SSH keys for VM access are automatically generated on first use
* Cloud-init ISOs are created automatically for each VM

---

## Running the Server

Start the API server:

```bash
python3 main.py
```

Or with custom configuration:

```bash
python3 main.py --host 127.0.0.1 --port 8080
```

**Before starting the server**, set up API keys:
```bash
cp config/api_keys.json.example config/api_keys.json
# Edit config/api_keys.json and replace example keys with secure random keys
```

The server will:
- Require valid API keys from `config/api_keys.json` (must be set up manually)
- Generate SSH keys for VM access automatically
- Download Ubuntu 22.04 cloud image on first VM creation
- Stop all running VMs gracefully when the server is terminated (Ctrl+C or kill)

## Testing

Run the comprehensive test suite:

```bash
python3 run_tests.py
```

The test suite will:
- Test API key authentication
- Create/start/stop VMs
- Execute commands in VMs
- Verify VM isolation and security
- Test network connectivity, package management, and system resources

---

## Future Extensions (Non-Goals)

* External exposure or multi-tenant auth (API keys provide basic auth, but not multi-tenant)
* GUI / desktop VMs
* Live migration
* GPU passthrough

---

## Summary

This project provides a minimal, deterministic API for managing isolated Ubuntu virtual machines on a single Ubuntu host.
It is designed for **local automation**, **sandboxing**, and **controlled remote execution**, while preserving strong host isolation through hardware virtualization.