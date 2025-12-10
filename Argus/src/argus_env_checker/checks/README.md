# Checks

Each check is a small, idempotent module:

- `env_vars`: validate .env variables against rules
- `schema_mysql`: compare MySQL DDL with repo files
- `schema_scylla`: compare Scylla DDL with repo files
- `seed_data`: compare table contents with repo seed files
- `spark_params`: verify dynamic parameter presence and invariants

Checks accept injected clients from `integrations/` and return structured results.
