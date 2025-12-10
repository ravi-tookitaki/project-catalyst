"""Common database types, exceptions, and protocols."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Protocol


class DatabaseError(Exception):
    """Base exception for database operations."""
    pass


class DatabaseConnectionError(DatabaseError):
    """Raised when a database connection fails."""
    pass


class QueryError(DatabaseError):
    """Raised when database query fails."""
    pass


@dataclass
class DatabaseConfig:
    """Base configuration for database connections."""
    host: str
    port: int


@dataclass
class MySQLConfig(DatabaseConfig):
    """MySQL-specific configuration."""
    database: str
    username: Optional[str] = None
    password: Optional[str] = None


@dataclass
class ScyllaConfig(DatabaseConfig):
    """Scylla/Cassandra-specific configuration."""
    keyspace: str


@dataclass
class TableInfo:
    """Information about a database table."""
    name: str
    schema: Optional[str] = None
    columns: Optional[List[str]] = None


@dataclass
class ColumnInfo:
    """Information about a database column."""
    name: str
    data_type: str
    is_nullable: bool
    is_primary_key: bool = False


class DatabaseClient(Protocol):
    """Protocol for database clients."""
    
    def connect(self) -> None:
        """Establish database connection."""
        ...
    
    def disconnect(self) -> None:
        """Close database connection."""
        ...
    
    def is_connected(self) -> bool:
        """Check if a connection is active."""
        ...
    
    def execute_query(self, query: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Execute a query and return results."""
        ...
    
    def get_tables(self) -> List[TableInfo]:
        """Get a list of tables in the database."""
        ...
    
    def get_table_schema(self, table_name: str) -> List[ColumnInfo]:
        """Get schema information for a specific table."""
        ...


class BaseDatabaseClient(ABC):
    """Abstract base class for database clients."""
    
    def __init__(self, config: DatabaseConfig):
        self.config = config
        self._connection = None
    
    @abstractmethod
    def connect(self) -> None:
        """Establish database connection."""
        pass
    
    @abstractmethod
    def disconnect(self) -> None:
        """Close database connection."""
        pass
    
    @abstractmethod
    def is_connected(self) -> bool:
        """Check if a connection is active."""
        pass
    
    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.disconnect()
