"""Main workflow orchestrator for Argus Environment Checker."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional
import sys
import difflib

from dotenv import load_dotenv

# Suppress noisy Cassandra driver logs - only show errors
logging.getLogger('cassandra').setLevel(logging.ERROR)
logging.getLogger('cassandra.cluster').setLevel(logging.ERROR)
logging.getLogger('cassandra.policies').setLevel(logging.ERROR)
logging.getLogger('cassandra.pool').setLevel(logging.ERROR)
logging.getLogger('cassandra.connection').setLevel(logging.ERROR)

from .integrations import (
    create_github_client_from_env,
    create_mysql_client_from_env,
    create_scylla_client_from_env,
    load_repository_configs_from_yaml,
)
from .checks import validate_ddl, DDLValidationResult, DDLDifference, DDLComparator
from .checks.seed_data_sql import scan_seed_data_in_repo
from .common.rules import load_rules_config, get_ddl_base_paths


class StageStatus(Enum):
    """Status of a workflow stage."""
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    BLOCKED = "blocked"


@dataclass
class StageResult:
    """Result of a workflow stage execution."""
    stage_name: str
    status: StageStatus
    success_count: int = 0
    failure_count: int = 0
    failures: List[str] = field(default_factory=list)
    details: Dict[str, str] = field(default_factory=dict)


@dataclass
class WorkflowConfig:
    """Configuration for the workflow execution."""
    env_file: Path
    continue_on_failure: bool = True
    log_level: str = "INFO"


class ArgusWorkflow:
    """Main workflow orchestrator for environment checking."""
    
    def __init__(self, config: WorkflowConfig):
        self.config = config
        self.env_vars: Dict[str, str] = {}
        self.stage_results: List[StageResult] = []
        self.logger = self._setup_logging()
    
    def _setup_logging(self) -> logging.Logger:
        """Setup logging configuration."""
        logging.basicConfig(
            level=getattr(logging, self.config.log_level.upper()),
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.StreamHandler(sys.stdout),
                logging.FileHandler('argus_workflow.log')
            ]
        )
        return logging.getLogger(__name__)
    
    def load_environment(self) -> bool:
        """Load environment variables from the specified file."""
        try:
            if not self.config.env_file.exists():
                self.logger.error(f"Environment file not found: {self.config.env_file}")
                return False
            
            load_dotenv(self.config.env_file)
            self.env_vars = dict(os.environ)
            
            env_name = self.env_vars.get('ENV_NAME', 'unknown')
            self.logger.info(f"Loaded environment: {env_name} from {self.config.env_file}")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to load environment file: {e}")
            return False
    
    def run_connectivity_tests(self) -> StageResult:
        """Run database connectivity tests for all configured databases."""
        stage_name = "Database Connectivity Tests"
        self.logger.info(f"Starting stage: {stage_name}")
        
        result = StageResult(stage_name=stage_name, status=StageStatus.RUNNING)
        
        # Test MySQL primary connection
        self._test_mysql_connection(result, "MYSQL", "Primary MySQL")
        
        # Test MySQL secondary connection if configured
        if "MYSQL2_HOST" in self.env_vars:
            self._test_mysql_connection(result, "MYSQL2", "Secondary MySQL")
        else:
            self.logger.info("Secondary MySQL not configured, skipping")
        
        # Test Scylla connection
        self._test_scylla_connection(result)
        
        # Determine overall stage status
        if result.failure_count == 0:
            result.status = StageStatus.SUCCESS
            self.logger.info(f"✅ {stage_name} completed successfully")
        else:
            result.status = StageStatus.FAILED
            self.logger.error(f"❌ {stage_name} completed with {result.failure_count} failures")
        
        self.stage_results.append(result)
        return result
    
    def _test_mysql_connection(self, result: StageResult, prefix: str, description: str) -> None:
        """Test a MySQL connection with the given prefix."""
        try:
            self.logger.debug(f"Testing {description} connection...")
            
            # Check required environment variables
            required_vars = [f"{prefix}_HOST", f"{prefix}_PORT", f"{prefix}_USER", f"{prefix}_DATABASE"]
            missing_vars = [var for var in required_vars if var not in self.env_vars]
            
            if missing_vars:
                error_msg = f"{description}: Missing required environment variables: {missing_vars}"
                self.logger.error(error_msg)
                result.failures.append(error_msg)
                result.failure_count += 1
                return
            
            # Create and test connection
            mysql_client = create_mysql_client_from_env(self.env_vars, prefix)
            
            with mysql_client:
                if mysql_client.test_connection():
                    self.logger.info(f"✅ {description} connection successful")
                    
                    # Get additional details
                    tables = mysql_client.get_tables()
                    result.details[f"{prefix.lower()}_tables"] = str(len(tables))
                    result.details[f"{prefix.lower()}_database"] = self.env_vars[f"{prefix}_DATABASE"]
                    result.details[f"{prefix.lower()}_host"] = self.env_vars[f"{prefix}_HOST"]
                    
                    result.success_count += 1
                    self.logger.debug(f"  Database: {self.env_vars[f'{prefix}_DATABASE']}")
                    self.logger.debug(f"  Tables found: {len(tables)}")
                else:
                    error_msg = f"{description}: Connection test query failed"
                    self.logger.error(f"❌ {error_msg}")
                    result.failures.append(error_msg)
                    result.failure_count += 1
                    
        except ConnectionError as e:
            error_msg = f"{description}: Connection failed - {e}"
            self.logger.error(f"❌ {error_msg}")
            result.failures.append(error_msg)
            result.failure_count += 1
            
        except Exception as e:
            error_msg = f"{description}: Unexpected error - {e}"
            self.logger.error(f"❌ {error_msg}")
            result.failures.append(error_msg)
            result.failure_count += 1
    
    def _test_scylla_connection(self, result: StageResult) -> None:
        """Test Scylla database connection."""
        try:
            self.logger.debug("Testing Scylla connection...")
            
            # Check required environment variables
            required_vars = ["SCYLLA_CONTACT_POINTS", "SCYLLA_PORT", "SCYLLA_KEYSPACE"]
            missing_vars = [var for var in required_vars if var not in self.env_vars]
            
            if missing_vars:
                error_msg = f"Scylla: Missing required environment variables: {missing_vars}"
                self.logger.error(error_msg)
                result.failures.append(error_msg)
                result.failure_count += 1
                return
            
            # Create and test connection
            scylla_client = create_scylla_client_from_env(self.env_vars, "SCYLLA")
            
            with scylla_client:
                if scylla_client.test_connection():
                    self.logger.info("✅ Scylla connection successful")
                    
                    # Get additional details
                    tables = scylla_client.get_tables()
                    result.details["scylla_tables"] = str(len(tables))
                    result.details["scylla_keyspace"] = self.env_vars["SCYLLA_KEYSPACE"]
                    result.details["scylla_host"] = self.env_vars["SCYLLA_CONTACT_POINTS"]
                    
                    result.success_count += 1
                    self.logger.debug(f"  Keyspace: {self.env_vars['SCYLLA_KEYSPACE']}")
                    self.logger.debug(f"  Tables found: {len(tables)}")
                else:
                    error_msg = "Scylla: Connection test query failed"
                    self.logger.error(f"❌ {error_msg}")
                    result.failures.append(error_msg)
                    result.failure_count += 1
                    
        except ConnectionError as e:
            error_msg = f"Scylla: Connection failed - {e}"
            self.logger.error(f"❌ {error_msg}")
            result.failures.append(error_msg)
            result.failure_count += 1
            
        except Exception as e:
            error_msg = f"Scylla: Unexpected error - {e}"
            self.logger.error(f"❌ {error_msg}")
            result.failures.append(error_msg)
            result.failure_count += 1
    
    def run_repository_download(self) -> StageResult:
        """Download GitHub repositories for the current environment."""
        stage_name = "Repository Download"
        self.logger.info(f"Starting stage: {stage_name}")
        
        result = StageResult(stage_name, StageStatus.RUNNING)
        
        try:
            # Check if a GitHub token is configured
            if "GITHUB_TOKEN" not in self.env_vars:
                self.logger.warning("GITHUB_TOKEN not configured - repository download may fail for private repos")
            
            # Load repository configurations
            repos_config_path = Path("configs/repos.yaml")
            if not repos_config_path.exists():
                error_msg = f"Repository configuration file not found: {repos_config_path}"
                self.logger.error(f"❌ {error_msg}")
                result.failures.append(error_msg)
                result.failure_count += 1
                result.status = StageStatus.FAILED
                self.stage_results.append(result)
                return result
            
            # Load repository configurations from YAML
            repo_configs = load_repository_configs_from_yaml(repos_config_path)
            if not repo_configs:
                self.logger.warning("No repositories configured in repos.yaml")
                result.status = StageStatus.SUCCESS
                self.logger.info("✅ Repository Download - No repositories to download")
                self.stage_results.append(result)
                return result
            
            # Create a GitHub client
            github_client = create_github_client_from_env(self.env_vars)
            
            # Get an environment name for branch selection
            environment = self.env_vars.get("ENV_NAME", "dev")
            
            # Clone repositories
            self.logger.debug(f"Downloading {len(repo_configs)} repositories for environment: {environment}")
            cloned_repos, filtered_repo_count = github_client.clone_repositories(repo_configs, environment, self.env_vars)
            
            # Update result with details
            result.details["environment"] = environment
            result.details["total_repos"] = str(len(repo_configs))
            result.details["filtered_repos"] = str(filtered_repo_count)
            result.details["successful_repos"] = str(len(cloned_repos))
            result.details["failed_repos"] = str(filtered_repo_count - len(cloned_repos))
            
            # Add repository details
            for cloned_repo in cloned_repos:
                result.details[f"repo_{cloned_repo.name}_branch"] = cloned_repo.branch
                result.details[f"repo_{cloned_repo.name}_commit"] = cloned_repo.commit_hash[:8]
            
            # Determine stage status based on filtered repository count
            if len(cloned_repos) == filtered_repo_count:
                result.status = StageStatus.SUCCESS
                result.success_count = len(cloned_repos)
                self.logger.info(f"✅ Repository Download completed successfully")
            elif len(cloned_repos) > 0:
                result.status = StageStatus.SUCCESS  # Partial success is still success
                result.success_count = len(cloned_repos)
                result.failure_count = filtered_repo_count - len(cloned_repos)
                self.logger.warning(f"⚠️ Repository Download completed with {result.failure_count} failures")
            else:
                result.status = StageStatus.FAILED
                result.failure_count = len(repo_configs)
                error_msg = "All repository downloads failed"
                result.failures.append(error_msg)
                self.logger.error(f"❌ Repository Download failed - {error_msg}")
            
        except Exception as e:
            error_msg = f"Repository Download: Unexpected error - {e}"
            self.logger.error(f"❌ {error_msg}")
            result.failures.append(error_msg)
            result.failure_count += 1
            result.status = StageStatus.FAILED
        
        self.stage_results.append(result)
        return result
    
    def run_schema_validation(self) -> StageResult:
        """Run DDL schema validation against repository DDL files using configurable base paths."""
        stage_name = "DDL Schema Validation"
        
        # Check if connectivity tests passed
        connectivity_result = next((r for r in self.stage_results if "Connectivity" in r.stage_name), None)
        if connectivity_result and connectivity_result.status == StageStatus.FAILED:
            self.logger.warning(f"Blocking {stage_name} due to connectivity failures")
            result = StageResult(stage_name=stage_name, status=StageStatus.BLOCKED)
            result.failures.append("Blocked due to connectivity test failures")
            self.stage_results.append(result)
            return result
        
        # Check if repository download succeeded
        repo_result = next((r for r in self.stage_results if "Repository" in r.stage_name), None)
        if repo_result and repo_result.status == StageStatus.FAILED:
            self.logger.warning(f"Blocking {stage_name} due to repository download failures")
            result = StageResult(stage_name=stage_name, status=StageStatus.BLOCKED)
            result.failures.append("Blocked due to repository download failures")
            self.stage_results.append(result)
            return result
        
        self.logger.info(f"Starting stage: {stage_name}")
        result = StageResult(stage_name=stage_name, status=StageStatus.RUNNING)
        
        try:
            # Load rules configuration for DDL base paths
            rules_config = None
            try:
                rules_config_path = Path("configs/rules.yaml")
                rules_config = load_rules_config(rules_config_path)
                self.logger.info("Loaded rules configuration for configurable DDL base paths")
            except Exception as e:
                self.logger.warning(f"Failed to load rules configuration, using legacy paths: {e}")
            
            # Get cloned repositories
            cloned_repos = self._get_cloned_repositories()
            if not cloned_repos:
                result.status = StageStatus.FAILED
                result.failures.append("No cloned repositories available for DDL validation")
                self.stage_results.append(result)
                return result
            
            # Validate MySQL1 (AMLS) DDL
            self._validate_mysql_ddl(result, "MYSQL", "Primary MySQL (AMLS)", "amls", cloned_repos, rules_config)
            
            # Validate MySQL2 (TDSS) DDL if configured
            if "MYSQL2_HOST" in self.env_vars:
                self._validate_mysql_ddl(result, "MYSQL2", "Secondary MySQL (TDSS)", "tdss", cloned_repos, rules_config)
            else:
                self.logger.info("Secondary MySQL not configured, skipping DDL validation")
            
            # Validate Scylla (AMLS) DDL
            self._validate_scylla_ddl(result, "amls", cloned_repos, rules_config)
            
            # Determine overall stage status
            if result.failure_count == 0:
                result.status = StageStatus.SUCCESS
                self.logger.info(f"✅ {stage_name} completed successfully")
            else:
                result.status = StageStatus.FAILED
                self.logger.error(f"❌ {stage_name} completed with {result.failure_count} failures")
        
        except Exception as e:
            error_msg = f"{stage_name}: Unexpected error - {e}"
            self.logger.error(f"❌ {error_msg}")
            result.failures.append(error_msg)
            result.failure_count += 1
            result.status = StageStatus.FAILED
        
        self.stage_results.append(result)
        return result
    
    def _get_cloned_repositories(self) -> List:
        """Get list of cloned repositories from GitHub client."""
        try:
            # Load repository configurations
            repos_config_path = Path("configs/repos.yaml")
            if not repos_config_path.exists():
                self.logger.error(f"Repository configuration file not found: {repos_config_path}")
                return []
            
            repo_configs = load_repository_configs_from_yaml(repos_config_path)
            if not repo_configs:
                self.logger.warning("No repositories configured in repos.yaml")
                return []
            
            # Create GitHub client and get cloned repositories
            github_client = create_github_client_from_env(self.env_vars)
            environment = self.env_vars.get("ENV_NAME", "dev")
            
            cloned_repos, _ = github_client.clone_repositories(repo_configs, environment, self.env_vars)
            return cloned_repos
            
        except Exception as e:
            self.logger.error(f"Failed to get cloned repositories: {e}")
            return []
    
    def _log_ddl_diff(self, diff: DDLDifference, db_type: str = "mysql") -> None:
        """Log unified diff between database and repository DDL.
        
        Args:
            diff: The difference object containing DB and Repo DDLs.
            db_type: Database type ('mysql' or 'scylla') for normalization.
        """
        if not diff.db_ddl or not diff.repo_ddl:
            return

        try:
            # Normalize DDLs to remove formatting noise (comments, casing, engine specs, etc.)
            # This uses the same logic as comparison to ensure we show relevant diffs.
            norm_db = DDLComparator.normalize_ddl(diff.db_ddl, db_type)
            norm_repo = DDLComparator.normalize_ddl(diff.repo_ddl, db_type)
            
            # Re-format for readable line-by-line diff
            # Split by commas and parens to create multi-line structure
            def reformat_for_diff(ddl: str) -> List[str]:
                # Add newlines after commas and opening parens, and before closing parens
                formatted = ddl.replace(',', ',\n  ')
                formatted = formatted.replace('(', '(\n  ')
                formatted = formatted.replace(')', '\n)')
                return formatted.splitlines(keepends=True)

            db_lines = reformat_for_diff(norm_db)
            repo_lines = reformat_for_diff(norm_repo)
            
            diff_lines = list(difflib.unified_diff(
                db_lines, 
                repo_lines, 
                fromfile=f"Database ({diff.table_name})", 
                tofile=f"Repository ({diff.table_name})",
                lineterm=''
            ))
            
            if diff_lines:
                self.logger.info(f"  Diff for table '{diff.table_name}':")
                for line in diff_lines:
                    clean_line = line.rstrip()
                    # Log diff lines with some visual indication
                    if clean_line.startswith('+') and not clean_line.startswith('+++'):
                        self.logger.info(f"    \033[92m{clean_line}\033[0m")  # Green for additions
                    elif clean_line.startswith('-') and not clean_line.startswith('---'):
                        self.logger.info(f"    \033[91m{clean_line}\033[0m")  # Red for deletions
                    elif clean_line.startswith('@@'):
                        self.logger.info(f"    \033[96m{clean_line}\033[0m")  # Cyan for location info
                    else:
                        self.logger.info(f"    {clean_line}")
        except Exception as e:
            self.logger.warning(f"  Failed to generate diff for {diff.table_name}: {e}")

    def _validate_mysql_ddl(self, result: StageResult, prefix: str, description: str, 
                           repo_name: str, cloned_repos: List, rules_config=None) -> None:
        """Validate MySQL DDL against repository files using configurable base paths."""
        try:
            self.logger.debug(f"Validating {description} DDL...")
            
            # Find the repository
            repository = next((repo for repo in cloned_repos if repo.name == repo_name), None)
            if not repository:
                error_msg = f"{description}: Repository '{repo_name}' not found in cloned repositories"
                self.logger.error(error_msg)
                result.failures.append(error_msg)
                result.failure_count += 1
                return
            
            # Create MySQL client
            mysql_client = create_mysql_client_from_env(self.env_vars, prefix)
            
            with mysql_client:
                # Run DDL validation with configurable base paths
                database_name = f"{description} ({self.env_vars[f'{prefix}_DATABASE']})"
                validation_result = validate_ddl(
                    db_client=mysql_client,
                    database_name=database_name,
                    database_type="mysql",
                    repository=repository,
                    ddl_path_key=None,  # Disable legacy fallback to repos.yaml; use rules.yaml only
                    rules_config=rules_config
                )
                
                # Process validation results
                if validation_result.success:
                    self.logger.info(f"✅ {description} DDL validation successful - "
                                   f"{validation_result.matching_tables} tables match")
                    result.success_count += 1
                    result.details[f"{prefix.lower()}_ddl_tables_db"] = str(validation_result.total_tables_db)
                    result.details[f"{prefix.lower()}_ddl_tables_repo"] = str(validation_result.total_tables_repo)
                    result.details[f"{prefix.lower()}_ddl_matching"] = str(validation_result.matching_tables)
                else:
                    self.logger.error(f"❌ {description} DDL validation failed")
                    result.failure_count += 1
                    
                    # Add detailed failure information
                    for diff in validation_result.differences:
                        failure_msg = f"{description}: {diff.description}"
                        result.failures.append(failure_msg)
                        self.logger.warning(f"  - {diff.description}")
                        
                        # Log diff if it's a schema mismatch
                        if diff.difference_type == 'schema_mismatch':
                            self._log_ddl_diff(diff, db_type="mysql")
                    
                    for error in validation_result.errors:
                        failure_msg = f"{description}: {error}"
                        result.failures.append(failure_msg)
                        self.logger.error(f"  - {error}")
                        
        except Exception as e:
            error_msg = f"{description} DDL validation: Unexpected error - {e}"
            self.logger.error(f"❌ {error_msg}")
            result.failures.append(error_msg)
            result.failure_count += 1
    
    def _validate_scylla_ddl(self, result: StageResult, repo_name: str, cloned_repos: List, rules_config=None) -> None:
        """Validate Scylla DDL against repository files using configurable base paths."""
        try:
            self.logger.debug("Validating Scylla DDL...")
            
            # Find the repository
            repository = next((repo for repo in cloned_repos if repo.name == repo_name), None)
            if not repository:
                error_msg = f"Scylla: Repository '{repo_name}' not found in cloned repositories"
                self.logger.error(error_msg)
                result.failures.append(error_msg)
                result.failure_count += 1
                return
            
            # Create Scylla client
            scylla_client = create_scylla_client_from_env(self.env_vars, "SCYLLA")
            
            with scylla_client:
                # Run DDL validation with configurable base paths
                database_name = f"Scylla ({self.env_vars['SCYLLA_KEYSPACE']})"
                validation_result = validate_ddl(
                    db_client=scylla_client,
                    database_name=database_name,
                    database_type="scylla",
                    repository=repository,
                    ddl_path_key=None,  # Disable legacy fallback to repos.yaml; use rules.yaml only
                    rules_config=rules_config
                )
                
                # Process validation results
                if validation_result.success:
                    self.logger.info(f"✅ Scylla DDL validation successful - "
                                   f"{validation_result.matching_tables} tables match")
                    result.success_count += 1
                    result.details["scylla_ddl_tables_db"] = str(validation_result.total_tables_db)
                    result.details["scylla_ddl_tables_repo"] = str(validation_result.total_tables_repo)
                    result.details["scylla_ddl_matching"] = str(validation_result.matching_tables)
                else:
                    self.logger.error("❌ Scylla DDL validation failed")
                    result.failure_count += 1
                    
                    # Add detailed failure information
                    for diff in validation_result.differences:
                        failure_msg = f"Scylla: {diff.description}"
                        result.failures.append(failure_msg)
                        self.logger.warning(f"  - {diff.description}")
                        
                        # Log diff if it's a schema mismatch
                        if diff.difference_type == 'schema_mismatch':
                            self._log_ddl_diff(diff, db_type="scylla")
                    
                    for error in validation_result.errors:
                        failure_msg = f"Scylla: {error}"
                        result.failures.append(failure_msg)
                        self.logger.error(f"  - {error}")
                        
        except Exception as e:
            error_msg = f"Scylla DDL validation: Unexpected error - {e}"
            self.logger.error(f"❌ {error_msg}")
            result.failures.append(error_msg)
            result.failure_count += 1
    
    def run_seed_data_validation(self) -> StageResult:
        """Run seed data discovery by scanning SQL files for INSERT statements.

        This stage scans configured base paths (from rules.yaml) within the cloned
        repositories and aggregates INSERT statements by table. It does not compare
        against live DB yet; it reports discovered seed artefacts for visibility.
        """
        stage_name = "Seed Data Validation"

        # Check if repository download succeeded
        repo_result = next((r for r in self.stage_results if "Repository" in r.stage_name), None)
        if repo_result and repo_result.status == StageStatus.FAILED:
            self.logger.warning(f"Blocking {stage_name} due to repository download failures")
            result = StageResult(stage_name=stage_name, status=StageStatus.BLOCKED)
            result.failures.append("Blocked due to repository download failures")
            self.stage_results.append(result)
            return result

        self.logger.info(f"Starting stage: {stage_name}")
        result = StageResult(stage_name=stage_name, status=StageStatus.RUNNING)

        try:
            # Load rules configuration and get base paths
            rules_config = None
            try:
                rules_config_path = Path("configs/rules.yaml")
                rules_config = load_rules_config(rules_config_path)
                self.logger.info("Loaded rules configuration for seed data scan")
            except Exception as e:
                self.logger.warning(f"Failed to load rules configuration for seed scan: {e}")

            # Get base paths for mysql and scylla; use mysql paths for general seed scanning
            mysql_paths = get_ddl_base_paths("mysql", rules_config) if rules_config else []
            scylla_paths = get_ddl_base_paths("scylla", rules_config) if rules_config else []

            if not mysql_paths and not scylla_paths:
                result.status = StageStatus.FAILED
                result.failures.append("No seed/DDL base paths configured in rules.yaml")
                self.stage_results.append(result)
                return result

            # Discover cloned repositories
            cloned_repos = self._get_cloned_repositories()
            if not cloned_repos:
                result.status = StageStatus.FAILED
                result.failures.append("No cloned repositories available for seed scan")
                self.stage_results.append(result)
                return result

            # Map repos
            repo_amls = next((r for r in cloned_repos if r.name == "amls"), None)
            repo_tdss = next((r for r in cloned_repos if r.name == "tdss"), None)

            total_files_scanned = 0
            total_inserts_found = 0

            # Scan AMLS (MySQL + Scylla paths)
            if repo_amls:
                self.logger.info("Scanning AMLS repository for seed data (MySQL + Scylla paths)")
                amls_tables_map, amls_files, amls_inserts = scan_seed_data_in_repo(
                    Path(repo_amls.local_path), list(dict.fromkeys(mysql_paths + scylla_paths))
                )
                total_files_scanned += amls_files
                total_inserts_found += amls_inserts
                result.details["amls_seed_tables"] = str(len(amls_tables_map))
                result.details["amls_seed_files"] = str(amls_files)
                result.details["amls_seed_inserts"] = str(amls_inserts)
                # Optionally list a few tables discovered
                sample_tables = list(amls_tables_map.keys())[:5]
                if sample_tables:
                    result.details["amls_seed_sample_tables"] = ", ".join(sample_tables)
            else:
                self.logger.info("AMLS repository not found; skipping seed scan for AMLS")

            # Scan TDSS (MySQL paths only)
            if repo_tdss:
                self.logger.info("Scanning TDSS repository for seed data (MySQL paths)")
                tdss_tables_map, tdss_files, tdss_inserts = scan_seed_data_in_repo(
                    Path(repo_tdss.local_path), mysql_paths
                )
                total_files_scanned += tdss_files
                total_inserts_found += tdss_inserts
                result.details["tdss_seed_tables"] = str(len(tdss_tables_map))
                result.details["tdss_seed_files"] = str(tdss_files)
                result.details["tdss_seed_inserts"] = str(tdss_inserts)
                sample_tables = list(tdss_tables_map.keys())[:5]
                if sample_tables:
                    result.details["tdss_seed_sample_tables"] = ", ".join(sample_tables)
            else:
                self.logger.info("TDSS repository not found; skipping seed scan for TDSS")

            # Finalize
            result.status = StageStatus.SUCCESS
            result.success_count = 1
            result.details["seed_total_files_scanned"] = str(total_files_scanned)
            result.details["seed_total_inserts_found"] = str(total_inserts_found)
            self.logger.info(
                f"✅ Seed Data Validation - scanned {total_files_scanned} files, found {total_inserts_found} INSERT statements"
            )

        except Exception as e:
            error_msg = f"{stage_name}: Unexpected error - {e}"
            self.logger.error(f"❌ {error_msg}")
            result.failures.append(error_msg)
            result.failure_count += 1
            result.status = StageStatus.FAILED

        self.stage_results.append(result)
        return result
    
    def print_summary(self) -> None:
        """Print a comprehensive summary of all stage results."""
        self.logger.info("\n" + "="*80)
        self.logger.info("ARGUS ENVIRONMENT CHECKER - EXECUTION SUMMARY")
        self.logger.info("="*80)
        
        total_success = sum(r.success_count for r in self.stage_results)
        total_failures = sum(r.failure_count for r in self.stage_results)
        
        for result in self.stage_results:
            status_icon = {
                StageStatus.SUCCESS: "✅",
                StageStatus.FAILED: "❌", 
                StageStatus.BLOCKED: "🚫",
                StageStatus.PENDING: "⏳"
            }.get(result.status, "❓")
            
            self.logger.info(f"\n{status_icon} {result.stage_name}")
            self.logger.info(f"   Status: {result.status.value.upper()}")
            if result.success_count > 0:
                self.logger.info(f"   Successes: {result.success_count}")
            if result.failure_count > 0:
                self.logger.info(f"   Failures: {result.failure_count}")
            
            # Print failure details
            if result.failures:
                self.logger.info("   Failure Details:")
                for failure in result.failures:
                    self.logger.info(f"     - {failure}")
            
            # Print additional details
            if result.details:
                self.logger.debug("   Details:")
                for key, value in result.details.items():
                    self.logger.debug(f"     {key}: {value}")
        
        self.logger.info(f"\nOVERALL SUMMARY:")
        self.logger.info(f"  Total Successes: {total_success}")
        self.logger.info(f"  Total Failures: {total_failures}")
        
        if total_failures == 0:
            self.logger.info("🎉 All checks passed successfully!")
        else:
            self.logger.info(f"⚠️  {total_failures} checks failed - review details above")
        
        self.logger.info("="*80)
    
    def run_full_workflow(self) -> bool:
        """Run the complete workflow with all stages."""
        self.logger.info("Starting Argus Environment Checker workflow")
        
        # Load environment
        if not self.load_environment():
            self.logger.error("Failed to load environment - aborting workflow")
            return False
        
        # Stage 1: Repository Download
        repo_result = self.run_repository_download()
        
        # Stage 2: Connectivity Tests
        connectivity_result = self.run_connectivity_tests()
        
        # Stage 3: Schema Validation (placeholder)
        schema_result = self.run_schema_validation()
        
        # Stage 4: Seed Data Validation (placeholder)
        seed_data_result = self.run_seed_data_validation()
        
        # Print comprehensive summary
        self.print_summary()
        
        # Return overall success status
        failed_stages = [r for r in self.stage_results if r.status == StageStatus.FAILED]
        return len(failed_stages) == 0


def main(env_file: Optional[str] = None) -> int:
    """Main entry point for the Argus workflow."""
    # Determine environment file
    if env_file:
        env_path = Path(env_file)
    else:
        # Default to dev.env in the envs directory
        script_dir = Path(__file__).parent.parent.parent
        env_path = script_dir / "envs" / "dev.env"
    
    # Create a workflow configuration
    config = WorkflowConfig(
        env_file=env_path,
        continue_on_failure=True,
        log_level="INFO"
    )
    
    # Run workflow
    workflow = ArgusWorkflow(config)
    success = workflow.run_full_workflow()
    
    return 0 if success else 1


if __name__ == "__main__":
    import sys
    env_file_arg = sys.argv[1] if len(sys.argv) > 1 else None
    exit_code = main(env_file_arg)
    sys.exit(exit_code)
