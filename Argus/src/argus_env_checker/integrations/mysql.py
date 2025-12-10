"""MySQL database integration client."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import mysql.connector
from mysql.connector import Error as MySQLError

from ..common.database import (
    BaseDatabaseClient,
    ColumnInfo,
    DatabaseConnectionError,
    MySQLConfig,
    QueryError,
    TableInfo,
)

logger = logging.getLogger(__name__)


class MySQLClient(BaseDatabaseClient):
    """MySQL database client for schema introspection and queries."""
    
    def __init__(self, config: MySQLConfig):
        super().__init__(config)
        self.config: MySQLConfig = config
        self._connection: Optional[mysql.connector.MySQLConnection] = None
    
    def connect(self) -> None:
        """Establish MySQL connection."""
        try:
            connection_params = {
                'host': self.config.host,
                'port': self.config.port,
                'database': self.config.database,
                'user': self.config.username,
                'autocommit': True,
            }
            
            # Only add password if provided
            if self.config.password:
                connection_params['password'] = self.config.password
            
            self._connection = mysql.connector.connect(**connection_params)
            logger.debug(f"Connected to MySQL database: {self.config.database}@{self.config.host}:{self.config.port}")
            
        except MySQLError as e:
            error_msg = f"Failed to connect to MySQL: {e}"
            logger.error(error_msg)
            raise ConnectionError(error_msg) from e
    
    def disconnect(self) -> None:
        """Close MySQL connection."""
        if self._connection and self._connection.is_connected():
            self._connection.close()
            self._connection = None
            logger.debug("Disconnected from MySQL database")
    
    def is_connected(self) -> bool:
        """Check if MySQL connection is active."""
        return self._connection is not None and self._connection.is_connected()
    
    def execute_query(self, query: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Execute a MySQL query and return results as list of dictionaries."""
        if not self.is_connected():
            raise ConnectionError("Not connected to MySQL database")
        
        try:
            cursor = self._connection.cursor(dictionary=True)
            cursor.execute(query, params or {})
            
            # Handle SELECT queries
            if query.strip().upper().startswith('SELECT'):
                results = cursor.fetchall()
                cursor.close()
                return results
            else:
                # Handle non-SELECT queries (INSERT, UPDATE, DELETE, etc.)
                cursor.close()
                return []
                
        except MySQLError as e:
            error_msg = f"MySQL query failed: {e}"
            logger.error(error_msg)
            raise QueryError(error_msg) from e
    
    def get_tables(self) -> List[TableInfo]:
        """Get list of tables in the MySQL database."""
        query = """
        SELECT TABLE_NAME as name, TABLE_SCHEMA as schema_name
        FROM INFORMATION_SCHEMA.TABLES 
        WHERE TABLE_SCHEMA = %s AND TABLE_TYPE = 'BASE TABLE'
        ORDER BY TABLE_NAME
        """
        
        try:
            cursor = self._connection.cursor(dictionary=True)
            cursor.execute(query, (self.config.database,))
            results = cursor.fetchall()
            cursor.close()
            
            tables = []
            for row in results:
                tables.append(TableInfo(
                    name=row['name'],
                    schema=row['schema_name']
                ))
            
            logger.debug(f"Found {len(tables)} tables in MySQL database {self.config.database}")
            return tables
            
        except MySQLError as e:
            error_msg = f"Failed to get MySQL tables: {e}"
            logger.error(error_msg)
            raise QueryError(error_msg) from e
    
    def get_table_schema(self, table_name: str) -> List[ColumnInfo]:
        """Get schema information for a specific MySQL table."""
        query = """
        SELECT 
            COLUMN_NAME as name,
            DATA_TYPE as data_type,
            IS_NULLABLE as is_nullable,
            COLUMN_KEY as column_key
        FROM INFORMATION_SCHEMA.COLUMNS 
        WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s
        ORDER BY ORDINAL_POSITION
        """
        
        try:
            cursor = self._connection.cursor(dictionary=True)
            cursor.execute(query, (self.config.database, table_name))
            results = cursor.fetchall()
            cursor.close()
            
            columns = []
            for row in results:
                columns.append(ColumnInfo(
                    name=row['name'],
                    data_type=row['data_type'],
                    is_nullable=row['is_nullable'] == 'YES',
                    is_primary_key=row['column_key'] == 'PRI'
                ))
            
            logger.debug(f"Found {len(columns)} columns in MySQL table {table_name}")
            return columns
            
        except MySQLError as e:
            error_msg = f"Failed to get MySQL table schema for {table_name}: {e}"
            logger.error(error_msg)
            raise QueryError(error_msg) from e
    
    def test_connection(self) -> bool:
        """Test the MySQL connection by executing a simple query."""
        try:
            result = self.execute_query("SELECT 1 as test")
            return len(result) == 1 and result[0]['test'] == 1
        except (ConnectionError, QueryError):
            return False
    
    def get_table_ddl(self, table_name: str) -> str:
        """Get the CREATE TABLE DDL statement for a specific MySQL table."""
        if not self.is_connected():
            raise ConnectionError("Not connected to MySQL database")
        
        try:
            cursor = self._connection.cursor()
            cursor.execute(f"SHOW CREATE TABLE `{table_name}`")
            result = cursor.fetchone()
            cursor.close()
            
            if result and len(result) >= 2:
                # SHOW CREATE TABLE returns (table_name, create_statement)
                ddl = result[1]
                logger.debug(f"Retrieved DDL for MySQL table {table_name}")
                return ddl
            else:
                raise QueryError(f"No DDL found for table {table_name}")
                
        except MySQLError as e:
            error_msg = f"Failed to get DDL for MySQL table {table_name}: {e}"
            logger.error(error_msg)
            raise QueryError(error_msg) from e
    
    def get_all_tables_ddl(self) -> Dict[str, str]:
        """Get DDL statements for all tables in the MySQL database."""
        tables = self.get_tables()
        ddl_map = {}
        
        for table in tables:
            try:
                ddl_map[table.name] = self.get_table_ddl(table.name)
            except QueryError as e:
                logger.warning(f"Failed to get DDL for table {table.name}: {e}")
                ddl_map[table.name] = f"-- ERROR: {e}"
        
        logger.info(f"Retrieved DDL for {len(ddl_map)} MySQL tables")
        return ddl_map


def create_mysql_client_from_env(env_vars: Dict[str, str], prefix: str = "MYSQL") -> MySQLClient:
    """Create MySQL client from environment variables.
    
    Args:
        env_vars: Dictionary of environment variables
        prefix: Prefix for MySQL environment variables (e.g., "MYSQL", "MYSQL2")
    
    Returns:
        Configured MySQLClient instance
    """
    config = MySQLConfig(
        host=env_vars[f"{prefix}_HOST"],
        port=int(env_vars[f"{prefix}_PORT"]),
        database=env_vars[f"{prefix}_DATABASE"],
        username=env_vars[f"{prefix}_USER"],
        password=env_vars.get(f"{prefix}_PASSWORD")  # Optional
    )
    
    return MySQLClient(config)
