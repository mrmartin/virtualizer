#!/usr/bin/env python3
"""
Main entry point for VM Control API
"""
import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from api.server import main

if __name__ == '__main__':
    main()
