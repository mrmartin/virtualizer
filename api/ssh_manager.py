"""
SSH Manager - Handles SSH key generation and command execution in VMs
"""
import os
import subprocess
import paramiko
from pathlib import Path
from typing import Tuple, Optional
import time


class SSHManager:
    """Manages SSH connections and command execution in VMs"""
    
    def __init__(self, ssh_key_path: str, ssh_user: str = "ubuntu", ssh_timeout: int = 30, project_root: Path = None):
        """Initialize SSH Manager"""
        if project_root is None:
            # Try to find project root
            current = Path.cwd()
            while current != current.parent:
                if (current / 'config').exists():
                    project_root = current
                    break
                current = current.parent
            if project_root is None:
                project_root = Path.cwd()
        
        # Resolve SSH key path
        key_path = Path(ssh_key_path)
        if not key_path.is_absolute():
            self.ssh_key_path = project_root / key_path
        else:
            self.ssh_key_path = key_path
            
        self.ssh_user = ssh_user
        self.ssh_timeout = ssh_timeout
        self._ensure_ssh_key()
    
    def _ensure_ssh_key(self):
        """Ensure SSH key pair exists, generate if needed"""
        private_key_path = self.ssh_key_path
        public_key_path = self.ssh_key_path.with_suffix('.pub')
        
        if private_key_path.exists() and public_key_path.exists():
            return  # Key already exists
        
        # Generate SSH key pair
        print(f"Generating SSH key pair at {private_key_path}...")
        private_key_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Set secure permissions for private key directory
        os.chmod(private_key_path.parent, 0o700)
        
        # Generate key using ssh-keygen
        cmd = [
            'ssh-keygen',
            '-t', 'rsa',
            '-b', '4096',
            '-f', str(private_key_path),
            '-N', '',  # No passphrase
            '-q'  # Quiet mode
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"Failed to generate SSH key: {result.stderr}")
        
        # Set secure permissions for private key
        os.chmod(private_key_path, 0o600)
        os.chmod(public_key_path, 0o644)
        
        print(f"SSH key pair generated successfully")
    
    def get_public_key(self) -> str:
        """Get SSH public key content"""
        public_key_path = self.ssh_key_path.with_suffix('.pub')
        if not public_key_path.exists():
            raise FileNotFoundError(f"SSH public key not found: {public_key_path}")
        
        with open(public_key_path, 'r') as f:
            return f.read().strip()
    
    def execute_command(self, host: str, command: str, retries: int = 3, wait_time: int = 5) -> Tuple[str, str, int]:
        """
        Execute a command in VM via SSH with sudo
        
        Args:
            host: VM IP address or hostname
            command: Command to execute
            retries: Number of retry attempts
            wait_time: Wait time between retries (seconds)
        
        Returns:
            Tuple of (stdout, stderr, exit_code)
        """
        # Prepend sudo to command
        sudo_command = f"sudo {command}"
        
        # Load private key
        private_key = paramiko.RSAKey.from_private_key_file(str(self.ssh_key_path))
        
        last_exception = None
        for attempt in range(retries):
            try:
                # Create SSH client
                ssh = paramiko.SSHClient()
                ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
                
                # Connect to VM
                ssh.connect(
                    hostname=host,
                    username=self.ssh_user,
                    pkey=private_key,
                    timeout=self.ssh_timeout,
                    look_for_keys=False,
                    allow_agent=False
                )
                
                # Execute command
                stdin, stdout, stderr = ssh.exec_command(sudo_command)
                
                # Wait for command to complete
                exit_code = stdout.channel.recv_exit_status()
                
                # Read output
                stdout_text = stdout.read().decode('utf-8')
                stderr_text = stderr.read().decode('utf-8')
                
                ssh.close()
                
                return (stdout_text, stderr_text, exit_code)
                
            except Exception as e:
                last_exception = e
                if attempt < retries - 1:
                    time.sleep(wait_time)
                else:
                    raise RuntimeError(f"Failed to execute command after {retries} attempts: {str(e)}")
        
        raise RuntimeError(f"Failed to execute command: {str(last_exception)}")
    
    def wait_for_ssh(self, host: str, max_wait: int = 120) -> bool:
        """
        Wait for SSH to become available on VM
        
        Args:
            host: VM IP address or hostname
            max_wait: Maximum time to wait (seconds)
        
        Returns:
            True if SSH becomes available, False otherwise
        """
        private_key = paramiko.RSAKey.from_private_key_file(str(self.ssh_key_path))
        start_time = time.time()
        
        while time.time() - start_time < max_wait:
            try:
                ssh = paramiko.SSHClient()
                ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
                ssh.connect(
                    hostname=host,
                    username=self.ssh_user,
                    pkey=private_key,
                    timeout=5,
                    look_for_keys=False,
                    allow_agent=False
                )
                ssh.close()
                return True
            except:
                time.sleep(2)
        
        return False
