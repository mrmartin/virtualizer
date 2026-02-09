"""
Request Logger - Logs all API requests with details
"""
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Optional


class RequestLogger:
    """Logs API requests to a file"""
    
    def __init__(self, log_file: str = "logs/api_requests.jsonl"):
        """Initialize request logger"""
        self.log_file = Path(log_file)
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
    
    def _mask_api_key(self, api_key: Optional[str]) -> str:
        """Mask API key for logging (show first 8 and last 4 characters)"""
        if not api_key:
            return "None"
        if len(api_key) <= 12:
            return "***masked***"
        return f"{api_key[:8]}...{api_key[-4:]}"
    
    def _get_request_content(self, request) -> dict:
        """Extract request content safely"""
        content = {}
        
        # Get JSON body if available
        if request.is_json:
            try:
                content['json'] = request.get_json(silent=True) or {}
            except:
                content['json'] = {}
        
        # Get query parameters
        if request.args:
            content['query_params'] = dict(request.args)
        
        # Get form data if available
        if request.form:
            content['form'] = dict(request.form)
        
        return content
    
    def log_request(self, request, api_key: Optional[str] = None):
        """Log an API request"""
        from flask import request as flask_request
        
        # Get client IP address
        origin_ip = request.environ.get('HTTP_X_FORWARDED_FOR', request.environ.get('REMOTE_ADDR', 'unknown'))
        # Handle multiple IPs in X-Forwarded-For header
        if ',' in origin_ip:
            origin_ip = origin_ip.split(',')[0].strip()
        
        # Mask API key
        masked_key = self._mask_api_key(api_key)
        
        # Build log entry
        log_entry = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "api_key": masked_key,
            "origin_ip": origin_ip,
            "method": request.method,
            "endpoint": request.path,
            "full_url": request.url,
            "content": self._get_request_content(request),
            "user_agent": request.headers.get('User-Agent', 'unknown'),
        }
        
        # Write as JSON line (JSONL format)
        with open(self.log_file, 'a') as f:
            f.write(json.dumps(log_entry) + '\n')
    
    def get_logs(self, limit: Optional[int] = None) -> list:
        """Read recent log entries"""
        if not self.log_file.exists():
            return []
        
        logs = []
        with open(self.log_file, 'r') as f:
            for line in f:
                if line.strip():
                    try:
                        logs.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        
        # Return most recent first
        logs.reverse()
        
        if limit:
            return logs[:limit]
        return logs
    
    def clear_logs(self):
        """Clear all logs"""
        if self.log_file.exists():
            self.log_file.unlink()


def setup_request_logging(app, log_file: str = "logs/api_requests.jsonl"):
    """Setup request logging middleware for Flask app"""
    logger = RequestLogger(log_file)
    
    @app.before_request
    def log_request():
        """Log each request before processing"""
        from flask import request
        
        # Skip logging for static files and health checks if desired
        if request.path.startswith('/static'):
            return
        
        # Extract API key from header or query param
        api_key = request.headers.get('X-API-Key') or request.args.get('api_key')
        
        # Log the request
        logger.log_request(request, api_key)
    
    return logger
