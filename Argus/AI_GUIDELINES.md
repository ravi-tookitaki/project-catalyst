# AI Guidelines

These instructions guide both human contributors and AI tools (agents and assistants).

## Roles

- Use an Agent for:
  - Boilerplate generation of new check modules, integrations, or CLI options
  - Multi-file scaffolding following patterns in this repo
- Use an Assistant for:
  - Implementing a specific function
  - Refactoring and writing tests
  - Debugging failures

## AI Tool Execution Policy

**CRITICAL**: AI tools must NEVER automatically run code, tests, or commands without explicit user permission:

- **Code Changes Only**: AI tools should only apply code changes, create files, and update documentation
- **No Automatic Execution**: Never run `python`, `pytest`, `./run_argus.py`, or any other executable commands
- **User-Controlled Testing**: Let users run tests and code themselves to verify changes
- **Exception**: Only run commands if explicitly requested by the user and marked as safe
- **Focus on Implementation**: Concentrate on writing correct, well-tested code that users can run when ready

## Coding standards

- Python version: 3.10+
- Formatting: Black + isort (lines 88)
- Docstrings: Google-style for all public functions and classes
- Typing: Use `from __future__ import annotations` and full type hints
- Errors: Raise domain-specific exceptions; avoid bare exceptions
- Logging: Use `logging` library with structured messages
- No secrets in code. Use `.env` and environment variables

## Library preferences

- CLI: `typer` (or `click` as fallback)
- Git: `GitPython`
- MySQL: `mysql-connector-python`
- ScyllaDB: `cassandra-driver`
- YAML: `pyyaml`
- Env: `python-dotenv`
- Tests: `pytest`

## Project patterns

- **Idempotent Checks**: Each check module must be idempotent and accept dependency-injected clients
- **Thin CLI**: No business logic in CLI; limit to orchestration and I/O
- **Thin Integrations**: Keep integrations thin; focus on connection and basic operations
- **Common Types**: Put cross-cutting constants and types into `src/argus_env_checker/common/`
- **Context Managers**: Always use context managers for database connections
- **Structured Logging**: Use structured logging with clear success/failure indicators
- **Environment Driven**: Create clients from environment variables using factory functions
- **Domain Exceptions**: Raise domain-specific exceptions with detailed error messages

## Documentation Update Requirements

**CRITICAL**: When implementing new features or major changes, AI tools MUST update relevant documentation files:

- **README.md**: Update quick start, project layout, and feature descriptions
- **ARCHITECTURE.md**: Update flow diagrams, directory structure, and design principles
- **Module README.md files**: Update responsibilities and API descriptions
- **AI_GUIDELINES.md**: Update coding standards and library preferences if changed

Documentation updates should:
- Reflect actual implementation, not planned features
- Include new CLI commands, workflow stages, or configuration options
- Update directory structures and file purposes
- Add new environment variables or configuration requirements
- Document new dependencies and their purposes

## How to prompt AI for this repo

- Always include:
  - The target environment file `envs/<env>.env`
  - `configs/repos.yaml` and `configs/rules.yaml`
  - The exact function or module to modify
- Mention the architectural rules above and keep to existing patterns
- **After implementation**: Update documentation to reflect changes

## Implementation Patterns

### Database Client Usage
```python
# Environment-based client creation
from argus_env_checker.integrations import create_mysql_client_from_env
from dotenv import load_dotenv

load_dotenv('envs/dev.env')
env_vars = dict(os.environ)
mysql_client = create_mysql_client_from_env(env_vars, "MYSQL")

# Context manager usage
with mysql_client:
    tables = mysql_client.get_tables()
    for table in tables:
        schema = mysql_client.get_table_schema(table.name)
```

### GitHub Integration Usage
```python
# Environment-based client creation
from argus_env_checker.integrations import create_github_client_from_env, load_repository_configs_from_yaml
from dotenv import load_dotenv

load_dotenv('envs/dev.env')
env_vars = dict(os.environ)
github_client = create_github_client_from_env(env_vars)

# Repository configuration loading
repo_configs = load_repository_configs_from_yaml(Path("configs/repos.yaml"))

# Clone repositories for environment
environment = env_vars.get("ENV_NAME", "dev")
cloned_repos = github_client.clone_repositories(repo_configs, environment)

# Access cloned repository paths
for repo in cloned_repos:
    ddl_path = repo.paths.get('ddl_mysql')  # Access DDL files
    seed_path = repo.paths.get('seed_data')  # Access seed data
```

### Check Module Pattern
```python
# checks/example_check.py
from argus_env_checker.common import DatabaseClient
from argus_env_checker.common.database import QueryError

def validate_example(mysql_client: DatabaseClient) -> dict:
    """Idempotent check that validates example data."""
    try:
        result = mysql_client.execute_query("SELECT COUNT(*) as count FROM example_table")
        return {"status": "success", "count": result[0]["count"]}
    except QueryError as e:
        return {"status": "failed", "error": str(e)}
```

### Error Handling Pattern
```python
from argus_env_checker.common.database import ConnectionError, QueryError

try:
    # Database operation
    result = client.execute_query(query)
except ConnectionError as e:
    logger.error(f"Connection failed: {e}")
    return {"status": "connection_failed", "error": str(e)}
except QueryError as e:
    logger.error(f"Query failed: {e}")
    return {"status": "query_failed", "error": str(e)}
```

### Testing Patterns
```python
# tests/test_example.py
import pytest
from unittest.mock import Mock
from argus_env_checker.checks.example_check import validate_example

def test_validate_example_success():
    mock_client = Mock()
    mock_client.execute_query.return_value = [{"count": 5}]
    
    result = validate_example(mock_client)
    
    assert result["status"] == "success"
    assert result["count"] == 5
```

## Configuration File Patterns

### Environment Variables (.env)
```bash
# Environment Configuration (required)
ENV_NAME=performance  # Can be any name (performance, dev, prod-client-a)
ENV_TYPE=dev         # Must be 'dev' or 'prod' - determines helm charts

# GitHub Configuration (required)
GITHUB_TOKEN=ghp_your_personal_access_token_here  # NEVER commit to git!
GITHUB_CLONE_DIR=./repos

# Per-Repository Branch Overrides (optional)
REPO_TDSS_BRANCH=feature/new-feature
REPO_AMLS_BRANCH=hotfix/critical-fix
REPO_HELM_CHARTS_BRANCH=release/v2.0

# Database connections (required)
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=secret
MYSQL_DATABASE=myapp

# Optional secondary MySQL
MYSQL2_HOST=replica.example.com
MYSQL2_PORT=3306
MYSQL2_USER=readonly
MYSQL2_PASSWORD=
MYSQL2_DATABASE=myapp_replica

# Scylla (password optional)
SCYLLA_CONTACT_POINTS=127.0.0.1,127.0.0.2
SCYLLA_PORT=9042
SCYLLA_USERNAME=cassandra
SCYLLA_PASSWORD=
SCYLLA_KEYSPACE=myapp_ks
```

### Repository Configuration (repos.yaml)
```yaml
repos:
  # Main application repositories (always cloned)
  - name: tdss
    url: https://github.com/tookitaki/product-dss.git
    paths:
      ddl_mysql: database/mysql/schema
      ddl_scylla: database/scylla/schema
      seed_data: database/seed
      configs: config

  # Environment type filtered repositories
  - name: helm-charts
    url: https://github.com/tookitaki/tt-helm-charts.git
    paths:
      configs: charts
      helm_values: values
    env_types: [dev]  # Only clone for ENV_TYPE=dev

  - name: helm-charts-prod
    url: https://github.com/tookitaki/tt-prod-helm-charts.git
    paths:
      configs: charts
      helm_values: values
    env_types: [prod]  # Only clone for ENV_TYPE=prod
```

## GitHub Integration Patterns

### Environment Type System
- **ENV_TYPE**: Must be 'dev' or 'prod' - determines which helm charts repositories to clone
- **ENV_NAME**: Can be any name (performance, dev, prod-client-a) - used for branch selection
- **Repository Filtering**: Use `env_types` field in repos.yaml to control which repositories are cloned based on ENV_TYPE

### Branch Selection and Overrides
```python
# By default, the repository's default/current branch is used.
# You can optionally override branches per repository with environment variables.
REPO_TDSS_BRANCH=feature/new-feature
REPO_AMLS_BRANCH=hotfix/critical-fix
REPO_HELM_CHARTS_BRANCH=release/v2.0

# Pattern: REPO_{REPOSITORY_NAME_UPPER}_BRANCH
# Repository name is converted to uppercase with hyphens replaced by underscores
```

### GitHub Authentication Security
- **NEVER commit GitHub tokens** to version control
- Use `.env` files (gitignored) for token storage
- Configure git credential helper for secure authentication
- Add 30-second timeout to prevent hanging on inaccessible repositories

### GitHub Client Usage
```python
from argus_env_checker.integrations.github import create_github_client_from_env

# Create client with environment variables
github_client = create_github_client_from_env(env_vars)

# Clone/update repositories with smart optimization:
# - Existing repositories are updated (fetch + pull) instead of re-cloned
# - New repositories are cloned fresh
# - Automatic fallback to fresh clone if update fails
cloned_repos = github_client.clone_repositories(
    repo_configs, 
    environment=env_vars.get('ENV_NAME', 'dev'),
    env_type=env_vars.get('ENV_TYPE', 'dev'),
    env_vars=env_vars
)
```

### Validation Rules (rules.yaml)
```yaml
env_variables:
  required:
    - ENV_NAME
    - ENV_TYPE
    - GITHUB_TOKEN
    - MYSQL_HOST
    - MYSQL_DATABASE
    - SCYLLA_KEYSPACE
  optional:
    - MYSQL2_HOST
    - SCYLLA_PASSWORD
  formats:
    MYSQL_PORT: "^[0-9]+$"
    SCYLLA_PORT: "^[0-9]+$"

schema_checks:
  mysql:
    required_tables:
      - users
      - sessions
      - audit_log
  scylla:
    required_keyspaces:
      - analytics
      - events
```

## Example prompts

- "Add a new check in `checks/seed_data` to verify table X's rows match `data/seed/x.csv`"
- "Implement `MySQLSchemaClient.get_tables()` with pagination and return in normalized form"
- "Extend CLI to support `--report-json ./reports/out.json`"
- "Create main workflow orchestrator with stage-based execution and update all relevant documentation"
- "Add database connectivity scaffolding for MySQL and Scylla, then update README and ARCHITECTURE docs"
- "Implement GitHub repository cloning with environment type filtering and per-repository branch overrides"
- "Add secure GitHub token authentication with credential helper and timeout protection"
- "Create environment type system to separate dev and prod helm charts repositories"
- "Update all documentation files (README, ARCHITECTURE, AI_GUIDELINES) with new GitHub integration features"
- "Add support for flexible environment naming with ENV_NAME and ENV_TYPE separation"

## Security Requirements

### GitHub Token Management
- **NEVER commit GitHub tokens** to version control under any circumstances
- Always use `.env` files (gitignored) for sensitive credentials
- Include security warnings in template files (`.env.master`, `.env.example`)
- Configure git credential helper for secure authentication
- Use environment variables for all sensitive configuration

### Environment File Security
- Keep `.env` files in gitignore
- Use `.env.master` as a template without sensitive data
- Document security requirements in comments
- Separate environment-specific from common configuration
