"""Scylla/Cassandra database integration client."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from cassandra.cluster import Cluster, NoHostAvailable, Session
from cassandra.policies import DCAwareRoundRobinPolicy

from ..common.database import (
    BaseDatabaseClient,
    ColumnInfo,
    QueryError,
    ScyllaConfig,
    TableInfo,
)

logger = logging.getLogger(__name__)


class ScyllaClient(BaseDatabaseClient):
    """Scylla/Cassandra database client for schema introspection and queries."""
    
    def __init__(self, config: ScyllaConfig):
        super().__init__(config)
        self.config: ScyllaConfig = config
        self._cluster: Optional[Cluster] = None
        self._session: Optional[Session] = None
    
    def connect(self) -> None:
        """Establish Scylla connection."""
        try:
            contact_points = [self.config.host]
            
            # Setup authentication if username/password provided
            auth_provider = None

            
            # Create a cluster with configuration
            self._cluster = Cluster(
                contact_points=contact_points,
                port=self.config.port,
                auth_provider=auth_provider,
                load_balancing_policy=DCAwareRoundRobinPolicy(),
                protocol_version=4,  # Explicitly set protocol version to avoid downgrading warnings
                connect_timeout=5,   # Reduce timeout for faster failure detection
                control_connection_timeout=5
            )
            
            # Connect to cluster and keyspace
            self._session = self._cluster.connect()
            
            # Set keyspace if provided
            if self.config.keyspace:
                self._session.set_keyspace(self.config.keyspace)
            
            logger.debug(f"Connected to Scylla keyspace: {self.config.keyspace}@{self.config.host}:{self.config.port}")
            
        except NoHostAvailable as e:
            error_msg = f"Failed to connect to Scylla: No hosts available - {e}"
            logger.error(error_msg)
            raise ConnectionError(error_msg) from e
        except Exception as e:
            error_msg = f"Failed to connect to Scylla: {e}"
            logger.error(error_msg)
            raise ConnectionError(error_msg) from e
    
    def disconnect(self) -> None:
        """Close Scylla connection."""
        if self._session:
            self._session.shutdown()
            self._session = None
        
        if self._cluster:
            self._cluster.shutdown()
            self._cluster = None
        
        logger.debug("Disconnected from Scylla database")
    
    def is_connected(self) -> bool:
        """Check if a Scylla connection is active."""
        return (self._cluster is not None and 
                not self._cluster.is_shutdown and 
                self._session is not None and 
                not self._session.is_shutdown)
    
    def execute_query(self, query: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        """Execute a Scylla CQL query and return results as a list of dictionaries."""
        if not self.is_connected():
            raise ConnectionError("Not connected to Scylla database")
        
        try:
            # Execute a query with parameters
            if params:
                result = self._session.execute(query, params)
            else:
                result = self._session.execute(query)
            
            # Convert rows to dictionaries
            results = []
            if result:
                for row in result:
                    # Convert Row object to dictionary using zip with column names
                    row_dict = dict(zip(result.column_names, row))
                    results.append(row_dict)
            
            return results
            
        except Exception as e:
            error_msg = f"Scylla query failed: {e}"
            logger.error(error_msg)
            raise QueryError(error_msg) from e
    
    def get_tables(self) -> List[TableInfo]:
        """Get a list of tables in the Scylla keyspace."""
        if not self.config.keyspace:
            raise QueryError("No keyspace specified for Scylla client")
        
        query = """
        SELECT table_name 
        FROM system_schema.tables 
        WHERE keyspace_name = %s
        """
        
        try:
            result = self._session.execute(query, [self.config.keyspace])
            
            tables = []
            for row in result:
                tables.append(TableInfo(
                    name=row.table_name,
                    schema=self.config.keyspace
                ))
            
            logger.debug(f"Found {len(tables)} tables in Scylla keyspace {self.config.keyspace}")
            return tables
            
        except Exception as e:
            error_msg = f"Failed to get Scylla tables: {e}"
            logger.error(error_msg)
            raise QueryError(error_msg) from e
    
    def get_table_schema(self, table_name: str) -> List[ColumnInfo]:
        """Get schema information for a specific Scylla table."""
        if not self.config.keyspace:
            raise QueryError("No keyspace specified for Scylla client")
        
        query = """
        SELECT column_name, type, kind
        FROM system_schema.columns 
        WHERE keyspace_name = %s AND table_name = %s
        """
        
        try:
            result = self._session.execute(query, [self.config.keyspace, table_name])
            
            columns = []
            for row in result:
                columns.append(ColumnInfo(
                    name=row.column_name,
                    data_type=row.type,
                    is_nullable=True,  # Cassandra doesn't have NOT NULL constraints
                    is_primary_key=(row.kind == 'partition_key' or row.kind == 'clustering')
                ))
            
            logger.debug(f"Found {len(columns)} columns in Scylla table {table_name}")
            return columns
            
        except Exception as e:
            error_msg = f"Failed to get Scylla table schema for {table_name}: {e}"
            logger.error(error_msg)
            raise QueryError(error_msg) from e
    
    def test_connection(self) -> bool:
        """Test the Scylla connection by executing a simple query."""
        try:
            # Query system tables to test connection
            result = self.execute_query("SELECT release_version FROM system.local")
            return len(result) > 0
        except (ConnectionError, QueryError):
            return False
    
    def get_table_ddl(self, table_name: str) -> str:
        """Get the CREATE TABLE DDL statement for a specific Scylla table."""
        if not self.is_connected():
            raise ConnectionError("Not connected to Scylla database")
        
        if not self.config.keyspace:
            raise QueryError("No keyspace specified for Scylla client")
        
        try:
            # Query system_schema.tables for table definition
            query = """
            SELECT table_name, bloom_filter_fp_chance, caching, comment, compaction, 
                   compression, crc_check_chance, dclocal_read_repair_chance, 
                   default_time_to_live, gc_grace_seconds, max_index_interval, 
                   memtable_flush_period_in_ms, min_index_interval, read_repair_chance, 
                   speculative_retry
            FROM system_schema.tables 
            WHERE keyspace_name = %s AND table_name = %s
            """
            
            table_result = self._session.execute(query, [self.config.keyspace, table_name])
            table_row = table_result.one()
            
            if not table_row:
                raise QueryError(f"Table {table_name} not found in keyspace {self.config.keyspace}")
            
            # Get column definitions
            columns_query = """
            SELECT column_name, type, kind, position, clustering_order
            FROM system_schema.columns 
            WHERE keyspace_name = %s AND table_name = %s
            """
            
            columns_result = self._session.execute(columns_query, [self.config.keyspace, table_name])
            # Sort client-side by position to preserve order without using ORDER BY in system tables
            columns = sorted(list(columns_result), key=lambda c: (getattr(c, 'position', 0) or 0))
            
            # Build CREATE TABLE statement
            ddl_parts = [f"CREATE TABLE {self.config.keyspace}.{table_name} ("]
            
            # Add column definitions
            column_defs = []
            partition_keys = []
            clustering_keys = []
            
            for col in columns:
                column_def = f"    {col.column_name} {col.type}"
                column_defs.append(column_def)
                
                if col.kind == 'partition_key':
                    partition_keys.append((col.position, col.column_name))
                elif col.kind == 'clustering':
                    clustering_keys.append((col.position, col.column_name, col.clustering_order))
            
            ddl_parts.append(",\n".join(column_defs))
            
            # Add PRIMARY KEY
            if partition_keys or clustering_keys:
                partition_keys.sort(key=lambda x: x[0])
                clustering_keys.sort(key=lambda x: x[0])
                
                pk_parts = []
                if partition_keys:
                    if len(partition_keys) == 1:
                        pk_parts.append(partition_keys[0][1])
                    else:
                        pk_parts.append(f"({', '.join([pk[1] for pk in partition_keys])})")
                
                if clustering_keys:
                    pk_parts.extend([ck[1] for ck in clustering_keys])
                
                ddl_parts.append(f",\n    PRIMARY KEY ({', '.join(pk_parts)})")
            
            ddl_parts.append(")")
            
            # Add table options if they exist
            options = []
            if table_row.bloom_filter_fp_chance != 0.01:  # Default value
                options.append(f"bloom_filter_fp_chance = {table_row.bloom_filter_fp_chance}")
            if table_row.gc_grace_seconds != 864000:  # Default value
                options.append(f"gc_grace_seconds = {table_row.gc_grace_seconds}")
            
            if options:
                ddl_parts.append(f"\nWITH {' AND '.join(options)}")
            
            ddl = "\n".join(ddl_parts) + ";"
            
            logger.debug(f"Retrieved DDL for Scylla table {table_name}")
            return ddl
            
        except Exception as e:
            error_msg = f"Failed to get DDL for Scylla table {table_name}: {e}"
            logger.error(error_msg)
            raise QueryError(error_msg) from e
    
    def get_all_tables_ddl(self) -> Dict[str, str]:
        """Get DDL statements for all tables in the Scylla keyspace."""
        tables = self.get_tables()
        ddl_map = {}
        
        for table in tables:
            try:
                ddl_map[table.name] = self.get_table_ddl(table.name)
            except QueryError as e:
                logger.warning(f"Failed to get DDL for table {table.name}: {e}")
                ddl_map[table.name] = f"-- ERROR: {e}"
        
        logger.info(f"Retrieved DDL for {len(ddl_map)} Scylla tables")
        return ddl_map


def create_scylla_client_from_env(env_vars: Dict[str, str], prefix: str = "SCYLLA") -> ScyllaClient:
    """Create Scylla client from environment variables.
    
    Args:
        env_vars: Dictionary of environment variables
        prefix: Prefix for Scylla environment variables (e.g., "SCYLLA")
    
    Returns:
        Configured ScyllaClient instance
    """
    # Parse contact points (can be comma-separated)
    contact_points = env_vars[f"{prefix}_CONTACT_POINTS"]
    host = contact_points.split(',')[0].strip()  # Use first contact point as host
    
    config = ScyllaConfig(
        host=host,
        port=int(env_vars[f"{prefix}_PORT"]),
        keyspace=env_vars[f"{prefix}_KEYSPACE"]
    )
    
    return ScyllaClient(config)
