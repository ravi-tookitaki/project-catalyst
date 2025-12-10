# CLI

Typer-based command-line interface for orchestrating environment checks.

## Usage Patterns

### Main Workflow (Recommended)
Use the main workflow orchestrator for comprehensive stage-based execution:
```bash
# Run with default dev.env
./run_argus.py

# Or specify environment file
./run_argus.py envs/prod.env
```

### Legacy CLI (Advanced)
Direct CLI usage for specific operations:
```bash
export PYTHONPATH=src
python -m argus_env_checker.cli run \
  --env envs/dev.env \
  --rules configs/rules.yaml \
  --repos configs/repos.yaml
```

## Integration with Main Workflow

- **Main Workflow**: Uses `src/argus_env_checker/main.py` for stage-based orchestration
- **CLI Module**: Provides granular command-line operations
- **Entry Point**: `run_argus.py` handles Python path setup and delegates to main workflow

## Command Structure

- `run`: Execute environment validation checks
- Future commands: `validate-config`, `test-connectivity`, `generate-report`

## Design Principles

- **Orchestration Only**: CLI contains no business logic, only I/O and coordination
- **Dependency Injection**: CLI creates and injects clients into check modules
- **Structured Output**: All commands produce structured, parseable output
