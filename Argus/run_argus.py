#!/usr/bin/env python3
"""CLI entry point for Argus Environment Checker."""

import argparse
import logging
import sys
from pathlib import Path

# Add src to Python path
src_path = Path(__file__).parent / "src"
sys.path.insert(0, str(src_path))

from argus_env_checker.main import main

def setup_logging(log_level: str) -> None:
    """Setup logging configuration."""
    level = getattr(logging, log_level.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Argus Environment Checker")
    parser.add_argument("env_file", help="Path to environment file (e.g., envs/dev.env)")
    parser.add_argument(
        "--log-level", 
        choices=["DEBUG", "INFO", "WARNING", "ERROR"], 
        default="INFO",
        help="Set logging level (default: INFO)"
    )
    
    args = parser.parse_args()
    
    # Setup logging with specified level
    setup_logging(args.log_level)
    
    # Run main workflow
    exit_code = main(args.env_file)
    sys.exit(exit_code)
