"""Example usage of DDL validation functionality."""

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
    create_github_client_from_env,
    load_repository_configs_from_yaml,
)
from argus_env_checker.checks import validate_ddl


def main():
    """Example of DDL validation usage."""
    print("=== DDL Validation Example ===\n")
    
    # Load environment variables
    env_file = Path("envs/dev.env")  # Adjust path as needed
    if not env_file.exists():
        print(f"Environment file not found: {env_file}")
        print("Please create an environment file with database connection details.")
        return
    
    load_dotenv(env_file)
    env_vars = dict(os.environ)
    
    print(f"Loaded environment: {env_vars.get('ENV_NAME', 'unknown')}")
    
    # Load repository configurations
    repos_config_path = Path("configs/repos.yaml")
    if not repos_config_path.exists():
        print(f"Repository configuration not found: {repos_config_path}")
        return
    
    repo_configs = load_repository_configs_from_yaml(repos_config_path)
    
    # Clone repositories
    print("\n1. Cloning repositories...")
    github_client = create_github_client_from_env(env_vars)
    environment = env_vars.get("ENV_NAME", "dev")
    cloned_repos, _ = github_client.clone_repositories(repo_configs, environment, env_vars)
    
    print(f"Cloned {len(cloned_repos)} repositories")
    
    # Example 1: MySQL DDL Validation
    print("\n2. MySQL DDL Validation Example")
    print("-" * 40)
    
    try:
        # Find AMLS repository for MySQL validation
        amls_repo = next((repo for repo in cloned_repos if repo.name == "amls"), None)
        if amls_repo:
            mysql_client = create_mysql_client_from_env(env_vars, "MYSQL")
            
            with mysql_client:
                print(f"Validating MySQL database: {env_vars.get('MYSQL_DATABASE')}")
                print(f"Against repository: {amls_repo.name}")
                print(f"DDL path: {amls_repo.paths.get('ddl_mysql', 'N/A')}")
                
                validation_result = validate_ddl(
                    db_client=mysql_client,
                    database_name="Primary MySQL",
                    database_type="mysql",
                    repository=amls_repo,
                    ddl_path_key="ddl_mysql"
                )
                
                print_validation_results(validation_result)
        else:
            print("AMLS repository not found - skipping MySQL validation")
            
    except Exception as e:
        print(f"MySQL validation failed: {e}")
    
    # Example 2: Scylla DDL Validation
    print("\n3. Scylla DDL Validation Example")
    print("-" * 40)
    
    try:
        # Find AMLS repository for Scylla validation
        amls_repo = next((repo for repo in cloned_repos if repo.name == "amls"), None)
        if amls_repo:
            scylla_client = create_scylla_client_from_env(env_vars, "SCYLLA")
            
            with scylla_client:
                print(f"Validating Scylla keyspace: {env_vars.get('SCYLLA_KEYSPACE')}")
                print(f"Against repository: {amls_repo.name}")
                print(f"DDL path: {amls_repo.paths.get('ddl_scylla', 'N/A')}")
                
                validation_result = validate_ddl(
                    db_client=scylla_client,
                    database_name="Scylla",
                    database_type="scylla",
                    repository=amls_repo,
                    ddl_path_key="ddl_scylla"
                )
                
                print_validation_results(validation_result)
        else:
            print("AMLS repository not found - skipping Scylla validation")
            
    except Exception as e:
        print(f"Scylla validation failed: {e}")
    
    # Demonstrate enhanced parsing capabilities
    demonstrate_enhanced_parsing()


def print_validation_results(result):
    """Print DDL validation results in a readable format."""
    print(f"\nValidation Results for {result.database_name}:")
    print(f"  Database Type: {result.database_type}")
    print(f"  Repository: {result.repository_name}")
    print(f"  Tables in Database: {result.total_tables_db}")
    print(f"  Tables in Repository: {result.total_tables_repo}")
    print(f"  Matching Tables: {result.matching_tables}")
    
    if result.success:
        print("  Status: ✅ SUCCESS - All schemas match!")
        print("  Note: Repository DDL includes complete table definitions with indexes and constraints")
    else:
        print("  Status: ❌ FAILED - Schema differences found")
        print("  Note: Comparison includes CREATE TABLE, indexes, constraints, and related statements")
        
        if result.differences:
            print(f"\n  Schema Differences ({len(result.differences)}):")
            for i, diff in enumerate(result.differences, 1):
                print(f"    {i}. {diff.table_name}: {diff.description}")
                
                # Show DDL snippets for schema mismatches
                if diff.difference_type == 'schema_mismatch':
                    if diff.db_ddl:
                        print(f"       Database DDL: {diff.db_ddl[:150]}...")
                    if diff.repo_ddl:
                        print(f"       Repository DDL (complete): {diff.repo_ddl[:150]}...")
                        # Count statements in repository DDL
                        stmt_count = diff.repo_ddl.count(';')
                        print(f"       Repository contains {stmt_count} related statements for this table")
        
        if result.errors:
            print(f"\n  Errors ({len(result.errors)}):")
            for i, error in enumerate(result.errors, 1):
                print(f"    {i}. {error}")


def demonstrate_enhanced_parsing():
    """Demonstrate the enhanced DDL parsing capabilities."""
    print("\n4. Enhanced DDL Parsing Demonstration")
    print("-" * 50)
    
    print("The enhanced DDL parser now:")
    print("✅ Only processes .sql files containing CREATE TABLE statements")
    print("✅ Extracts complete table definitions including:")
    print("   - CREATE TABLE statements")
    print("   - CREATE INDEX statements (including UNIQUE indexes)")
    print("   - ALTER TABLE statements (constraints, modifications)")
    print("   - Foreign key constraints (ADD CONSTRAINT, ADD FOREIGN KEY)")
    print("   - Primary key constraints (ADD PRIMARY KEY)")
    print("   - Unique constraints (ADD UNIQUE)")
    print("✅ Groups all related statements by table name")
    print("✅ Builds comprehensive DDL for accurate schema comparison")
    
    print("\nExample of what gets captured for a table 'users':")
    print("```sql")
    print("CREATE TABLE users (")
    print("    id INT PRIMARY KEY,")
    print("    email VARCHAR(255) NOT NULL")
    print(");")
    print("")
    print("CREATE UNIQUE INDEX idx_users_email ON users(email);")
    print("")
    print("ALTER TABLE users ADD CONSTRAINT fk_users_profile")
    print("    FOREIGN KEY (profile_id) REFERENCES profiles(id);")
    print("```")
    print("All these statements would be grouped together as the complete DDL for 'users' table.")


if __name__ == "__main__":
    main()
