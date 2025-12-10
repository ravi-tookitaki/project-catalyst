#!/usr/bin/env python3
"""Example script demonstrating database connectivity for MySQL and Scylla."""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from dotenv import load_dotenv

from argus_env_checker.integrations import (
    create_mysql_client_from_env,
    create_scylla_client_from_env,
)


def test_mysql_connections(env_vars: dict[str, str]) -> None:
    """Test MySQL database connections."""
    print("=== Testing MySQL Connections ===")
    
    # Test primary MySQL connection
    try:
        print("Testing primary MySQL connection...")
        mysql_client = create_mysql_client_from_env(env_vars, "MYSQL")
        
        with mysql_client:
            if mysql_client.test_connection():
                print("✅ Primary MySQL connection successful")
                
                # Get tables
                tables = mysql_client.get_tables()
                print(f"Found {len(tables)} tables:")
                for table in tables[:5]:  # Show first 5 tables
                    print(f"  - {table.name}")
                
                if tables:
                    # Get schema for first table
                    schema = mysql_client.get_table_schema(tables[0].name)
                    print(f"Schema for {tables[0].name}:")
                    for col in schema[:3]:  # Show first 3 columns
                        print(f"  - {col.name}: {col.data_type} (PK: {col.is_primary_key})")
            else:
                print("❌ Primary MySQL connection test failed")
                
    except ConnectionError as e:
        print(f"❌ Primary MySQL connection failed: {e}")
    except Exception as e:
        print(f"❌ Primary MySQL error: {e}")
    
    # Test secondary MySQL connection if configured
    if "MYSQL2_HOST" in env_vars:
        try:
            print("\nTesting secondary MySQL connection...")
            mysql2_client = create_mysql_client_from_env(env_vars, "MYSQL2")
            
            with mysql2_client:
                if mysql2_client.test_connection():
                    print("✅ Secondary MySQL connection successful")
                    tables = mysql2_client.get_tables()
                    print(f"Found {len(tables)} tables in secondary database")
                else:
                    print("❌ Secondary MySQL connection test failed")
                    
        except ConnectionError as e:
            print(f"❌ Secondary MySQL connection failed: {e}")
        except Exception as e:
            print(f"❌ Secondary MySQL error: {e}")


def test_scylla_connection(env_vars: dict[str, str]) -> None:
    """Test Scylla database connection."""
    print("\n=== Testing Scylla Connection ===")
    
    try:
        print("Testing Scylla connection...")
        scylla_client = create_scylla_client_from_env(env_vars, "SCYLLA")
        
        with scylla_client:
            if scylla_client.test_connection():
                print("✅ Scylla connection successful")
                
                # Get tables
                tables = scylla_client.get_tables()
                print(f"Found {len(tables)} tables:")
                for table in tables[:5]:  # Show first 5 tables
                    print(f"  - {table.name}")
                
                if tables:
                    # Get schema for first table
                    schema = scylla_client.get_table_schema(tables[0].name)
                    print(f"Schema for {tables[0].name}:")
                    for col in schema[:3]:  # Show first 3 columns
                        print(f"  - {col.name}: {col.data_type} (PK: {col.is_primary_key})")
            else:
                print("❌ Scylla connection test failed")
                
    except ConnectionError as e:
        print(f"❌ Scylla connection failed: {e}")
    except Exception as e:
        print(f"❌ Scylla error: {e}")


def main():
    """Main function to test database connections."""
    # Load environment variables
    env_file = Path(__file__).parent.parent / "envs" / "dev.env"
    
    if not env_file.exists():
        print(f"Environment file not found: {env_file}")
        print("Please create an environment file based on .env.example")
        return
    
    load_dotenv(env_file)
    env_vars = dict(os.environ)
    
    print(f"Loading environment from: {env_file}")
    print(f"Environment: {env_vars.get('ENV_NAME', 'unknown')}")
    
    # Test database connections
    test_mysql_connections(env_vars)
    test_scylla_connection(env_vars)
    
    print("\n=== Database Connectivity Test Complete ===")


if __name__ == "__main__":
    main()
