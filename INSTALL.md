# Installation Guide

## System Requirements

- Ubuntu 20.04+ (or Debian-based Linux)
- Python 3.8+
- CPU with virtualization support (VT-x/AMD-V)
- At least 8GB RAM recommended
- User must be in the `libvirt` group

## Step-by-Step Installation

### 1. Install System Dependencies

**Critical:** Install these packages BEFORE creating a virtual environment, as `libvirt-python` needs to compile against system libraries:

```bash
sudo apt update
sudo apt install -y \
    qemu-kvm \
    libvirt-daemon-system \
    libvirt-clients \
    virt-install \
    openssh-client \
    genisoimage \
    libvirt-dev \
    pkg-config \
    python3-pip \
    python3-venv
```

### 2. Verify Virtualization Support

```bash
egrep -c '(vmx|svm)' /proc/cpuinfo
# Should output a number > 0
```

### 3. Add User to libvirt Group

```bash
sudo usermod -aG libvirt $USER
# Log out and back in for changes to take effect
```

Verify:
```bash
groups | grep libvirt
```

### 4. Verify libvirtd is Running

```bash
systemctl status libvirtd
# Should show "active (running)"
```

### 5. Create Virtual Environment (Optional but Recommended)

```bash
python3 -m venv venv
source venv/bin/activate
```

### 6. Install Python Dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

**Troubleshooting:** If `libvirt-python` fails to install:
- Ensure `libvirt-dev` and `pkg-config` are installed (step 1)
- Try: `sudo apt install -y libvirt-dev pkg-config` and retry pip install
- If still failing, you may need: `sudo apt install -y python3-dev`

### 7. Verify Installation

```bash
python3 -c "import libvirt; import flask; import yaml; import paramiko; print('All dependencies installed successfully')"
```

## Alternative: Use System Python Packages

If you prefer not to use a virtual environment, you can install Python packages system-wide:

```bash
sudo apt install -y python3-flask python3-yaml python3-paramiko python3-libvirt
```

However, using a virtual environment is recommended for better dependency management.

## Next Steps

After installation, see [USAGE.md](USAGE.md) for how to run the API server.
