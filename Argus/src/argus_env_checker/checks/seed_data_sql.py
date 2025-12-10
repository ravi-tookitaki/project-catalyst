"""Seed data discovery by scanning SQL files for INSERT statements.

This module scans configured repository paths for .sql files containing INSERT INTO
statements and aggregates discovered seed data by table name.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

logger = logging.getLogger(__name__)

INSERT_PATTERN = re.compile(
    r"insert\s+into\s+(?:`?(\w+)`?\.)?`?(\w+)`?",
    re.IGNORECASE,
)


@dataclass
class SeedFileInfo:
    path: Path
    insert_count: int


def _extract_inserts(sql_content: str) -> List[str]:
    """Extract table names from INSERT statements in the given SQL content.

    Args:
        sql_content: The content of an SQL file.

    Returns:
        A list of table names found in INSERT statements.
    """
    tables: List[str] = []
    for match in INSERT_PATTERN.finditer(sql_content):
        schema, table = match.groups()
        tables.append((table or schema or '').lower())
    return [t for t in tables if t]


def scan_seed_data_in_repo(repository_root: Path, base_paths: List[str]) -> Tuple[Dict[str, List[SeedFileInfo]], int, int]:
    """Scan a repository for seed data SQL files under multiple base paths.

    Args:
        repository_root: Absolute path to the repository root.
        base_paths: List of relative base paths to scan within the repository.

    Returns:
        A tuple of (table_to_files, total_files_scanned, total_insert_statements)
    """
    table_to_files: Dict[str, List[SeedFileInfo]] = {}
    total_files = 0
    total_inserts = 0

    for base in base_paths:
        base_dir = repository_root / base
        if not base_dir.exists() or not base_dir.is_dir():
            logger.debug(f"Seed scan: path does not exist, skipping: {base_dir}")
            continue

        sql_files = list(base_dir.glob("**/*.sql"))
        logger.debug(f"Seed scan: found {len(sql_files)} files under {base_dir}")
        for sql_file in sql_files:
            # Skip any paths under a 'migration' or 'migrations' directory
            if _is_migration_path(sql_file):
                logger.debug(f"Seed scan: skipping migration SQL file: {sql_file}")
                continue
            try:
                content = sql_file.read_text(encoding="utf-8", errors="ignore")
                tables = _extract_inserts(content)
                if not tables:
                    total_files += 1
                    continue

                total_files += 1
                # Count inserts reasonably: occurrences of INSERT INTO statements
                insert_count = len(INSERT_PATTERN.findall(content))
                total_inserts += insert_count

                for table in tables:
                    table_files = table_to_files.setdefault(table, [])
                    table_files.append(SeedFileInfo(path=sql_file, insert_count=insert_count))

            except Exception as e:
                logger.warning(f"Seed scan: failed to process {sql_file}: {e}")
                total_files += 1
                continue

    return table_to_files, total_files, total_inserts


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
