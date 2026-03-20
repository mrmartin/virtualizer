"""
API Routes - HTTP endpoint handlers for VM management
"""
import os
from flask import Blueprint, request, jsonify
from .vm_manager import VMManager
from .ssh_manager import SSHManager
from .auth import require_api_key
import yaml
from pathlib import Path
import time
from werkzeug.utils import secure_filename


def create_routes(config_path: str = "config/settings.yaml") -> Blueprint:
    """Create and configure API routes"""
    routes = Blueprint('api', __name__)
    
    # Load configuration
    with open(config_path, 'r') as f:
        config = yaml.safe_load(f)
    
    # Initialize managers
    vm_manager = VMManager(config_path)
    ssh_manager = SSHManager(
        ssh_key_path=config['vm']['ssh_key_path'],
        ssh_user=config['vm']['ssh_user'],
        ssh_timeout=config['vm']['ssh_timeout'],
        project_root=vm_manager.project_root
    )
    
    @routes.route('/create', methods=['POST'])
    @require_api_key
    def create_vm():
        """Create a new VM"""
        try:
            vm_id = vm_manager.create_vm()
            return jsonify({'vm_id': vm_id}), 201
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    
    @routes.route('/list', methods=['GET'])
    @require_api_key
    def list_vms():
        """List all VMs and their states"""
        try:
            vms = vm_manager.list_vms()
            return jsonify({'vms': vms}), 200
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    
    @routes.route('/start', methods=['POST'])
    @require_api_key
    def start_vm():
        """Start a VM"""
        try:
            data = request.get_json()
            if not data or 'vm_id' not in data:
                return jsonify({'error': 'vm_id is required'}), 400
            
            vm_id = data['vm_id']
            vm_manager.start_vm(vm_id)
            return jsonify({'status': 'started'}), 200
        except ValueError as e:
            return jsonify({'error': str(e)}), 404
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    
    @routes.route('/stop', methods=['POST'])
    @require_api_key
    def stop_vm():
        """Stop a VM"""
        try:
            data = request.get_json()
            if not data or 'vm_id' not in data:
                return jsonify({'error': 'vm_id is required'}), 400
            
            vm_id = data['vm_id']
            vm_manager.stop_vm(vm_id)
            return jsonify({'status': 'stopped'}), 200
        except ValueError as e:
            return jsonify({'error': str(e)}), 404
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    
    @routes.route('/runcommand', methods=['POST'])
    @require_api_key
    def run_command():
        """Execute a command in a VM"""
        try:
            data = request.get_json()
            if not data:
                return jsonify({'error': 'Request body is required'}), 400
            
            if 'vm_id' not in data:
                return jsonify({'error': 'vm_id is required'}), 400
            
            if 'command' not in data:
                return jsonify({'error': 'command is required'}), 400
            
            vm_id = data['vm_id']
            command = data['command']
            
            # Get VM IP address
            vm_ip = vm_manager.get_vm_ip(vm_id)
            if not vm_ip:
                # VM might not be running or IP not available yet
                # Try to start it and wait
                try:
                    vm_manager.start_vm(vm_id)
                    # Wait a bit for VM to boot
                    time.sleep(5)
                    vm_ip = vm_manager.get_vm_ip(vm_id, timeout=60)
                except:
                    pass
                
                if not vm_ip:
                    return jsonify({
                        'error': 'VM is not running or IP address not available'
                    }), 400
            
            # Wait for SSH to be available if needed
            if not ssh_manager.wait_for_ssh(vm_ip, max_wait=30):
                return jsonify({
                    'error': 'SSH connection to VM failed or timed out'
                }), 500
            
            # Execute command
            stdout, stderr, exit_code = ssh_manager.execute_command(vm_ip, command)
            
            return jsonify({
                'stdout': stdout,
                'stderr': stderr,
                'exit_code': exit_code
            }), 200
            
        except ValueError as e:
            return jsonify({'error': str(e)}), 404
        except Exception as e:
            return jsonify({'error': str(e)}), 500

    @routes.route('/sendfile', methods=['POST'])
    @require_api_key
    def send_file():
        """
        Upload a file to the target VM and store it in ~/uploads.

        Expected form fields:
          - vm_id: managed VM id (e.g. "vm-xxxx")
          - file: multipart file upload
        """
        try:
            vm_id = request.form.get('vm_id')
            if not vm_id:
                return jsonify({'error': 'vm_id is required'}), 400

            if 'file' not in request.files:
                return jsonify({'error': 'file is required'}), 400

            file = request.files['file']
            if not file or not file.filename:
                return jsonify({'error': 'A non-empty file is required'}), 400

            # Avoid path traversal by removing any directory components.
            raw_filename = os.path.basename(file.filename)
            remote_filename = secure_filename(raw_filename)
            if not remote_filename:
                return jsonify({'error': 'Invalid filename'}), 400

            # Get VM IP address (start VM if needed).
            vm_ip = vm_manager.get_vm_ip(vm_id)
            if not vm_ip:
                try:
                    vm_manager.start_vm(vm_id)
                    time.sleep(5)
                    vm_ip = vm_manager.get_vm_ip(vm_id, timeout=60)
                except Exception:
                    pass

                if not vm_ip:
                    return (
                        jsonify({'error': 'VM is not running or IP address not available'}),
                        400,
                    )

            # Wait for SSH to be available.
            if not ssh_manager.wait_for_ssh(vm_ip, max_wait=30):
                return jsonify({'error': 'SSH connection to VM failed or timed out'}), 500

            remote_path = ssh_manager.upload_file(
                host=vm_ip,
                file_obj=file.stream,
                remote_filename=remote_filename,
            )

            return jsonify({'status': 'uploaded', 'remote_path': remote_path}), 200

        except ValueError as e:
            return jsonify({'error': str(e)}), 404
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    
    return routes
