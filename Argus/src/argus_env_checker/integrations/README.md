# Integrations

Thin integration layer for external systems. Each integration provides typed clients for use by check modules.

## Database Integrations

### MySQL (`mysql.py`)
- **MySQLClient**: Connection management, schema introspection, query execution, DDL extraction
- **Features**: 
  - Multiple connection support with primary (`MYSQL_*`) and secondary (`MYSQL2_*`) configurations
  - Optional authentication and SSL support
  - Context managers for automatic connection cleanup
  - **DDL Extraction**: `get_table_ddl()` and `get_all_tables_ddl()` methods using `SHOW CREATE TABLE`
  - Schema introspection with table and column metadata
- **Factory**: `create_mysql_client_from_env(env_vars, prefix)` for environment-based setup
- **Usage**: Supports both primary and secondary MySQL database connections for multi-database validation

### Scylla/Cassandra (`scylla.py`)
- **ScyllaClient**: CQL query execution, keyspace operations, schema introspection, DDL reconstruction
- **Features**: 
  - Optional authentication with username/password
  - Contact point management and cluster configuration
  - Context managers for automatic connection cleanup
  - **DDL Reconstruction**: `get_table_ddl()` and `get_all_tables_ddl()` methods that reconstruct CREATE TABLE statements from system schema tables
  - Schema introspection with table and column metadata extraction
  - Keyspace-based operations with automatic keyspace selection
- **Factory**: `create_scylla_client_from_env(env_vars, prefix)` for environment-based setup
- **Usage**: Single Scylla connection with `SCYLLA_*` environment variables for keyspace validation

### GitHub (`github.py`)
- **GitHubClient**: Repository cloning, branch management, authentication
- **Features**:
  - Smart repository updates with automatic detection of existing repositories
  - Environment-based branch selection and filtering
  - Secure token-based authentication
  - Git timeout protection and fallback mechanisms
  - Per-repository configuration support
- **Factory**: `create_github_client_from_env(env_vars)` for environment-based setup
- **Usage**: Automated repository cloning and updates for DDL validation workflows

## Future Integrations

- **Spark**: Dynamic parameter validation
- **Additional Database Systems**: PostgreSQL, MongoDB support
- **CI/CD Platforms**: Jenkins, GitHub Actions integration

## Design Principles

- **Thin Layer**: Minimal business logic, focus on connection and basic operations
- **Typed Clients**: All clients implement common protocols from `common.database`
- **Context Managers**: Automatic resource cleanup with `with` statements
- **Environment Driven**: Factory functions create clients from environment variables
- **Error Handling**: Domain-specific exceptions with detailed error messages
