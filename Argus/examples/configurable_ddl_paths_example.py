#!/usr/bin/env python3
"""
Example demonstrating configurable DDL base paths functionality in Argus Environment Checker.

This example shows how to:
1. Configure multiple DDL base paths in rules.yaml
2. Use the rules configuration loader
3. Demonstrate DDL discovery across multiple base paths
4. Show fallback to legacy paths when needed

Run this example from the project root:
    python examples/configurable_ddl_paths_example.py
"""

import logging
import sys
from pathlib import Path

# Add the src directory to Python path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from argus_env_checker.common.rules import load_rules_config, get_ddl_base_paths
from argus_env_checker.checks.ddl_validation import DDLFileParser

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def demonstrate_rules_config_loading():
    """Demonstrate loading rules configuration and accessing DDL base paths."""
    print("=" * 80)
    print("CONFIGURABLE DDL BASE PATHS EXAMPLE")
    print("=" * 80)
    
    try:
        # Load rules configuration
        rules_config_path = Path("configs/rules.yaml")
        print(f"\n1. Loading rules configuration from: {rules_config_path}")
        
        if not rules_config_path.exists():
            print(f"❌ Rules configuration file not found: {rules_config_path}")
            return False
        
        rules_config = load_rules_config(rules_config_path)
        print("✅ Rules configuration loaded successfully")
        
        # Display configured DDL base paths
        print(f"\n2. Configured DDL Base Paths:")
        print(f"   MySQL paths: {rules_config.schema.ddl_base_paths.mysql}")
        print(f"   Scylla paths: {rules_config.schema.ddl_base_paths.scylla}")
        
        # Demonstrate get_ddl_base_paths utility function
        print(f"\n3. Using get_ddl_base_paths utility:")
        mysql_paths = get_ddl_base_paths("mysql", rules_config)
        scylla_paths = get_ddl_base_paths("scylla", rules_config)
        print(f"   MySQL base paths: {mysql_paths}")
        print(f"   Scylla base paths: {scylla_paths}")
        
        return True
        
    except Exception as e:
        print(f"❌ Failed to load rules configuration: {e}")
        return False


def demonstrate_multiple_path_search():
    """Demonstrate DDL file discovery across multiple base paths."""
    print(f"\n4. Demonstrating Multiple Path Search:")
    
    # Create a mock repository structure for demonstration
    demo_repo_path = Path("demo_repository")
    
    try:
        # Create demo directory structure
        demo_repo_path.mkdir(exist_ok=True)
        
        # Create different DDL directory structures
        mysql_paths = [
            demo_repo_path / "database/mysql/schema",
            demo_repo_path / "db/mysql/ddl",
            demo_repo_path / "sql/mysql"
        ]
        
        scylla_paths = [
            demo_repo_path / "database/scylla/schema", 
            demo_repo_path / "db/scylla/ddl",
            demo_repo_path / "cql"
        ]
        
        # Create directories and sample DDL files
        for i, path in enumerate(mysql_paths):
            path.mkdir(parents=True, exist_ok=True)
            sample_ddl = path / f"sample_table_{i+1}.sql"
            sample_ddl.write_text(f"""
-- Sample MySQL DDL file {i+1}
CREATE TABLE sample_table_{i+1} (
    id INT PRIMARY KEY AUTO_INCREMENT,
    name VARCHAR(100) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_sample_table_{i+1}_name ON sample_table_{i+1} (name);
""")
        
        for i, path in enumerate(scylla_paths):
            path.mkdir(parents=True, exist_ok=True)
            sample_ddl = path / f"scylla_table_{i+1}.sql"
            sample_ddl.write_text(f"""
-- Sample Scylla DDL file {i+1}
CREATE TABLE scylla_table_{i+1} (
    id UUID PRIMARY KEY,
    name TEXT,
    created_at TIMESTAMP
);

CREATE INDEX ON scylla_table_{i+1} (name);
""")
        
        print(f"   Created demo repository structure at: {demo_repo_path}")
        
        # Demonstrate multi-path DDL discovery
        mysql_base_paths = ["database/mysql/schema", "db/mysql/ddl", "sql/mysql"]
        scylla_base_paths = ["database/scylla/schema", "db/scylla/ddl", "cql"]
        
        print(f"\n   Searching MySQL DDL files across paths: {mysql_base_paths}")
        mysql_ddl_map = DDLFileParser.parse_sql_files_from_multiple_paths(
            demo_repo_path, mysql_base_paths
        )
        print(f"   Found {len(mysql_ddl_map)} MySQL table definitions:")
        for table_name in mysql_ddl_map.keys():
            print(f"     - {table_name}")
        
        print(f"\n   Searching Scylla DDL files across paths: {scylla_base_paths}")
        scylla_ddl_map = DDLFileParser.parse_sql_files_from_multiple_paths(
            demo_repo_path, scylla_base_paths
        )
        print(f"   Found {len(scylla_ddl_map)} Scylla table definitions:")
        for table_name in scylla_ddl_map.keys():
            print(f"     - {table_name}")
        
        return True
        
    except Exception as e:
        print(f"❌ Failed to demonstrate multiple path search: {e}")
        return False
    
    finally:
        # Clean up demo directory
        try:
            import shutil
            if demo_repo_path.exists():
                shutil.rmtree(demo_repo_path)
                print(f"   Cleaned up demo repository: {demo_repo_path}")
        except Exception as e:
            print(f"   Warning: Failed to clean up demo repository: {e}")


def demonstrate_fallback_behavior():
    """Demonstrate fallback to legacy paths when no files found in configured paths."""
    print(f"\n5. Demonstrating Fallback Behavior:")
    
    # Test with non-existent paths
    non_existent_paths = ["non/existent/path1", "non/existent/path2"]
    demo_repo_path = Path("empty_repository")
    
    try:
        demo_repo_path.mkdir(exist_ok=True)
        
        print(f"   Searching non-existent paths: {non_existent_paths}")
        ddl_map = DDLFileParser.parse_sql_files_from_multiple_paths(
            demo_repo_path, non_existent_paths
        )
        print(f"   Result: Found {len(ddl_map)} table definitions (expected 0)")
        
        if len(ddl_map) == 0:
            print("   ✅ Correctly handled non-existent paths")
        else:
            print("   ❌ Unexpected results from non-existent paths")
        
        return True
        
    except Exception as e:
        print(f"❌ Failed to demonstrate fallback behavior: {e}")
        return False
    
    finally:
        # Clean up demo directory
        try:
            import shutil
            if demo_repo_path.exists():
                shutil.rmtree(demo_repo_path)
        except Exception:
            pass


def main():
    """Main example execution."""
    print("Starting Configurable DDL Base Paths Example...")
    
    success_count = 0
    total_tests = 4
    
    # Test 1: Rules configuration loading
    if demonstrate_rules_config_loading():
        success_count += 1
    
    # Test 2: Multiple path search
    if demonstrate_multiple_path_search():
        success_count += 1
    
    # Test 3: Fallback behavior
    if demonstrate_fallback_behavior():
        success_count += 1
    
    # Test 4: Integration with get_ddl_base_paths
    try:
        print(f"\n6. Testing get_ddl_base_paths with defaults:")
        mysql_paths = get_ddl_base_paths("mysql")  # Should load from default config
        scylla_paths = get_ddl_base_paths("scylla")  # Should load from default config
        print(f"   Default MySQL paths: {mysql_paths}")
        print(f"   Default Scylla paths: {scylla_paths}")
        print("   ✅ Successfully loaded default DDL base paths")
        success_count += 1
    except Exception as e:
        print(f"   ❌ Failed to load default DDL base paths: {e}")
    
    # Summary
    print(f"\n" + "=" * 80)
    print(f"EXAMPLE SUMMARY")
    print(f"=" * 80)
    print(f"Tests passed: {success_count}/{total_tests}")
    
    if success_count == total_tests:
        print("🎉 All tests passed! Configurable DDL base paths are working correctly.")
        return 0
    else:
        print("⚠️  Some tests failed. Please check the implementation.")
        return 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
