"""DDL validation check module for comparing database schemas with repository DDL files."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple, Any

from simple_ddl_parser import DDLParser

from ..common.database import DatabaseClient
from ..common.rules import get_ddl_base_paths, load_rules_config, RulesConfig
from ..integrations.github import ClonedRepository

logger = logging.getLogger(__name__)


@dataclass
class DDLDifference:
    """Represents a difference between database and repository DDL."""
    table_name: str
    difference_type: str  # 'missing_in_db', 'missing_in_repo', 'schema_mismatch'
    description: str
    db_ddl: Optional[str] = None
    repo_ddl: Optional[str] = None


@dataclass
class DDLValidationResult:
    """Result of DDL validation for a database."""
    database_name: str
    database_type: str  # 'mysql' or 'scylla'
    repository_name: str
    total_tables_db: int = 0
    total_tables_repo: int = 0
    matching_tables: int = 0
    differences: List[DDLDifference] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    
    @property
    def has_differences(self) -> bool:
        """Check if there are any schema differences."""
        return len(self.differences) > 0
    
    @property
    def success(self) -> bool:
        """Check if validation was successful (no differences or errors)."""
        return not self.has_differences and len(self.errors) == 0


class DDLFileParser:
    """Parser for DDL files from repositories."""
    
    @staticmethod
    def parse_sql_files(ddl_path: Path) -> Dict[str, str]:
        """Parse all .sql files in a directory and extract complete table DDLs.
        
        Only processes files that contain CREATE TABLE syntax and extracts complete
        table definitions including CREATE TABLE, indexes, constraints, and related statements.
        
        Args:
            ddl_path: Path to directory containing DDL files
            
        Returns:
            Dictionary mapping table names to their complete DDL statements
        """
        ddl_map = {}
        
        if not ddl_path.exists() or not ddl_path.is_dir():
            logger.warning(f"DDL path does not exist or is not a directory: {ddl_path}")
            return ddl_map
        
        # Find all .sql files
        sql_files = list(ddl_path.glob("**/*.sql"))
        logger.debug(f"Found {len(sql_files)} SQL files in {ddl_path}")
        
        files_with_tables = 0
        for sql_file in sql_files:
            # Skip any paths under a 'migration' or 'migrations' directory
            if DDLFileParser._is_migration_path(sql_file):
                logger.debug(f"Skipping migration SQL file: {sql_file}")
                continue
            try:
                content = sql_file.read_text(encoding='utf-8')
                
                # Only process files that contain CREATE TABLE syntax
                if not DDLFileParser._contains_create_table(content):
                    logger.debug(f"Skipping {sql_file.name} - no CREATE TABLE statements found")
                    continue
                
                files_with_tables += 1
                tables = DDLFileParser._extract_complete_table_definitions(content, sql_file.name)
                ddl_map.update(tables)
                
            except Exception as e:
                logger.error(f"Failed to parse SQL file {sql_file}: {e}")
        
        logger.info(f"Parsed {len(ddl_map)} table definitions from {files_with_tables}/{len(sql_files)} SQL files with CREATE TABLE statements")
        return ddl_map
    
    @staticmethod
    def parse_sql_files_from_multiple_paths(repository_path: Path, base_paths: List[str]) -> Dict[str, str]:
        """Parse SQL files from multiple base paths within a repository.
        
        Searches through multiple DDL base paths in order and combines results.
        
        Args:
            repository_path: Path to the cloned repository
            base_paths: List of base paths to search for DDL files
            
        Returns:
            Dictionary mapping table names to their complete DDL statements
        """
        combined_ddl_map = {}
        paths_found = []
        
        for base_path in base_paths:
            ddl_path = repository_path / base_path
            if ddl_path.exists() and ddl_path.is_dir():
                logger.debug(f"Searching for DDL files in: {ddl_path}")
                ddl_map = DDLFileParser.parse_sql_files(ddl_path)
                
                if ddl_map:
                    paths_found.append(base_path)
                    # Merge results, with later paths taking precedence for duplicate table names
                    combined_ddl_map.update(ddl_map)
                    logger.info(f"Found {len(ddl_map)} table definitions in {base_path}")
            else:
                logger.debug(f"DDL path does not exist: {ddl_path}")
        
        if paths_found:
            logger.info(f"Successfully parsed DDL from {len(paths_found)} paths: {paths_found}")
            logger.info(f"Total unique tables found: {len(combined_ddl_map)}")
        else:
            logger.warning(f"No DDL files found in any of the configured base paths: {base_paths}")
        
        return combined_ddl_map

    @staticmethod
    def _is_migration_path(path: Path) -> bool:
        """Return True if the given path is under a migration/migrations directory.

        The check is case-insensitive and applies only to directory names, not filenames.
        """
        try:
            for parent in path.parents:
                name = parent.name.lower()
                if name in ("migration", "migrations"):
                    return True
        except Exception:
            pass
        return False
    
    @staticmethod
    def _contains_create_table(content: str) -> bool:
        """Check if SQL content contains CREATE TABLE statements.
        
        Args:
            content: SQL file content
            
        Returns:
            True if content contains CREATE TABLE statements, False otherwise
        """
        # Pattern to match CREATE TABLE statements (case-insensitive)
        create_table_pattern = re.compile(
            r'CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?',
            re.IGNORECASE | re.MULTILINE
        )
        
        return bool(create_table_pattern.search(content))
    
    @staticmethod
    def _extract_complete_table_definitions(content: str, filename: str) -> Dict[str, str]:
        """Extract complete table definitions including CREATE TABLE, indexes, and constraints.
        
        Args:
            content: SQL file content
            filename: Name of the SQL file (for logging)
            
        Returns:
            Dictionary mapping table names to their complete DDL statements
        """
        tables = {}
        
        # Clean content but preserve structure for statement parsing
        cleaned_content = DDLFileParser._clean_sql_content(content)
        
        # Split content into individual SQL statements
        statements = DDLFileParser._split_sql_statements(cleaned_content)
        
        # Group statements by table
        table_statements = DDLFileParser._group_statements_by_table(statements, filename)
        
        # Build complete DDL for each table
        for table_name, stmt_list in table_statements.items():
            complete_ddl = DDLFileParser._build_complete_table_ddl(stmt_list)
            tables[table_name.lower()] = complete_ddl
            logger.debug(f"Extracted complete DDL for table '{table_name}' with {len(stmt_list)} statements from {filename}")
        
        return tables
    
    @staticmethod
    def _clean_sql_content(content: str) -> str:
        """Clean SQL content by removing comments while preserving statement structure."""
        # Remove single-line comments (-- style)
        content = re.sub(r'--.*$', '', content, flags=re.MULTILINE)
        
        # Remove multi-line comments (/* */ style)
        content = re.sub(r'/\*.*?\*/', '', content, flags=re.DOTALL)
        
        # Normalize whitespace but preserve line breaks for statement separation
        content = re.sub(r'[ \t]+', ' ', content)  # Replace tabs and multiple spaces with single space
        content = re.sub(r'\n\s*\n', '\n', content)  # Remove empty lines
        
        return content.strip()
    
    @staticmethod
    def _split_sql_statements(content: str) -> List[str]:
        """Split SQL content into individual statements.
        
        Args:
            content: Cleaned SQL content
            
        Returns:
            List of individual SQL statements
        """
        statements = []
        
        # Split by semicolons, but be careful about semicolons in string literals
        current_statement = ""
        in_string = False
        quote_char = None
        i = 0
        
        while i < len(content):
            char = content[i]
            
            # Handle string literals
            if not in_string and char in ('"', "'", '`'):
                in_string = True
                quote_char = char
                current_statement += char
            elif in_string and char == quote_char:
                # Check if it's escaped
                if i == 0 or content[i-1] != '\\':
                    in_string = False
                    quote_char = None
                current_statement += char
            elif not in_string and char == ';':
                # End of statement
                current_statement = current_statement.strip()
                if current_statement:
                    statements.append(current_statement)
                current_statement = ""
            else:
                current_statement += char
            
            i += 1
        
        # Add the last statement if it doesn't end with semicolon
        current_statement = current_statement.strip()
        if current_statement:
            statements.append(current_statement)
        
        return [stmt for stmt in statements if stmt.strip()]
    
    @staticmethod
    def _group_statements_by_table(statements: List[str], filename: str) -> Dict[str, List[str]]:
        """Group SQL statements by the table they relate to.
        
        Args:
            statements: List of SQL statements
            filename: Name of the SQL file (for logging)
            
        Returns:
            Dictionary mapping table names to lists of related statements
        """
        table_groups = {}
        
        # Patterns for different types of statements
        create_table_pattern = re.compile(
            r'CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:`?(\w+)`?\.)?`?(\w+)`?',
            re.IGNORECASE
        )
        
        index_pattern = re.compile(
            r'CREATE\s+(?:UNIQUE\s+)?INDEX\s+(?:`?\w+`?\s+)?ON\s+(?:`?(\w+)`?\.)?`?(\w+)`?',
            re.IGNORECASE
        )
        
        alter_table_pattern = re.compile(
            r'ALTER\s+TABLE\s+(?:`?(\w+)`?\.)?`?(\w+)`?',
            re.IGNORECASE
        )
        
        constraint_pattern = re.compile(
            r'ALTER\s+TABLE\s+(?:`?(\w+)`?\.)?`?(\w+)`?\s+ADD\s+(?:CONSTRAINT|FOREIGN\s+KEY|PRIMARY\s+KEY|UNIQUE)',
            re.IGNORECASE
        )
        
        for statement in statements:
            statement = statement.strip()
            if not statement:
                continue
            
            table_name = None
            
            # Check for CREATE TABLE
            match = create_table_pattern.match(statement)
            if match:
                table_name = match.group(2) if match.group(2) else match.group(1)
            
            # Check for CREATE INDEX
            if not table_name:
                match = index_pattern.match(statement)
                if match:
                    table_name = match.group(2) if match.group(2) else match.group(1)
            
            # Check for ALTER TABLE
            if not table_name:
                match = alter_table_pattern.match(statement)
                if match:
                    table_name = match.group(2) if match.group(2) else match.group(1)
            
            # Check for constraints
            if not table_name:
                match = constraint_pattern.match(statement)
                if match:
                    table_name = match.group(2) if match.group(2) else match.group(1)
            
            if table_name:
                table_name = table_name.lower()
                if table_name not in table_groups:
                    table_groups[table_name] = []
                table_groups[table_name].append(statement)
                logger.debug(f"Grouped statement for table '{table_name}': {statement[:50]}...")
            else:
                logger.debug(f"Could not identify table for statement in {filename}: {statement[:50]}...")
        
        return table_groups
    
    @staticmethod
    def _build_complete_table_ddl(statements: List[str]) -> str:
        """Build complete DDL for a table from its related statements.
        
        Args:
            statements: List of statements related to a table
            
        Returns:
            Complete DDL string for the table
        """
        # Sort statements to put CREATE TABLE first, then others
        create_table_stmts = []
        other_stmts = []
        
        for stmt in statements:
            if re.match(r'CREATE\s+TABLE', stmt, re.IGNORECASE):
                create_table_stmts.append(stmt)
            else:
                other_stmts.append(stmt)
        
        # Combine all statements
        all_statements = create_table_stmts + other_stmts
        
        # Join with proper formatting
        complete_ddl = ';\n\n'.join(all_statements)
        
        # Ensure it ends with semicolon
        if not complete_ddl.endswith(';'):
            complete_ddl += ';'
        
        return complete_ddl
    


class DDLComparator:
    """Compares database DDL with repository DDL files."""
    
    @staticmethod
    def _parse_ddl(ddl: str) -> Optional[Dict[str, Any]]:
        """Parse DDL string into a dictionary structure using simple-ddl-parser."""
        try:
            # Clean up DDL before parsing
            # Remove comments which might confuse the parser if placed oddly
            clean_ddl = re.sub(r'--.*$', '', ddl, flags=re.MULTILINE)
            clean_ddl = re.sub(r'/\*.*?\*/', '', clean_ddl, flags=re.DOTALL)
            
            # Simple-DDL-Parser expects standard SQL.
            # Scylla's "WITH" clauses might cause issues, but let's try.
            # It returns a list of parsed items (tables, etc.)
            parser = DDLParser(clean_ddl)
            parsed = parser.run(group_by_type=True)
            
            if not parsed or 'tables' not in parsed or not parsed['tables']:
                return None
                
            # We assume one table per DDL string here
            return parsed['tables'][0]
        except Exception as e:
            logger.debug(f"DDL parsing failed: {e}")
            return None

    @staticmethod
    def _normalize_type(data_type: str, db_type: str) -> str:
        """Normalize data type for comparison."""
        dt = data_type.lower().strip()
        
        # Remove size/precision (e.g., varchar(255) -> varchar)
        dt = re.sub(r'\(.*\)', '', dt)
        
        if db_type == 'mysql':
            type_map = {
                'int': 'integer',
                'bool': 'tinyint',
                'boolean': 'tinyint',
            }
            return type_map.get(dt, dt)
        elif db_type == 'scylla':
            type_map = {
                'varchar': 'text',
                'long': 'bigint',
            }
            return type_map.get(dt, dt)
        
        return dt

    @staticmethod
    def _compare_columns(db_cols: List[Dict], repo_cols: List[Dict], db_type: str) -> bool:
        """Compare column definitions semantically."""
        if len(db_cols) != len(repo_cols):
            return False
            
        # Create dictionaries keyed by column name for O(1) lookup and order-independent comparison
        db_col_map = {c['name'].lower(): c for c in db_cols}
        repo_col_map = {c['name'].lower(): c for c in repo_cols}
        
        # Check if all columns exist
        if set(db_col_map.keys()) != set(repo_col_map.keys()):
            return False
            
        # Compare each column
        for name, db_col in db_col_map.items():
            repo_col = repo_col_map[name]
            
            # Compare types
            db_type_norm = DDLComparator._normalize_type(db_col['type'], db_type)
            repo_type_norm = DDLComparator._normalize_type(repo_col['type'], db_type)
            
            if db_type_norm != repo_type_norm:
                return False
                
        return True

    @staticmethod
    def normalize_ddl(ddl: str, db_type: str) -> str:
        """Normalize DDL for comparison by removing database-specific formatting."""
        if not ddl:
            return ""
        
        # Convert to lowercase for case-insensitive comparison
        normalized = ddl.lower()
        
        # Remove comments first to avoid matching inside them
        normalized = re.sub(r'comment\s*=?\s*\'[^\']*\'', '', normalized)
        normalized = re.sub(r'comment\s*=?\s*"[^"]*"', '', normalized)
        
        # Remove IF NOT EXISTS
        normalized = re.sub(r'if\s+not\s+exists', '', normalized)
        
        # Remove database/keyspace prefix from table name
        # Pattern: create table (optional schema.)table
        normalized = re.sub(
            r'(create\s+table\s+)(?:[a-z0-9_]+\.)([a-z0-9_]+)', 
            r'\1\2', 
            normalized
        )
        
        # Remove backticks to handle identifier quoting differences
        normalized = normalized.replace('`', '')
        
        # Remove extra whitespace (newlines, tabs, multiple spaces -> single space)
        normalized = re.sub(r'\s+', ' ', normalized)
        
        # Database-specific normalizations
        if db_type == 'mysql':
            # Remove MySQL-specific options that might vary or be defaults
            normalized = re.sub(r'auto_increment\s*=?\s*\d*', '', normalized)
            normalized = re.sub(r'default\s+charset\s*=?\s*\w+', '', normalized)
            normalized = re.sub(r'collate\s*=?\s*\w+', '', normalized)
            normalized = re.sub(r'engine\s*=?\s*\w+', '', normalized)
            normalized = re.sub(r'row_format\s*=?\s*\w+', '', normalized)
            
            # Normalize keys: UNIQUE KEY -> KEY (sometimes shown as just KEY or UNIQUE INDEX)
            # This is a bit aggressive but helps with semantic equivalence
            # normalized = normalized.replace('unique key', 'key')
            
        elif db_type == 'scylla':
            # Normalize types
            normalized = re.sub(r'\bvarchar\b', 'text', normalized)
            
            # Remove Scylla-specific options that might vary
            normalized = re.sub(r'bloom_filter_fp_chance\s*=\s*[\d.]+', '', normalized)
            normalized = re.sub(r'gc_grace_seconds\s*=\s*\d+', '', normalized)
            normalized = re.sub(r'dclocal_read_repair_chance\s*=\s*[\d.]+', '', normalized)
            normalized = re.sub(r'read_repair_chance\s*=\s*[\d.]+', '', normalized)
            normalized = re.sub(r'crc_check_chance\s*=\s*[\d.]+', '', normalized)
            normalized = re.sub(r'default_time_to_live\s*=\s*\d+', '', normalized)
            normalized = re.sub(r'speculative_retry\s*=\s*\'[^\']*\'', '', normalized)
            normalized = re.sub(r'caching\s*=\s*\{[^\}]*\}', '', normalized)
            normalized = re.sub(r'compaction\s*=\s*\{[^\}]*\}', '', normalized)
            normalized = re.sub(r'compression\s*=\s*\{[^\}]*\}', '', normalized)
            normalized = re.sub(r'with\s+replication\s*=\s*\{[^\}]*\}', '', normalized)
            normalized = re.sub(r'and\s+durable_writes\s*=\s*\w+', '', normalized)
        
        # Remove trailing semicolons and whitespace
        normalized = normalized.rstrip('; ')
        
        # Clean up any double spaces introduced by removals
        normalized = re.sub(r'\s+', ' ', normalized).strip()
        
        # Remove spaces around parentheses for consistent spacing
        normalized = re.sub(r'\s*\(\s*', '(', normalized)
        normalized = re.sub(r'\s*\)\s*', ')', normalized)
        normalized = re.sub(r'\s*,\s*', ',', normalized)
        
        return normalized
    
    @staticmethod
    def extract_table_name(ddl: str) -> Optional[str]:
        """Extract table name from DDL statement."""
        # Pattern to match table name in CREATE TABLE statement
        pattern = re.compile(r'create\s+table\s+(?:if\s+not\s+exists\s+)?(?:`?\w+`?\.)?`?(\w+)`?', re.IGNORECASE)
        match = pattern.search(ddl)
        
        if match:
            return match.group(1).lower()
        return None
    
    @staticmethod
    def compare_ddls(db_ddl: str, repo_ddl: str, db_type: str) -> bool:
        """Compare two DDL statements for equivalence.
        
        Args:
            db_ddl: DDL from database
            repo_ddl: DDL from repository
            db_type: Database type ('mysql' or 'scylla')
            
        Returns:
            True if DDLs are equivalent, False otherwise
        """
        # Try semantic comparison using simple-ddl-parser first
        db_parsed = DDLComparator._parse_ddl(db_ddl)
        repo_parsed = DDLComparator._parse_ddl(repo_ddl)
        
        if db_parsed and repo_parsed:
            # If both parsed successfully, compare semantically
            try:
                # Compare table names (optional, might differ in case)
                if db_parsed['table_name'].lower() != repo_parsed['table_name'].lower():
                    # If names differ but everything else is same, is it a mismatch?
                    # Usually yes, but let's be strict.
                    pass 
                
                # Compare columns (ignoring order)
                if DDLComparator._compare_columns(db_parsed['columns'], repo_parsed['columns'], db_type):
                    return True
            except Exception as e:
                logger.debug(f"Semantic comparison failed, falling back to string comparison: {e}")
        
        # Fallback to normalized string comparison
        # Normalize both DDLs
        norm_db = DDLComparator.normalize_ddl(db_ddl, db_type)
        norm_repo = DDLComparator.normalize_ddl(repo_ddl, db_type)
        
        # Simple string comparison after normalization
        # In a more sophisticated implementation, we could parse the DDL
        # and compare the actual schema structure
        return norm_db == norm_repo


def validate_ddl(
    db_client: DatabaseClient,
    database_name: str,
    database_type: str,
    repository: ClonedRepository,
    ddl_path_key: Optional[str] = None,
    rules_config: Optional[RulesConfig] = None
) -> DDLValidationResult:
    """Validate database DDL against repository DDL files using configurable base paths.
    
    Args:
        db_client: Connected database client
        database_name: Name of the database for reporting
        database_type: Type of database ('mysql' or 'scylla')
        repository: Cloned repository containing DDL files
        ddl_path_key: Optional key in repository.paths for DDL directory (legacy support)
        rules_config: Optional rules configuration for DDL base paths
        
    Returns:
        DDLValidationResult with validation results
    """
    result = DDLValidationResult(
        database_name=database_name,
        database_type=database_type,
        repository_name=repository.name
    )
    
    try:
        # Get DDL from database
        logger.info(f"Extracting DDL from {database_type} database: {database_name}")
        if hasattr(db_client, 'get_all_tables_ddl'):
            db_ddl_map = db_client.get_all_tables_ddl()
        else:
            result.errors.append(f"Database client does not support DDL extraction")
            return result
        
        result.total_tables_db = len(db_ddl_map)
        
        # Get DDL from repository using configurable base paths
        repo_ddl_map = {}
        
        # Try configurable base paths first
        base_paths = get_ddl_base_paths(database_type, rules_config)
        if base_paths:
            logger.info(f"Using configurable DDL base paths for {database_type}: {base_paths}")
            repo_ddl_map = DDLFileParser.parse_sql_files_from_multiple_paths(
                Path(repository.local_path), base_paths
            )
        
        # Fallback to legacy ddl_path_key if no results from configurable paths
        if not repo_ddl_map and ddl_path_key:
            logger.info(f"Falling back to legacy DDL path key: {ddl_path_key}")
            ddl_path = repository.paths.get(ddl_path_key)
            if ddl_path:
                repo_path = Path(repository.local_path) / ddl_path
                logger.info(f"Parsing DDL files from legacy repository path: {repo_path}")
                repo_ddl_map = DDLFileParser.parse_sql_files(repo_path)
            else:
                result.errors.append(f"DDL path '{ddl_path_key}' not found in repository configuration")
        
        # If still no results, report error
        if not repo_ddl_map:
            if base_paths:
                result.errors.append(f"No DDL files found in any configured base paths: {base_paths}")
            else:
                result.errors.append(f"No DDL base paths configured for {database_type} and no legacy path provided")
            return result
        
        result.total_tables_repo = len(repo_ddl_map)
        
        # Compare DDLs
        db_tables = set(db_ddl_map.keys())
        repo_tables = set(repo_ddl_map.keys())
        
        # Find tables missing in database
        missing_in_db = repo_tables - db_tables
        for table_name in missing_in_db:
            result.differences.append(DDLDifference(
                table_name=table_name,
                difference_type='missing_in_db',
                description=f"Table '{table_name}' exists in repository but not in database",
                repo_ddl=repo_ddl_map[table_name]
            ))
        
        # Find tables missing in repository
        missing_in_repo = db_tables - repo_tables
        for table_name in missing_in_repo:
            result.differences.append(DDLDifference(
                table_name=table_name,
                difference_type='missing_in_repo',
                description=f"Table '{table_name}' exists in database but not in repository",
                db_ddl=db_ddl_map[table_name]
            ))
        
        # Compare tables that exist in both
        common_tables = db_tables & repo_tables
        for table_name in common_tables:
            db_ddl = db_ddl_map[table_name]
            repo_ddl = repo_ddl_map[table_name]
            
            # Skip tables with errors
            if db_ddl.startswith('-- ERROR:'):
                result.errors.append(f"Failed to extract DDL for table '{table_name}': {db_ddl}")
                continue
            
            if not DDLComparator.compare_ddls(db_ddl, repo_ddl, database_type):
                result.differences.append(DDLDifference(
                    table_name=table_name,
                    difference_type='schema_mismatch',
                    description=f"Table '{table_name}' schema differs between database and repository",
                    db_ddl=db_ddl,
                    repo_ddl=repo_ddl
                ))
            else:
                result.matching_tables += 1
        
        logger.info(f"DDL validation completed for {database_name}: "
                   f"{result.matching_tables} matching, {len(result.differences)} differences, "
                   f"{len(result.errors)} errors")
        
    except Exception as e:
        error_msg = f"DDL validation failed for {database_name}: {e}"
        logger.error(error_msg)
        result.errors.append(error_msg)
    
    return result
