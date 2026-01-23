# Pipeline Setup - TDSS Pipeline Import Tool

This script imports pipeline JSON files from the `product-amls` repository to a TDSS environment.

## Prerequisites

- Python 3.9+
- Access to the TDSS environment
- Valid Bearer token from TDSS UI

## Setup

1. Create and activate virtual environment:
```bash
python3 -m venv .venv
source .venv/bin/activate
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

## Configuration

Before running the script, update the following in `deploy_jsons.py`:

### 1. Auth Token (Required)
Get a fresh Bearer token from the browser after logging into TDSS:
```python
AUTH_TOKEN = "Bearer <YOUR_TOKEN_HERE>"
```

**Note:** Tokens expire after ~30 minutes. Get a fresh one before each run.

### 2. TDSS URL
Update the target TDSS environment URL:
```python
TDSS_IMPORT_URL = "https://keycloak-qa-tdss-api.tookitaki.dev/v1/pipeline/import/1"
```

### 3. Pipeline Name Suffix
Set a unique suffix to avoid conflicts:
```python
NAME_SUFFIX = " 6.3.3-drop2-0"
```

### 4. Environment Parameters
Update `PARAM_REPLACEMENT` with your target environment's connection strings:
- `connectorHiveThriftUri` / `persisterHiveUri` - Hive metastore URI
- `connectorMysqlUri` / `persisterMysqlUri` - MySQL connection string
- `connectorMysqlPassword` / `persisterMysqlPassword` - Database password
- `connectorScyllaDbUri` / `persisterScyllaDbUri` - ScyllaDB hosts
- Kafka SSL certificates paths and passwords
- `suffixJobName` - Job name suffix

### 5. Pipelines Path
Update the pipelines root path in the `main()` function if needed:
```python
pipelines_root = pathlib.Path("/Users/ravi/tookitaki/product-amls/be/pipelines")
```

## Usage

### Import all pipelines
```bash
python deploy_jsons.py
```

### Preview mode (dry run)
```bash
python deploy_jsons.py --preview
```

### Limit to first N pipelines (for testing)
```bash
python deploy_jsons.py --limit 5
```

### Verbose mode (show response details)
```bash
python deploy_jsons.py --verbose
```

### Import specific files only
```bash
python deploy_jsons.py --files path/to/pipeline1.json path/to/pipeline2.json
```

## Target Modules

By default, the script searches for JSONs in these modules:
- `crs` - Customer Risk Scoring
- `ctr` - CTR pipelines
- `ingestion` - Data ingestion pipelines
- `screening` - Name/Transaction screening
- `tm` - Transaction Monitoring
- `ts` - Transaction Screening

## Exclusions

The script automatically excludes:
- Files in `incremental` directories
- Files containing `migration` in the filename

## Troubleshooting

### 400 Bad Request
- **Duplicate name**: Change `NAME_SUFFIX` to a unique value
- **Token expired**: Get a fresh token from the browser
- **Invalid params**: Verify `PARAM_REPLACEMENT` values match target environment

### 401 Unauthorized
- Token is invalid or expired. Get a fresh token.

### 503 Service Unavailable
- TDSS service is down. Try again later.

## Environment Config Files

Sample environment configurations are available in the `envs/` directory:
- `performance.yaml` - Performance environment settings
- `staging.yaml` - Staging environment settings
