"""Rules configuration loader and utilities."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

import yaml

logger = logging.getLogger(__name__)


@dataclass
class DDLBasePathsConfig:
    """Configuration for DDL base paths."""
    mysql: List[str] = field(default_factory=list)
    scylla: List[str] = field(default_factory=list)


@dataclass
class SchemaConfig:
    """Schema validation configuration."""
    ddl_base_paths: DDLBasePathsConfig = field(default_factory=DDLBasePathsConfig)
    mysql_include: List[str] = field(default_factory=list)
    mysql_exclude: List[str] = field(default_factory=list)
    scylla_include: List[str] = field(default_factory=list)
    scylla_exclude: List[str] = field(default_factory=list)


@dataclass
class RulesConfig:
    """Complete rules configuration."""
    schema: SchemaConfig = field(default_factory=SchemaConfig)


def load_rules_config(rules_path: Path) -> RulesConfig:
    """Load rules configuration from YAML file.
    
    Args:
        rules_path: Path to rules.yaml file
        
    Returns:
        RulesConfig object with loaded configuration
        
    Raises:
        FileNotFoundError: If rules file doesn't exist
        yaml.YAMLError: If YAML parsing fails
    """
    if not rules_path.exists():
        raise FileNotFoundError(f"Rules configuration file not found: {rules_path}")
    
    try:
        with open(rules_path, 'r', encoding='utf-8') as f:
            rules_data = yaml.safe_load(f)
        
        # Extract schema configuration
        schema_data = rules_data.get('schema', {})
        
        # Extract DDL base paths
        ddl_base_paths_data = schema_data.get('ddl_base_paths', {})
        ddl_base_paths = DDLBasePathsConfig(
            mysql=ddl_base_paths_data.get('mysql', []),
            scylla=ddl_base_paths_data.get('scylla', [])
        )
        
        # Extract table filters
        mysql_filters = schema_data.get('mysql', {})
        scylla_filters = schema_data.get('scylla', {})
        
        schema_config = SchemaConfig(
            ddl_base_paths=ddl_base_paths,
            mysql_include=mysql_filters.get('include', []),
            mysql_exclude=mysql_filters.get('exclude', []),
            scylla_include=scylla_filters.get('include', []),
            scylla_exclude=scylla_filters.get('exclude', [])
        )
        
        rules_config = RulesConfig(schema=schema_config)
        
        logger.info(f"Loaded rules configuration from {rules_path}")
        logger.debug(f"MySQL DDL base paths: {ddl_base_paths.mysql}")
        logger.debug(f"Scylla DDL base paths: {ddl_base_paths.scylla}")
        
        return rules_config
        
    except yaml.YAMLError as e:
        error_msg = f"Failed to parse rules YAML file {rules_path}: {e}"
        logger.error(error_msg)
        raise yaml.YAMLError(error_msg) from e
    except Exception as e:
        error_msg = f"Failed to load rules configuration from {rules_path}: {e}"
        logger.error(error_msg)
        raise RuntimeError(error_msg) from e


def get_ddl_base_paths(database_type: str, rules_config: Optional[RulesConfig] = None) -> List[str]:
    """Get DDL base paths for a specific database type.
    
    Args:
        database_type: Database type ('mysql' or 'scylla')
        rules_config: Optional rules configuration. If None, loads from default path.
        
    Returns:
        List of base paths to search for DDL files
    """
    if rules_config is None:
        try:
            rules_path = Path("configs/rules.yaml")
            rules_config = load_rules_config(rules_path)
        except Exception as e:
            logger.warning(f"Failed to load rules config, using defaults: {e}")
            # Return default paths if config loading fails
            if database_type == 'mysql':
                return ["database/mysql/schema", "db/mysql/ddl"]
            elif database_type == 'scylla':
                return ["database/scylla/schema", "db/scylla/ddl"]
            else:
                return []
    
    if database_type == 'mysql':
        return rules_config.schema.ddl_base_paths.mysql
    elif database_type == 'scylla':
        return rules_config.schema.ddl_base_paths.scylla
    else:
        logger.warning(f"Unknown database type: {database_type}")
        return []
