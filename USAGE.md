# VM Control API - Quick Start

## Installation

1. **Install system dependencies first** (required for building libvirt-python):
```bash
sudo apt install qemu-kvm libvirt-daemon-system libvirt-clients virt-install openssh-client genisoimage libvirt-dev pkg-config
```

2. **Install Python dependencies**:
```bash
pip install -r requirements.txt
```

3. **Verify you're in the libvirt group**:
```bash
groups | grep libvirt
```

**Note:** If you're using a virtual environment, make sure to install the system packages (`libvirt-dev` and `pkg-config`) before running `pip install`, as `libvirt-python` needs to compile against the system libvirt libraries.

## Running the Server

Start the API server:
```bash
python3 main.py
```

Or with custom configuration:
```bash
python3 main.py --host 127.0.0.1 --port 8080
```

The server will start on `http://127.0.0.1:8080` by default.

## API Usage Examples

### Create a VM
```bash
curl -X POST http://127.0.0.1:8080/create
# Response: {"vm_id": "vm-abc123"}
```

### List VMs
```bash
curl http://127.0.0.1:8080/list
# Response: {"vms": [{"vm_id": "vm-abc123", "state": "shut off"}]}
```

### Start a VM
```bash
curl -X POST http://127.0.0.1:8080/start \
  -H "Content-Type: application/json" \
  -d '{"vm_id": "vm-abc123"}'
```

### Stop a VM
```bash
curl -X POST http://127.0.0.1:8080/stop \
  -H "Content-Type: application/json" \
  -d '{"vm_id": "vm-abc123"}'
```

### Run Command in VM
```bash
curl -X POST http://127.0.0.1:8080/runcommand \
  -H "Content-Type: application/json" \
  -d '{"vm_id": "vm-abc123", "command": "apt update && apt install -y htop"}'
```

### Upload File to VM
Uploads a local file into the VM and stores it in `~/uploads`.

```bash
curl -X POST http://127.0.0.1:8080/sendfile \
  -H "X-API-Key: YOUR_API_KEY_HERE" \
  -F "vm_id=vm-abc123" \
  -F "file=@/path/to/localfile.txt"
# Response: {"status":"uploaded","remote_path":"/home/ubuntu/uploads/localfile.txt"}
```

## Notes

- The first VM creation will download the Ubuntu 22.04 cloud image (~600MB)
- SSH keys are automatically generated on first run in `config/vm_ssh_key`
- VM disks are stored in `images/vm-disks/`
- Cloud-init ISOs are created automatically for each VM
