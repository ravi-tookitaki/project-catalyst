#!/usr/bin/env python3
"""Example usage of GitHub integration for repository cloning."""

import os
import sys
from pathlib import Path

# Add src to Python path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from dotenv import load_dotenv
from argus_env_checker.integrations import (
    create_github_client_from_env,
    load_repository_configs_from_yaml
)


def main():
    """Demonstrate GitHub repository integration."""
    print("🔧 GitHub Integration Example")
    print("=" * 50)
    
    # Load environment variables
    env_file = Path("envs/dev.env")  # Adjust path as needed
    if not env_file.exists():
        print(f"❌ Environment file not found: {env_file}")
        print("   Create an environment file with GITHUB_TOKEN configured")
        return
    
    load_dotenv(env_file)
    env_vars = dict(os.environ)
    
    # Check GitHub token
    if "GITHUB_TOKEN" not in env_vars:
        print("⚠️  GITHUB_TOKEN not configured - repository download may fail for private repos")
    
    try:
        # Load repository configurations
        repos_config_path = Path("configs/repos.yaml")
        if not repos_config_path.exists():
            print(f"❌ Repository configuration not found: {repos_config_path}")
            return
        
        print(f"📋 Loading repository configurations from {repos_config_path}")
        repo_configs = load_repository_configs_from_yaml(repos_config_path)
        print(f"   Found {len(repo_configs)} repositories configured")
        
        # Create GitHub client
        print("🔗 Creating GitHub client...")
        github_client = create_github_client_from_env(env_vars)
        
        # Get environment name
        environment = env_vars.get("ENV_NAME", "dev")
        print(f"🌍 Target environment: {environment}")
        
        # Clone repositories
        print(f"📥 Cloning repositories for environment '{environment}'...")
        cloned_repos = github_client.clone_repositories(repo_configs, environment)
        
        # Display results
        print(f"\n✅ Repository cloning completed!")
        print(f"   Successfully cloned: {len(cloned_repos)}/{len(repo_configs)} repositories")
        
        for repo in cloned_repos:
            print(f"\n📁 {repo.name}")
            print(f"   Branch: {repo.branch}")
            print(f"   Commit: {repo.commit_hash[:8]}")
            print(f"   Path: {repo.local_path}")
            
            # Show configured paths
            if repo.paths:
                print("   Configured paths:")
                for path_type, path in repo.paths.items():
                    exists = "✅" if path.exists() else "❌"
                    print(f"     {path_type}: {path} {exists}")
        
        print(f"\n🎉 GitHub integration example completed successfully!")
        
    except Exception as e:
        print(f"❌ Error: {e}")
        return 1
    
    return 0


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
