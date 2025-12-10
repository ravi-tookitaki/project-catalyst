"""GitHub repository integration for cloning and managing repositories."""

from __future__ import annotations

import logging
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlparse

import git
from git import Repo, GitCommandError

logger = logging.getLogger(__name__)


@dataclass
class RepositoryConfig:
    """Configuration for a repository to clone."""
    name: str
    url: str
    release_branches: Optional[Dict[str, str]] = None  # env -> branch mapping (optional)
    paths: Dict[str, str] = None  # path type -> relative path mapping
    environments: Optional[List[str]] = None  # environments where this repo should be cloned (deprecated)
    env_types: Optional[List[str]] = None  # environment types where this repo should be cloned


@dataclass
class ClonedRepository:
    """Information about a successfully cloned repository."""
    name: str
    url: str
    branch: str
    local_path: Path
    commit_hash: str
    paths: Dict[str, Path]  # path type -> absolute path mapping


class GitHubRepositoryError(Exception):
    """Base exception for GitHub repository operations."""
    pass


class GitHubCloneError(GitHubRepositoryError):
    """Exception raised when repository cloning fails."""
    pass


class GitHubBranchError(GitHubRepositoryError):
    """Exception raised when branch operations fail."""
    pass


class GitHubClient:
    """Client for GitHub repository operations."""
    
    def __init__(self, token: Optional[str] = None, clone_dir: Path = Path("./repos")):
        """Initialize GitHub client.
        
        Args:
            token: GitHub personal access token for authentication
            clone_dir: Directory where repositories will be cloned
        """
        self.token = token
        self.clone_dir = Path(clone_dir)
        self.clone_dir.mkdir(exist_ok=True)
        
        # Configure git credentials if token is provided
        if self.token:
            self._configure_git_credentials()
    
    def _configure_git_credentials(self) -> None:
        """Configure git credentials for GitHub authentication."""
        try:
            logger.info("Configuring GitHub authentication with token")
            
            # Set up credential helper for GitHub
            git.Repo.init().git.config('--global', 'credential.helper', 'store')
            
            # Create credentials file with token
            credentials_path = Path.home() / '.git-credentials'
            github_cred = f"https://{self.token}@github.com\n"
            
            # Read existing credentials
            existing_creds = []
            if credentials_path.exists():
                with open(credentials_path, 'r') as f:
                    existing_creds = [line for line in f.readlines() if 'github.com' not in line]
            
            # Write credentials with GitHub token
            with open(credentials_path, 'w') as f:
                f.writelines(existing_creds)
                f.write(github_cred)
            
            credentials_path.chmod(0o600)  # Secure permissions
            logger.info("✅ GitHub credentials configured successfully")
            
            # Also set the credential helper to use the token directly
            git.Repo.init().git.config('--global', 'credential.https://github.com.username', self.token)
            git.Repo.init().git.config('--global', 'credential.https://github.com.password', '')
            
        except Exception as e:
            logger.error(f"❌ Failed to configure git credentials: {e}")
            raise
    
    def clone_repository(self, repo_config: RepositoryConfig, environment: str, env_vars: Optional[Dict[str, str]] = None) -> ClonedRepository:
        """Clone or update a repository with the appropriate branch for the environment.
        
        If the repository directory already exists, it will fetch and pull the latest changes.
        If it doesn't exist, it will clone fresh.
        
        Args:
            repo_config: Repository configuration
            environment: Target environment (dev, stage, prod, etc.)
            env_vars: Environment variables for branch overrides (optional)
            
        Returns:
            ClonedRepository with cloning/update information
            
        Raises:
            GitHubCloneError: If cloning fails
            GitHubBranchError: If branch checkout fails
        """
        # Determine target branch for environment (optional)
        # Priority: env var override -> release_branches mapping -> None (use default/current branch)
        env_vars = env_vars or {}
        repo_name_upper = repo_config.name.upper().replace('-', '_')
        branch_env_var = f"REPO_{repo_name_upper}_BRANCH"
        target_branch: Optional[str] = None

        if branch_env_var in env_vars and env_vars[branch_env_var]:
            target_branch = env_vars[branch_env_var]
            logger.debug(f"Using branch override from {branch_env_var}: {target_branch}")
        elif repo_config.release_branches and environment in repo_config.release_branches:
            target_branch = repo_config.release_branches[environment]
            logger.debug(f"Using configured branch for environment '{environment}': {target_branch}")
        else:
            logger.debug(
                f"No branch override/mapping provided for repo '{repo_config.name}'. "
                f"Will use repository's current/default branch."
            )
        repo_path = self.clone_dir / repo_config.name
        
        try:
            # Set git timeout to 30 seconds to prevent hanging
            import os
            env = os.environ.copy()
            env['GIT_HTTP_LOW_SPEED_LIMIT'] = '1000'  # bytes per second
            env['GIT_HTTP_LOW_SPEED_TIME'] = '30'     # timeout after 30 seconds
            
            # Check if repository already exists
            if repo_path.exists() and (repo_path / '.git').exists():
                logger.debug(f"Repository {repo_config.name} already exists, updating instead of cloning")
                
                try:
                    # Open existing repository
                    repo = Repo(repo_path)
                    
                    # Fetch latest changes from remote
                    logger.debug(f"Fetching latest changes for {repo_config.name}")
                    repo.remotes.origin.fetch(env=env)
                    
                    # Optionally switch branch if a target branch is specified
                    if target_branch:
                        logger.debug(f"Checking out branch '{target_branch}' for environment '{environment}'")
                        try:
                            # Try to checkout existing local branch
                            repo.git.checkout(target_branch)
                        except GitCommandError:
                            # Try to checkout remote branch
                            try:
                                repo.git.checkout('-b', target_branch, f'origin/{target_branch}')
                            except GitCommandError as e:
                                raise GitHubBranchError(
                                    f"Failed to checkout branch '{target_branch}' in repository '{repo_config.name}': {e}"
                                )
                    
                    # Pull latest changes for the current branch
                    current_branch = None
                    try:
                        current_branch = repo.active_branch.name
                    except TypeError:
                        # Detached HEAD; skip logging branch name
                        pass
                    logger.debug(
                        f"Pulling latest changes for branch '{current_branch or target_branch or 'default'}'"
                    )
                    repo.remotes.origin.pull(env=env)
                    
                    # Get current commit hash
                    commit_hash = repo.head.commit.hexsha
                    
                    # Build absolute paths for configured paths
                    absolute_paths = {}
                    for path_type, relative_path in repo_config.paths.items():
                        absolute_path = repo_path / relative_path
                        absolute_paths[path_type] = absolute_path
                    
                    # Determine reported branch name
                    reported_branch = None
                    try:
                        reported_branch = repo.active_branch.name
                    except TypeError:
                        reported_branch = target_branch or 'detached'

                    logger.info(
                        f"✅ Updated {repo_config.name} (branch: {reported_branch}, commit: {commit_hash[:8]})"
                    )
                    
                    return ClonedRepository(
                        name=repo_config.name,
                        url=repo_config.url,
                        branch=reported_branch,
                        local_path=repo_path,
                        commit_hash=commit_hash,
                        paths=absolute_paths
                    )
                    
                except Exception as e:
                    logger.warning(f"Failed to update existing repository {repo_config.name}: {e}")
                    logger.info(f"Falling back to fresh clone for {repo_config.name}")
                    # Remove corrupted repository and fall through to clone
                    shutil.rmtree(repo_path)
            
            # Clone repository fresh (either new or fallback from failed update)
            logger.debug(f"Cloning repository {repo_config.name} from {repo_config.url}")
            repo = Repo.clone_from(repo_config.url, repo_path, env=env)
            
            # Optionally checkout target branch
            if target_branch:
                logger.debug(f"Checking out branch '{target_branch}' for environment '{environment}'")
                try:
                    # Try to checkout existing branch
                    repo.git.checkout(target_branch)
                except GitCommandError:
                    # Try to checkout remote branch
                    try:
                        repo.git.checkout('-b', target_branch, f'origin/{target_branch}')
                    except GitCommandError as e:
                        raise GitHubBranchError(
                            f"Failed to checkout branch '{target_branch}' in repository '{repo_config.name}': {e}"
                        )
            
            # Get current commit hash
            commit_hash = repo.head.commit.hexsha
            
            # Build absolute paths for configured paths
            absolute_paths = {}
            for path_type, relative_path in repo_config.paths.items():
                absolute_path = repo_path / relative_path
                absolute_paths[path_type] = absolute_path
            
            # Determine reported branch name (use active branch after clone)
            reported_branch = None
            try:
                reported_branch = repo.active_branch.name
            except TypeError:
                reported_branch = target_branch or 'detached'

            logger.info(
                f"✅ Cloned {repo_config.name} (branch: {reported_branch}, commit: {commit_hash[:8]})"
            )
            
            return ClonedRepository(
                name=repo_config.name,
                url=repo_config.url,
                branch=reported_branch,
                local_path=repo_path,
                commit_hash=commit_hash,
                paths=absolute_paths
            )
            
        except GitCommandError as e:
            error_msg = f"Failed to clone/update repository '{repo_config.name}': {e}"
            logger.error(error_msg)
            raise GitHubCloneError(error_msg) from e
        except Exception as e:
            error_msg = f"Unexpected error cloning/updating repository '{repo_config.name}': {e}"
            logger.error(error_msg)
            raise GitHubCloneError(error_msg) from e
    
    def clone_repositories(self, repo_configs: List[RepositoryConfig], environment: str, env_vars: Optional[Dict[str, str]] = None) -> tuple[List[ClonedRepository], int]:
        """Clone multiple repositories for the given environment.
        
        Args:
            repo_configs: List of repository configurations
            environment: Target environment
            env_vars: Environment variables for branch overrides (optional)
            
        Returns:
            Tuple of (successfully cloned repositories, total filtered repositories count)
        """
        # Get environment type from env_vars
        env_type = env_vars.get("ENV_TYPE", "dev") if env_vars else "dev"
        logger.info(f"Environment: '{environment}', Type: '{env_type}'")
        
        # Filter repositories based on environment type (preferred) or environment (legacy)
        filtered_repos = []
        for repo_config in repo_configs:
            should_clone = False
            
            # Check env_types first (new preferred method)
            if repo_config.env_types is not None:
                if env_type in repo_config.env_types:
                    should_clone = True
                    logger.debug(f"Including repository '{repo_config.name}' - matches env_type '{env_type}'")
                else:
                    logger.debug(f"Skipping repository '{repo_config.name}' - env_type '{env_type}' not in {repo_config.env_types}")
            
            # Fall back to environments check (legacy support)
            elif repo_config.environments is not None:
                if environment in repo_config.environments:
                    should_clone = True
                    logger.debug(f"Including repository '{repo_config.name}' - matches environment '{environment}' (legacy)")
                else:
                    logger.debug(f"Skipping repository '{repo_config.name}' - environment '{environment}' not in {repo_config.environments}")
            
            # If neither env_types nor environments is specified, include by default
            else:
                should_clone = True
                logger.debug(f"Including repository '{repo_config.name}' - no filtering specified")
            
            if should_clone:
                filtered_repos.append(repo_config)
        
        logger.info(f"Cloning {len(filtered_repos)} repositories for environment '{environment}' (type: '{env_type}') - filtered from {len(repo_configs)} total")
        
        cloned_repos = []
        failed_repos = []
        
        for repo_config in filtered_repos:
            try:
                cloned_repo = self.clone_repository(repo_config, environment, env_vars)
                cloned_repos.append(cloned_repo)
            except (GitHubCloneError, GitHubBranchError) as e:
                logger.error(f"❌ Failed to clone {repo_config.name}: {e}")
                failed_repos.append(repo_config.name)
        
        logger.info(f"Repository cloning completed: {len(cloned_repos)} successful, {len(failed_repos)} failed")
        
        if failed_repos:
            logger.warning(f"Failed repositories: {', '.join(failed_repos)}")
        
        return cloned_repos, len(filtered_repos)
    
    def cleanup_repositories(self) -> None:
        """Clean up all cloned repositories."""
        if self.clone_dir.exists():
            logger.debug(f"Cleaning up repositories in {self.clone_dir}")
            shutil.rmtree(self.clone_dir)
            self.clone_dir.mkdir(exist_ok=True)


def create_github_client_from_env(env_vars: Dict[str, str]) -> GitHubClient:
    """Create GitHub client from environment variables.
    
    Args:
        env_vars: Dictionary of environment variables
        
    Returns:
        Configured GitHubClient instance
        
    Raises:
        ValueError: If GITHUB_TOKEN is missing or empty
    """
    token = env_vars.get("GITHUB_TOKEN")
    clone_dir = Path(env_vars.get("GITHUB_CLONE_DIR", "./repos"))
    
    if not token:
        logger.error("❌ GITHUB_TOKEN environment variable is missing or empty")
        logger.error("Please ensure GITHUB_TOKEN is set in your environment file")
        available_vars = [k for k in env_vars.keys() if 'GITHUB' in k.upper()]
        logger.error(f"Available GitHub-related variables: {available_vars}")
        raise ValueError("GITHUB_TOKEN environment variable is required")
    
    # Log token info (masked for security)
    token_preview = f"{token[:8]}..." if len(token) > 8 else "***"
    logger.info(f"✅ GitHub token found: {token_preview}")
    logger.info(f"📁 Clone directory: {clone_dir}")
    
    return GitHubClient(token=token, clone_dir=clone_dir)


def load_repository_configs_from_yaml(yaml_path: Path) -> List[RepositoryConfig]:
    """Load repository configurations from YAML file.
    
    Args:
        yaml_path: Path to repos.yaml file
        
    Returns:
        List of RepositoryConfig objects
    """
    import yaml
    
    try:
        with open(yaml_path, 'r') as f:
            data = yaml.safe_load(f)
        
        repo_configs = []
        for repo_data in data.get('repos', []):
            repo_config = RepositoryConfig(
                name=repo_data['name'],
                url=repo_data['url'],
                release_branches=repo_data.get('release_branches'),
                paths=repo_data.get('paths', {}),
                environments=repo_data.get('environments'),
                env_types=repo_data.get('env_types')
            )
            repo_configs.append(repo_config)
        
        logger.debug(f"Loaded {len(repo_configs)} repository configurations from {yaml_path}")
        return repo_configs
        
    except Exception as e:
        error_msg = f"Failed to load repository configurations from {yaml_path}: {e}"
        logger.error(error_msg)
        raise GitHubRepositoryError(error_msg) from e
