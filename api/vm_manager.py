"""
VM Manager - Handles libvirt operations for VM lifecycle management
"""
import os
import libvirt
import subprocess
import random
import string
import yaml
from pathlib import Path
from typing import Dict, List, Optional, Tuple


class VMManager:
    """Manages virtual machines via libvirt"""
    
    def __init__(self, config_path: str = "config/settings.yaml"):
        """Initialize VM Manager with configuration"""
        # Find project root (directory containing config/)
        self.project_root = self._find_project_root(config_path)
        self.config_path = self._resolve_path(config_path)
        self.config = self._load_config(self.config_path)
        self.conn = None
        self._ensure_directories()
    
    def _find_project_root(self, config_path: str) -> Path:
        """Find project root directory"""
        config_file = Path(config_path)
        if config_file.is_absolute():
            # If absolute, find parent directory containing config/
            current = config_file.parent
            while current != current.parent:
                if (current / 'config').exists():
                    return current
                current = current.parent
            return config_file.parent
        else:
            # If relative, search from current directory
            current = Path.cwd()
            while current != current.parent:
                if (current / config_path).exists():
                    return current
                current = current.parent
            return Path.cwd()
    
    def _resolve_path(self, path: str) -> Path:
        """Resolve path relative to project root"""
        p = Path(path)
        if p.is_absolute():
            return p
        return self.project_root / p
        
    def _load_config(self, config_path: Path) -> dict:
        """Load configuration from YAML file"""
        if not config_path.exists():
            raise FileNotFoundError(f"Configuration file not found: {config_path}")
        
        with open(config_path, 'r') as f:
            return yaml.safe_load(f)
    
    def _ensure_directories(self):
        """Ensure required directories exist with proper permissions for libvirt"""
        disk_path = self._resolve_path(self.config['vm']['disk_storage_path'])
        disk_path.mkdir(parents=True, exist_ok=True)
        
        # Set directory permissions so libvirt can access files
        # Set group to libvirt and setgid bit so new files inherit the group
        # NOTE: Even if directory exists, we need to ensure permissions are correct
        try:
            import grp
            import stat
            libvirt_gid = grp.getgrnam('libvirt').gr_gid
            current_stat = disk_path.stat()
            current_gid = current_stat.st_gid
            current_mode = current_stat.st_mode
            
            # Check if permissions need to be updated
            needs_update = False
            if current_gid != libvirt_gid:
                needs_update = True
            if not (current_mode & stat.S_ISGID):
                needs_update = True
            if (current_mode & 0o0777) != 0o2775:
                needs_update = True
            
            if needs_update:
                # Change group to libvirt
                os.chown(disk_path, -1, libvirt_gid)
                # Set setgid bit and ensure directory is readable/writable by group
                os.chmod(disk_path, 0o2775)  # rwxrwxr-x with setgid
        except KeyError as e:
            # libvirt group doesn't exist
            print(f"ERROR: libvirt group not found. Cannot set directory permissions for {disk_path}")
            print("Please install libvirt-daemon-system and ensure libvirt group exists")
            raise RuntimeError(f"libvirt group not found: {e}")
        except (PermissionError, OSError) as e:
            # If we can't change permissions, warn but continue
            print(f"WARNING: Could not set libvirt permissions on {disk_path}: {e}")
            print(f"Current permissions: {oct(disk_path.stat().st_mode)}")
            print(f"Current owner: {disk_path.stat().st_uid}:{disk_path.stat().st_gid}")
            print("VM disk files may need manual permission fixes for libvirt access")
            print(f"Try: sudo chgrp libvirt {disk_path} && sudo chmod 2775 {disk_path}")
        
        # Ensure images directory exists for base image
        base_image_path = self._resolve_path(self.config['vm']['base_image_path'])
        base_image_path.parent.mkdir(parents=True, exist_ok=True)
    
    def connect(self):
        """Connect to libvirt"""
        if self.conn is None:
            uri = self.config['libvirt']['connection_uri']
            self.conn = libvirt.open(uri)
            if self.conn is None:
                raise RuntimeError(f"Failed to connect to libvirt at {uri}")
        return self.conn
    
    def disconnect(self):
        """Disconnect from libvirt"""
        if self.conn:
            self.conn.close()
            self.conn = None
    
    def _generate_vm_id(self) -> str:
        """Generate a unique VM ID"""
        random_suffix = ''.join(random.choices(string.ascii_lowercase + string.digits, k=8))
        return f"vm-{random_suffix}"
    
    def _get_ssh_public_key(self) -> str:
        """Get SSH public key for VM access"""
        ssh_key_path = self._resolve_path(self.config['vm']['ssh_key_path'])
        pub_key_path = ssh_key_path.with_suffix('.pub')
        
        if not pub_key_path.exists():
            raise FileNotFoundError(f"SSH public key not found: {pub_key_path}")
        
        with open(pub_key_path, 'r') as f:
            return f.read().strip()
    
    def _prepare_cloud_init(self, vm_id: str, output_path: Path) -> Path:
        """Prepare cloud-init user-data file with SSH key"""
        template_path = self._resolve_path(self.config['vm']['cloud_init_template'])
        
        if not template_path.exists():
            raise FileNotFoundError(f"Cloud-init template not found: {template_path}")
        
        # Read template
        with open(template_path, 'r') as f:
            user_data = f.read()
        
        # Replace SSH key placeholder
        ssh_public_key = self._get_ssh_public_key()
        user_data = user_data.replace('PLACEHOLDER_SSH_PUBLIC_KEY', ssh_public_key)
        
        # Write to cloud-init directory
        cloud_init_dir = self._resolve_path('cloud-init') / vm_id
        cloud_init_dir.mkdir(parents=True, exist_ok=True)
        
        user_data_path = cloud_init_dir / 'user-data'
        with open(user_data_path, 'w') as f:
            f.write(user_data)
        
        # Create meta-data file (required by cloud-init)
        meta_data_path = cloud_init_dir / 'meta-data'
        with open(meta_data_path, 'w') as f:
            f.write(f"instance-id: {vm_id}\n")
            f.write(f"local-hostname: {vm_id}\n")
        
        return cloud_init_dir
    
    def _create_cloud_init_disk(self, vm_id: str, cloud_init_dir: Path) -> Path:
        """Create cloud-init ISO disk"""
        iso_path = self._resolve_path(self.config['vm']['disk_storage_path']) / f"{vm_id}-cloud-init.iso"
        
        # Create ISO using genisoimage or mkisofs
        cmd = [
            'genisoimage',
            '-output', str(iso_path),
            '-volid', 'cidata',
            '-joliet',
            '-rock',
            str(cloud_init_dir / 'user-data'),
            str(cloud_init_dir / 'meta-data')
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            # Try mkisofs as fallback
            cmd[0] = 'mkisofs'
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode != 0:
                raise RuntimeError(f"Failed to create cloud-init ISO: {result.stderr}")
        
        # CRITICAL: genisoimage/mkisofs doesn't respect setgid, so we must explicitly fix permissions
        # Set permissions so libvirt can access the file
        if not iso_path.exists():
            raise RuntimeError(f"Cloud-init ISO was not created: {iso_path}")
        
        self._set_libvirt_permissions(iso_path)
        
        return iso_path
    
    def _set_libvirt_permissions(self, file_path: Path):
        """Set file permissions so libvirt can access the file"""
        if not file_path.exists():
            raise RuntimeError(f"Cannot set permissions: file does not exist: {file_path}")
        
        try:
            import grp
            libvirt_gid = grp.getgrnam('libvirt').gr_gid
            # Change group to libvirt (keep owner, change group)
            current_uid = file_path.stat().st_uid
            os.chown(file_path, current_uid, libvirt_gid)
            # Set permissions to 664 (rw-rw-r--) so owner and group can read/write
            os.chmod(file_path, 0o664)
            
            # Verify the change worked
            stat_info = file_path.stat()
            if stat_info.st_gid != libvirt_gid:
                raise RuntimeError(
                    f"Failed to set libvirt group on {file_path}. "
                    f"Current group: {stat_info.st_gid}, expected: {libvirt_gid}"
                )
            if (stat_info.st_mode & 0o0666) != 0o0664:
                raise RuntimeError(
                    f"Failed to set correct permissions on {file_path}. "
                    f"Current mode: {oct(stat_info.st_mode)}, expected: 664"
                )
        except KeyError as e:
            # libvirt group doesn't exist
            error_msg = f"ERROR: libvirt group not found. Cannot set permissions for {file_path}"
            print(error_msg)
            print("Please install libvirt-daemon-system and ensure libvirt group exists")
            raise RuntimeError(f"libvirt group not found: {e}")
        except (PermissionError, OSError) as e:
            # Permission denied - this is a critical error, we must raise it
            error_msg = (
                f"CRITICAL: Could not set libvirt permissions on {file_path}: {e}\n"
                f"Current permissions: {oct(file_path.stat().st_mode)}\n"
                f"Current owner: {file_path.stat().st_uid}:{file_path.stat().st_gid}\n"
                f"File will not be accessible by libvirt-qemu user.\n"
                f"Try: sudo chgrp libvirt {file_path} && sudo chmod 664 {file_path}"
            )
            print(error_msg)
            raise RuntimeError(f"Failed to set libvirt permissions: {e}")
    
    def _ensure_base_image(self) -> Path:
        """Ensure base Ubuntu cloud image exists, download if needed"""
        base_image_path = self._resolve_path(self.config['vm']['base_image_path'])
        
        if base_image_path.exists():
            return base_image_path
        
        # Download Ubuntu 22.04 cloud image
        print(f"Base image not found. Downloading Ubuntu 22.04 cloud image...")
        url = "https://cloud-images.ubuntu.com/releases/22.04/release/ubuntu-22.04-server-cloudimg-amd64.img"
        
        # Use wget or curl to download
        cmd = ['wget', '-O', str(base_image_path), url]
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode != 0:
            # Try curl as fallback
            cmd = ['curl', '-L', '-o', str(base_image_path), url]
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode != 0:
                raise RuntimeError(f"Failed to download base image: {result.stderr}")
        
        print(f"Base image downloaded to {base_image_path}")
        return base_image_path
    
    def _create_vm_disk(self, vm_id: str, base_image_path: Path) -> Path:
        """Create VM disk from base image"""
        disk_path = self._resolve_path(self.config['vm']['disk_storage_path']) / f"{vm_id}.qcow2"
        disk_size_gb = self.config['vm']['disk_gb']
        
        # Use qemu-img to create disk from base image
        cmd = [
            'qemu-img', 'create',
            '-f', 'qcow2',
            '-b', str(base_image_path),
            '-F', 'qcow2',
            str(disk_path),
            f'{disk_size_gb}G'
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"Failed to create VM disk: {result.stderr}")
        
        # CRITICAL: qemu-img doesn't respect setgid, so we must explicitly fix permissions
        # Set permissions so libvirt can access the file
        if not disk_path.exists():
            raise RuntimeError(f"VM disk file was not created: {disk_path}")
        
        # This will raise RuntimeError if permissions can't be set
        self._set_libvirt_permissions(disk_path)
        
        return disk_path
    
    def create_vm(self) -> str:
        """Create a new VM and return its ID"""
        conn = self.connect()
        
        # Generate VM ID
        vm_id = self._generate_vm_id()
        
        # Ensure base image exists
        base_image_path = self._ensure_base_image()
        
        # Create VM disk
        disk_path = self._create_vm_disk(vm_id, base_image_path)
        
        # Prepare cloud-init
        cloud_init_dir = self._prepare_cloud_init(vm_id, Path('cloud-init'))
        cloud_init_iso = self._create_cloud_init_disk(vm_id, cloud_init_dir)
        
        # Get VM configuration
        ram_mb = self.config['vm']['ram_gb'] * 1024
        vcpus = self.config['vm']['vcpus']
        
        # Create libvirt domain XML
        xml = f"""<domain type='kvm'>
  <name>{vm_id}</name>
  <memory unit='KiB'>{ram_mb * 1024}</memory>
  <vcpu placement='static'>{vcpus}</vcpu>
  <os>
    <type arch='x86_64' machine='pc-i440fx-jammy'>hvm</type>
    <boot dev='hd'/>
  </os>
  <features>
    <acpi/>
    <apic/>
  </features>
  <cpu mode='host-passthrough'/>
  <clock offset='utc'/>
  <on_poweroff>destroy</on_poweroff>
  <on_reboot>restart</on_reboot>
  <on_crash>destroy</on_crash>
  <devices>
    <emulator>/usr/bin/qemu-system-x86_64</emulator>
    <disk type='file' device='disk'>
      <driver name='qemu' type='qcow2'/>
      <source file='{disk_path.absolute()}'/>
      <target dev='vda' bus='virtio'/>
    </disk>
    <disk type='file' device='cdrom'>
      <driver name='qemu' type='raw'/>
      <source file='{cloud_init_iso.absolute()}'/>
      <target dev='hda' bus='ide'/>
      <readonly/>
    </disk>
    <interface type='network'>
      <source network='default'/>
      <model type='virtio'/>
    </interface>
    <serial type='pty'>
      <target port='0'/>
    </serial>
    <console type='pty'>
      <target type='serial' port='0'/>
    </console>
    <graphics type='vnc' port='-1' autoport='yes' listen='127.0.0.1'/>
  </devices>
</domain>"""
        
        # Define domain in libvirt
        domain = conn.defineXML(xml)
        if domain is None:
            raise RuntimeError(f"Failed to define VM domain: {vm_id}")
        
        return vm_id
    
    def list_vms(self) -> List[Dict[str, str]]:
        """List all managed VMs and their states"""
        conn = self.connect()
        
        # Get all domains
        domains = conn.listAllDomains()
        vms = []
        
        for domain in domains:
            name = domain.name()
            # Only include VMs that match our naming pattern
            if name.startswith('vm-'):
                state = self._get_vm_state(domain)
                vms.append({
                    'vm_id': name,
                    'state': state
                })
        
        return vms
    
    def _get_vm_state(self, domain) -> str:
        """Get VM state as string"""
        state, _ = domain.state()
        state_map = {
            libvirt.VIR_DOMAIN_NOSTATE: 'no state',
            libvirt.VIR_DOMAIN_RUNNING: 'running',
            libvirt.VIR_DOMAIN_BLOCKED: 'blocked',
            libvirt.VIR_DOMAIN_PAUSED: 'paused',
            libvirt.VIR_DOMAIN_SHUTDOWN: 'shut down',
            libvirt.VIR_DOMAIN_SHUTOFF: 'shut off',
            libvirt.VIR_DOMAIN_CRASHED: 'crashed',
            libvirt.VIR_DOMAIN_PMSUSPENDED: 'pmsuspended'
        }
        return state_map.get(state, 'unknown')
    
    def _get_domain(self, vm_id: str):
        """Get libvirt domain by VM ID"""
        conn = self.connect()
        try:
            domain = conn.lookupByName(vm_id)
            return domain
        except libvirt.libvirtError as e:
            if e.get_error_code() == libvirt.VIR_ERR_NO_DOMAIN:
                return None
            raise
    
    def start_vm(self, vm_id: str) -> bool:
        """Start a VM"""
        domain = self._get_domain(vm_id)
        if domain is None:
            raise ValueError(f"VM not found: {vm_id}")
        
        state = self._get_vm_state(domain)
        if state == 'running':
            return True  # Already running
        
        if domain.create() < 0:
            raise RuntimeError(f"Failed to start VM: {vm_id}")
        
        return True
    
    def stop_vm(self, vm_id: str) -> bool:
        """Stop a VM (graceful shutdown, fallback to force)"""
        domain = self._get_domain(vm_id)
        if domain is None:
            raise ValueError(f"VM not found: {vm_id}")
        
        state = self._get_vm_state(domain)
        if state == 'shut off':
            return True  # Already stopped
        
        # Try graceful shutdown first
        if state == 'running':
            domain.shutdown()
            # Wait up to 30 seconds for shutdown
            for _ in range(30):
                state = self._get_vm_state(domain)
                if state == 'shut off':
                    return True
                import time
                time.sleep(1)
        
        # Force stop if graceful shutdown didn't work
        if state != 'shut off':
            domain.destroy()
        
        return True
    
    def get_vm_ip(self, vm_id: str, timeout: int = 60) -> Optional[str]:
        """Get VM IP address from libvirt network"""
        domain = self._get_domain(vm_id)
        if domain is None:
            return None
        
        # Wait for VM to be running
        state = self._get_vm_state(domain)
        if state != 'running':
            return None
        
        # Get network interface MAC address
        xml_desc = domain.XMLDesc(0)
        import xml.etree.ElementTree as ET
        root = ET.fromstring(xml_desc)
        
        mac_address = None
        for interface in root.findall('.//interface'):
            mac_elem = interface.find('mac')
            if mac_elem is not None:
                mac_address = mac_elem.get('address')
                break
        
        if not mac_address:
            return None
        
        # Query libvirt network for IP
        conn = self.connect()
        network = conn.networkLookupByName('default')
        
        # Try to get IP from network leases
        import time
        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                leases = network.DHCPLeases()
                for lease in leases:
                    if lease['mac'] == mac_address:
                        return lease['ipaddr']
            except:
                pass
            
            time.sleep(2)
        
        return None
    
    def stop_all_running_vms(self):
        """Stop all running VMs"""
        vms = self.list_vms()
        stopped_count = 0
        
        for vm in vms:
            if vm['state'] == 'running':
                try:
                    self.stop_vm(vm['vm_id'])
                    stopped_count += 1
                except Exception as e:
                    print(f"Warning: Failed to stop VM {vm['vm_id']}: {e}")
        
        return stopped_count
