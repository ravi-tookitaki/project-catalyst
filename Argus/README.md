# Argus Environment Checker

Argus Environment Checker is a tool to validate environment consistency across repositories and databases for a given release and environment.

It automates checks across:
- Cloned GitHub repositories for specific release branches
- .env files per environment
- YAML config variables against validation rules
- MySQL and ScyllaDB DDLs against repo DDL files
- Seed data consistency with repo-provided data files
- Dynamic Spark job parameter tables to ensure required values are defined consistently

## Quick start

1) Create or choose an environment file in `envs/` (e.g., `envs/dev.env`).
2) Configure repository sources and rules in `configs/repos.yaml` and `configs/rules.yaml`.
3) Install dependencies:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

4) Run the main workflow:

```bash
# Run with specific environment file
./run_argus.py envs/dev.env

# Run with different log levels
./run_argus.py envs/prod.env --log-level INFO    # Default: shows high-level results only
./run_argus.py envs/prod.env --log-level DEBUG   # Verbose: shows detailed connection info
./run_argus.py envs/prod.env --log-level WARNING # Minimal: shows only warnings and errors
./run_argus.py envs/prod.env --log-level ERROR   # Critical: shows only errors
```

**Alternative CLI usage (legacy):**
```bash
export PYTHONPATH=src
python -m argus_env_checker.cli run --env envs/dev.env --rules configs/rules.yaml --repos configs/repos.yaml
```

## Project layout

See `ARCHITECTURE.md` for architectural details and conventions.

```
Argus/
├── README.md
├── ARCHITECTURE.md
├── AI_GUIDELINES.md
├── requirements.txt
├── run_argus.py              # Main workflow entry point
├── configs/
├── envs/
├── examples/                 # Usage examples and tests
├── src/
│   └── argus_env_checker/
│       ├── main.py          # Main workflow orchestrator
│       ├── cli/             # CLI components
│       ├── integrations/    # Database & Git clients
│       ├── checks/          # Validation modules
│       └── common/          # Shared types & utilities
└── tests/
```

## Workflow Stages

The Argus Environment Checker executes the following stages in sequence:

1. **Repository Download**: Intelligently clones GitHub repositories based on environment type and branch configuration
2. **Database Connectivity Tests**: Validates connections to MySQL and Scylla databases
3. **DDL Schema Validation**: Compares database schemas with repository DDL files for MySQL and Scylla databases
4. **Seed Data Validation**: Validates seed data consistency (placeholder)

### Repository Download Features

- **Smart Repository Updates**: Automatically detects existing repositories and pulls latest changes instead of re-cloning, significantly reducing download time for subsequent runs
- **Environment Type Filtering**: Only downloads repositories relevant to your environment type (dev/prod)
- **Branch Selection (optional)**: Uses the repository's default/current branch by default. You can still override per repository using environment variables
- **Git Timeout Protection**: 30-second timeout prevents hanging operations
- **Secure Authentication**: GitHub token-based authentication with credential management
- **Fallback Mechanism**: Automatically falls back to fresh clone if repository update fails

### DDL Schema Validation Features

- **Multi-Database Support**: Validates schemas for MySQL (Primary and Secondary) and Scylla databases
- **Repository Integration**: Compares live database schemas with DDL files from cloned repositories
- **Comprehensive Comparison**: Detects missing tables, extra tables, and schema mismatches
- **Configurable DDL Base Paths ONLY**: DDL discovery uses only `configs/rules.yaml` under `schema.ddl_base_paths`.
  - Searches multiple paths in order for each database type
  - No fallback to `repos.yaml` paths
- **Database-Specific DDL Extraction**: 
  - MySQL: Uses `SHOW CREATE TABLE` for accurate DDL extraction
  - Scylla: Reconstructs CREATE TABLE statements from system schema tables
- **Enhanced DDL Parsing**: 
  - Only processes .sql files containing CREATE TABLE statements
  - Extracts complete table definitions including indexes, constraints, and related statements
  - Groups all statements related to each table for comprehensive schema representation
- **Detailed Reporting**: 
  - Provides specific differences and error details for troubleshooting
  - **Unified Diff View**: Displays detailed unified diffs for schema mismatches to pinpoint exact differences
- **Flexible Repository Mapping**:
  - **MySQL**: Searches configurable base paths: `database/mysql/schema`, `db/mysql/ddl`, `sql/mysql`, etc.
  - **Scylla**: Searches configurable base paths: `database/scylla/schema`, `db/scylla/ddl`, `cql`, etc.
  - **Legacy Support**: Falls back to repository-specific paths from `repos.yaml` if needed

## Configuration

### Environment Files

#### Master Environment Template
- Use `.env.master` as a template for common parameters shared across environments
- Contains GitHub tokens, repository settings, and default database configurations
- Copy to `envs/master.env` and customize for your organization

#### Environment-Specific Files
- Place per-environment variables in `envs/*.env` (e.g., `envs/dev.env`, `envs/prod.env`)
- Override master settings as needed for each environment
- Required variables:
  - `ENV_NAME`: Environment identifier (can be any name like "performance", "dev", "prod-client-a")
  - `ENV_TYPE`: Environment type (`dev` or `prod`) - determines which helm charts to download
  - `GITHUB_TOKEN`: Personal access token for GitHub authentication (can be shared across environments)
  - Database connection details (MySQL, Scylla)

#### Environment Type System
The system uses `ENV_TYPE` to intelligently select repositories:
- **`ENV_TYPE=dev`**: Downloads dev helm charts (for dev, staging, performance environments)
- **`ENV_TYPE=prod`**: Downloads prod helm charts (for production client environments)

#### Optional Per-Repository Branch Override
By default, the repository's default/current branch is used. You can optionally override per repository using environment variables:
```bash
# Format: REPO_<REPOSITORY_NAME_UPPERCASE>_BRANCH=branch_name
REPO_TDSS_BRANCH=feature/new-feature
REPO_AMLS_BRANCH=hotfix/critical-fix
REPO_HELM_CHARTS_BRANCH=release/v2.0
```

### Repository Configuration

Configure your repositories in `configs/repos.yaml` with the following features:

#### Environment Type Filtering
Repositories can specify which environment types they support:
```yaml
# Only clone for dev-type environments
env_types: [dev]

# Only clone for prod-type environments  
env_types: [prod]
```

#### Current Repository Setup
- **tdss**: Main application repository (https://github.com/tookitaki/product-dss.git)
- **amls**: Analytics and ML services (https://github.com/tookitaki/product-amls.git)
- **helm-charts**: Dev helm charts (https://github.com/tookitaki/tt-helm-charts.git) - `env_types: [dev]`
- **helm-charts-prod**: Prod helm charts (https://github.com/tookitaki/tt-prod-helm-charts.git) - `env_types: [prod]`

#### Smart Repository Selection
Based on your `ENV_TYPE` setting:
- **Dev environments** (`ENV_TYPE=dev`): Downloads tdss, amls, helm-charts
- **Prod environments** (`ENV_TYPE=prod`): Downloads tdss, amls, helm-charts-prod

Example configuration (no release_branches):
```yaml
repos:
  - name: helm-charts
    url: https://github.com/tookitaki/tt-helm-charts.git
    paths:
      configs: charts
      helm_values: values
    env_types: [dev]  # Only clone for dev-type environments
```

## Environment Setup

- Use `.env.example` as a template for creating environment files
- Supports multiple database connections:
  - Primary MySQL: `MYSQL_*` variables
  - Secondary MySQL: `MYSQL2_*` variables (optional)
  - Scylla: `SCYLLA_*` variables (password optional)
- GitHub integration:
  - `GITHUB_TOKEN`: Personal access token for repository access
  - `GITHUB_CLONE_DIR`: Directory for cloned repositories (default: `./repos`)

## Logging and Reports

The tool provides structured logging with configurable verbosity levels and real-time console output showing stage-by-stage progress. Each stage completes independently, with dependent stages blocked only on critical failures.

- Real-time console output with ✅/❌ status indicators
- Detailed log file: `argus_workflow.log`
- Comprehensive summary report with failure details
- Stage-based execution with success/failure tracking

## Contributing

- Read `AI_GUIDELINES.md` for coding standards and instructions for AI tools.
- Directory-level `README.md` files document module boundaries and responsibilities.
