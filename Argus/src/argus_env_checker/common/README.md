# Common

Shared utilities, constants, exception classes, and typed protocols for clients.

## Database Types (`database.py`)

### Configuration Classes
- **DatabaseConfig**: Base configuration with host, port, username, password
- **MySQLConfig**: MySQL-specific configuration with database name
- **ScyllaConfig**: Scylla-specific configuration with keyspace name

### Data Models
- **TableInfo**: Table metadata (name, schema, columns)
- **ColumnInfo**: Column metadata (name, type, nullable, primary key)

### Protocols and Base Classes
- **DatabaseClient**: Protocol defining standard database operations
- **BaseDatabaseClient**: Abstract base class with context manager support

### Exception Hierarchy
- **DatabaseError**: Base exception for all database operations
- **ConnectionError**: Raised when database connections fail
- **QueryError**: Raised when database queries fail

## Design Principles

- **Protocol-based**: Use protocols for type checking and dependency injection
- **Dataclass Configuration**: Immutable configuration objects
- **Context Manager Support**: Automatic resource cleanup
- **Domain-specific Exceptions**: Clear error categorization for better debugging
