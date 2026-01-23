# Environment Configuration Files

This directory contains environment-specific configuration files for the `deploy_jsons.py` script.

## Structure

Each environment has its own YAML file with the following structure:

```yaml
name_suffix: "suffix to append to pipeline names"
tdss_import_url: "https://env-tdss-api.tookitaki.dev/v1/pipeline/import/1"
auth_token: "authentication token for the environment"

param:
  connectorHiveSchema: "..."
  connectorHiveThriftUri: "..."
  # ... all other connector and persister parameters
```

## Available Environments

- **performance.yaml** - Production performance environment (fully configured)
- **staging.yaml** - Staging environment (template with placeholders)
- **dev.yaml** - Development environment (template with placeholders)

## Adding a New Environment

1. Create a new YAML file: `envs/new-env.yaml`
2. Copy the structure from an existing environment file
3. Update all values to match the new environment's configuration
4. Use it with: `python3 deploy_jsons.py --env new-env --preview`

## Security Note

⚠️ **IMPORTANT**: These files contain sensitive credentials (auth tokens, passwords, database URIs).

- Do NOT commit real credentials to version control
- Consider using environment variables or a secrets manager for production
- Add `envs/*.yaml` to `.gitignore` if needed
- Use placeholder values (like `REPLACE_WITH_*`) for template files

## Usage

See the main `deploy_jsons.py` script for usage examples:

```bash
python3 deploy_jsons.py --env performance --preview
python3 deploy_jsons.py --env staging --limit 5
```
