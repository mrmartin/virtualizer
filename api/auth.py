"""
API Key Authentication Module
"""
import secrets
import json
from pathlib import Path
from typing import Optional, List
from flask import request, jsonify


class APIKeyManager:
    """Manages API keys for authentication"""
    
    def __init__(self, keys_file: str = "config/api_keys.json"):
        self.keys_file = Path(keys_file)
        self._ensure_keys_file()
    
    def _ensure_keys_file(self):
        """Ensure keys file exists, provide helpful error if not"""
        if not self.keys_file.exists():
            example_file = self.keys_file.parent / "api_keys.json.example"
            error_msg = (
                f"\nERROR: API keys file not found: {self.keys_file}\n"
                f"Please set up API keys before starting the server:\n"
                f"  1. Copy the example file: cp {example_file} {self.keys_file}\n"
                f"  2. Generate secure API keys: python3 -c \"import secrets; print(secrets.token_urlsafe(32))\"\n"
                f"  3. Edit {self.keys_file} and replace the example keys with your generated keys\n"
            )
            raise FileNotFoundError(error_msg)
    
    def generate_key(self) -> str:
        """Generate a random API key"""
        return secrets.token_urlsafe(32)
    
    def load_keys(self) -> List[str]:
        """Load all API keys from file"""
        if not self.keys_file.exists():
            return []
        
        with open(self.keys_file, 'r') as f:
            data = json.load(f)
            return [key_data['key'] for key_data in data.get('keys', [])]
    
    def validate_key(self, api_key: Optional[str]) -> bool:
        """Validate if the provided API key is valid"""
        if not api_key:
            return False
        
        valid_keys = self.load_keys()
        return api_key in valid_keys
    
    def get_keys(self) -> List[dict]:
        """Get all keys with their metadata"""
        if not self.keys_file.exists():
            return []
        
        with open(self.keys_file, 'r') as f:
            data = json.load(f)
            return data.get('keys', [])


def require_api_key(f):
    """Decorator to require API key authentication on endpoints"""
    from functools import wraps
    
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Get API key from header or query parameter
        api_key = request.headers.get('X-API-Key') or request.args.get('api_key')
        
        if not api_key:
            return jsonify({'error': 'API key required. Provide X-API-Key header or api_key query parameter'}), 401
        
        # Validate API key
        key_manager = APIKeyManager()
        if not key_manager.validate_key(api_key):
            return jsonify({'error': 'Invalid API key'}), 401
        
        return f(*args, **kwargs)
    
    return decorated_function
