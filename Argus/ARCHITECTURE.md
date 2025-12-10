# Architecture

This document describes the architecture and conventions of the Argus Environment Checker.

## Overview

- Purpose: Validate environments by cross-checking repo state, configuration, database schema, seed data, and dynamic Spark parameters.
- Style: Python package with main workflow orchestrator and CLI entry points.
- Key layers:
  - Main Workflow: Stage-based orchestration with comprehensive logging (`main.py`)
  - CLI: Command-line interface and argument parsing
  - Integrations: GitHub and databases (MySQL, Scylla) with thin client wrappers
  - Checks: Encapsulated, composable check modules
  - Common: Shared types, exceptions, and utilities
  - Config: Declarative inputs via YAML and `.env`

## High-level flow

```mermaid
flowchart TD
  A[Load .env] --> A1[Parse ENV_TYPE & ENV_NAME]
  A1 --> B[Stage 1: Repository Download]
  B --> B1[Filter repos by env_types]
  B1 --> B2[Configure GitHub authentication]
  B2 --> B3[Clone repos with branch overrides]
  B3 --> B4[30s timeout protection]
  B4 --> C[Stage 2: Database Connectivity]
  C --> C1[Test MySQL Primary]
  C --> C2[Test MySQL Secondary]
  C --> C3[Test Scylla]
  C1 --> D{Connectivity OK?}
  C2 --> D
  C3 --> D
  D -->|Yes| E[Stage 3: Schema Validation]
  D -->|No| E2[Block dependent stages]
  E --> E1[Extract DDL from MySQL1/MySQL2/Scylla]
  E1 --> E2[Parse DDL files from repositories]
  E2 --> E3[Compare schemas & detect differences]
  E3 --> F[Stage 4: Seed Data Validation]
  F --> F1[Seed data compare]
  F1 --> G[Comprehensive Report]
  E2 --> G
```

## Directories

- `run_argus.py`: Main workflow entry point with Python path setup
- `src/argus_env_checker/main.py`: Workflow orchestrator with stage-based execution
- `src/argus_env_checker/cli/`: CLI orchestration and argument parsing
- `src/argus_env_checker/integrations/`: External systems (GitHub, MySQL, Scylla)
  - `github.py`: GitHub client with environment type filtering, branch overrides, and secure authentication
  - `mysql.py`: MySQL client with connection management, schema introspection, and DDL extraction
  - `scylla.py`: Scylla/Cassandra client with CQL support and DDL reconstruction
- `src/argus_env_checker/checks/`: Check modules for env, repos, schema, seed data, spark params
  - `ddl_validation.py`: DDL schema validation with repository comparison and difference detection
- `src/argus_env_checker/common/`: Shared types, exceptions, and database protocols
  - `database.py`: Database configuration classes and client protocols
- `configs/`: Configuration files with environment type support
  - `repos.yaml`: Repository sources with env_types filtering and branch configurations
  - `rules.yaml`: Validation rules for environment consistency checks
- `envs/`: Environment-specific variables (gitignored for security)
  - Support for ENV_TYPE (dev/prod) and per-repository branch overrides
- `.env.master`: Master template with common parameters (GitHub tokens, database configs)
- `.env.example`: Environment-specific template with security guidelines
- `examples/`: Usage examples and connectivity tests
  - `ddl_validation_example.py`: Standalone example of DDL validation functionality

## Design principles

- **Single Responsibility**: Each check module focuses on one domain
- **Stage-based Execution**: Independent stages with controlled dependencies
- **Resilient Workflow**: Each stage completes fully regardless of internal failures
- **Declarative Config**: Rules and repo sources defined in YAML
- **Deterministic**: Checks are idempotent and produce clear pass/fail output
- **Dependency Injection**: Database clients injected into check modules
- **Thin Integrations**: Minimal business logic in integration layers
- **Environment Type Filtering**: Smart repository selection based on dev/prod environment types
- **Secure Authentication**: GitHub token-based authentication with credential management
- **Timeout Protection**: Git operations protected with 30-second timeouts
- **Branch Flexibility**: Per-repository branch overrides via environment variables
- **Comprehensive Logging**: Structured logging with real-time progress and detailed reports
- **Testable**: Each check has unit tests, integrations mocked; DB checks have optional integration tests

## Data contracts

- `.env` keys: declared in `AI_GUIDELINES.md` and referenced in `rules.yaml`.
- `rules.yaml`: Define required keys, formats, and cross-field invariants.
- `repos.yaml`: Define repositories and release branches.

## Reporting

- **Real-time Console Output**: Progress indicators with ✅/❌ status symbols
- **Structured Logging**: Timestamped logs to both console and `argus_workflow.log`
- **Stage-based Results**: Success/failure tracking per workflow stage
- **Comprehensive Summary**: Final report with detailed failure descriptions
- **Future**: JSON report artifacts (TBD path `./reports/`), HTML reports

## Database Integration

- **Multiple MySQL Support**: Primary (`MYSQL_*`) and secondary (`MYSQL2_*`) connections
- **Scylla/Cassandra Support**: Optional authentication, keyspace-based operations
- **Connection Management**: Context managers for automatic cleanup
- **Schema Introspection**: Table and column metadata extraction
- **DDL Extraction**: 
  - MySQL: Uses `SHOW CREATE TABLE` for accurate DDL statements
  - Scylla: Reconstructs CREATE TABLE from system schema metadata
- **Repository DDL Parsing**: Intelligent parsing of .sql files from repository directories
- **Schema Comparison**: Detects missing tables, extra tables, and schema mismatches
- **Error Handling**: Domain-specific exceptions with detailed error messages

## DDL Validation Architecture

The DDL validation system follows a three-phase approach:

1. **Extraction Phase**: 
   - Connects to live databases (MySQL1/AMLS, MySQL2/TDSS, Scylla/AMLS)
   - Extracts current schema definitions using database-specific methods
   - Handles connection errors and missing tables gracefully

2. **Parsing Phase**:
   - Uses configurable DDL base paths from `configs/rules.yaml` for flexible schema discovery
   - Searches multiple base paths in order: `database/mysql/schema`, `db/mysql/ddl`, `sql/mysql`, etc.
   - Only processes .sql files containing CREATE TABLE statements for efficiency
   - Extracts complete table definitions including indexes, constraints, and related statements
   - Groups all statements related to each table for comprehensive schema representation
   - Falls back to legacy repository-specific paths if no files found in configured paths
   - Normalizes DDL syntax for cross-database comparison

3. **Comparison Phase**:
   - Compares database schemas with repository definitions
   - Identifies three types of differences:
     - `missing_in_db`: Tables defined in repository but not in database
     - `missing_in_repo`: Tables in database but not in repository
     - `schema_mismatch`: Tables exist in both but with different schemas
   - Provides detailed difference descriptions for troubleshooting

## Future Enhancements

- Parallelized checks within stages
- Rich HTML report generation
- Pluggable check registry
- Configuration validation
- Performance metrics and timing
- Integration with CI/CD pipelines
