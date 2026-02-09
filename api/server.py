"""
Flask Server - Main application entry point
"""
import yaml
import signal
import sys
from flask import Flask, jsonify
from pathlib import Path
from .routes import create_routes
from .vm_manager import VMManager
from .auth import require_api_key
from .request_logger import setup_request_logging


def create_app(config_path: str = "config/settings.yaml") -> Flask:
    """Create and configure Flask application"""
    app = Flask(__name__)
    
    # Load configuration
    config_file = Path(config_path)
    if not config_file.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")
    
    with open(config_file, 'r') as f:
        config = yaml.safe_load(f)
    
    # Setup request logging
    log_file = config.get('api', {}).get('log_file', 'logs/api_requests.jsonl')
    logger = setup_request_logging(app, log_file)
    
    # Register routes
    routes_bp = create_routes(config_path)
    app.register_blueprint(routes_bp, url_prefix='')
    
    # Error handlers
    @app.errorhandler(404)
    def not_found(error):
        return jsonify({'error': 'Endpoint not found'}), 404
    
    @app.errorhandler(500)
    def internal_error(error):
        return jsonify({'error': 'Internal server error'}), 500
    
    # Health check endpoint
    @app.route('/health', methods=['GET'])
    @require_api_key
    def health():
        return jsonify({'status': 'ok'}), 200
    
    # Logs endpoint (read-only, requires API key)
    @app.route('/logs', methods=['GET'])
    @require_api_key
    def get_logs():
        """Get recent API request logs"""
        from flask import request as req
        limit = req.args.get('limit', type=int, default=100)
        logs = logger.get_logs(limit=limit)
        return jsonify({
            'total': len(logs),
            'logs': logs
        }), 200
    
    return app


def main():
    """Main entry point"""
    import sys
    import argparse
    
    parser = argparse.ArgumentParser(description='VM Control API Server')
    parser.add_argument(
        '--config',
        default='config/settings.yaml',
        help='Path to configuration file'
    )
    parser.add_argument(
        '--host',
        help='Host to bind to (overrides config)'
    )
    parser.add_argument(
        '--port',
        type=int,
        help='Port to bind to (overrides config)'
    )
    
    args = parser.parse_args()
    
    # Create VM manager for shutdown cleanup
    vm_manager = VMManager(args.config)
    
    # Define shutdown handler
    def shutdown_handler(signum, frame):
        """Handle shutdown signals by stopping all running VMs"""
        print("\nShutdown signal received. Stopping all running VMs...")
        try:
            stopped_count = vm_manager.stop_all_running_vms()
            print(f"Stopped {stopped_count} VM(s)")
        except Exception as e:
            print(f"Error stopping VMs: {e}")
        finally:
            vm_manager.disconnect()
            sys.exit(0)
    
    # Register signal handlers
    signal.signal(signal.SIGINT, shutdown_handler)
    signal.signal(signal.SIGTERM, shutdown_handler)
    
    # Create app
    app = create_app(args.config)
    
    # Load config for host/port
    with open(args.config, 'r') as f:
        config = yaml.safe_load(f)
    
    host = args.host or config['api']['host']
    port = args.port or config['api']['port']
    
    print(f"Starting VM Control API server on {host}:{port}")
    print("Press Ctrl+C to stop the server (all running VMs will be stopped)")
    
    try:
        app.run(host=host, port=port, debug=False)
    except KeyboardInterrupt:
        # This should be caught by signal handler, but just in case
        shutdown_handler(None, None)


if __name__ == '__main__':
    main()
