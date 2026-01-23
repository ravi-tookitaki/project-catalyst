#!/usr/bin/env python3
"""
Import pipeline JSONs (excluding *incremental* and *migration*) to performance-tdss.

The script automatically discovers JSONs under `pipelines/<module>` for the selected modules.
"""

import json
import pathlib
import requests
import sys
import argparse
from typing import List, Optional

# ---------------------------------------------------------------------------
# USER-EDITABLE SECTION
# ---------------------------------------------------------------------------

# Modules inside the `pipelines/` directory to search for JSON files.
TARGET_MODULES: List[str] = ["crs", "ctr", "ingestion", "screening", "tm", "ts"]

# Skip any JSON that lives inside one of these sub-directories (e.g. 'incremental')
EXCLUDE_DIR_NAMES = {"incremental"}

# Skip any JSON file whose name contains any of these substrings (case-insensitive)
EXCLUDE_NAME_CONTAINS = {"migration"}

# Suffix we need to append to `basicDetails.name`
NAME_SUFFIX = " 6.3.3-drop2-0-v2"

# Replacement value for the top-level `param` key in each JSON file
PARAM_REPLACEMENT = {
    "connectorHiveSchema": "tt_dev_performance_hive_db_v5_1mcust",
    "connectorHiveThriftUri": "thrift://hive-metastore.keycloak-qa.svc.cluster.local:9083",
    "connectorHbaseSchema": "connector_Hbase_Schema",
    "connectorHbaseUri": "connector_HbaseUri",
    "connectorActiveMqSrcUri": "connector_ActiveMqSrcUri",
    "connectorKafkaSrcUri": "connector_Kafka_Src_Uri",
    "connectorKafkaTopic": "connector_Kafka_Topic",
    "connectorScyllaDbSchema": "tt_dev_performance_scylla_mig_test_db",
    "connectorScyllaDbUri": "20.0.160.160,20.0.164.217,20.0.174.95",
    "connectorMysqlUri": "jdbc:mysql://tt-dev-common-db-master-v1.csey8gyuoie6.ap-south-1.rds.amazonaws.com:3306/tt_dev_performance_amls_mig_test_db?nullNamePatternMatchesAll=true&enabledTLSProtocols=TLSv1.2",
    "connectorMysqlUsername": "tt_dev_performance_amls_db_admin",
    "connectorMysqlPassword": "<DB_PASSWORD>",
    "connectorMysqlDatabase": "tt_dev_performance_amls_mig_test_db",
    "connectorMysqlAuthenticationType": "Basic",
    "persisterHbaseNamespace": "persister_Hbase_Namespace",
    "persisterHbaseUri": "persister_Hbase_Uri",
    "persisterHiveNamespace": "tt_dev_performance_hive_db_v5_1mcust",
    "persisterHiveUri": "thrift://hive-metastore.keycloak-qa.svc.cluster.local:9083",
    "persisterActiveMqSrcUri": "persister_ActiveMqSrcUri",
    "persisterKafkaSrcUri": "20.0.199.12:9093,20.0.198.90:9093,20.0.194.187:9093",
    "persisterKafkaTopic": "persister_Kafka_Topic",
    "kafkaTruststoreLocation": "/etc/kafka-certs/truststore.jks",
    "kafkaTruststorePassword": "<KAFKA_SSL_PASSWORD>",
    "kafkaKeystoreLocation": "/etc/kafka-certs/keystore.jks",
    "kafkaKeystorePassword": "<KAFKA_SSL_PASSWORD>",
    "kafkaSSLKeyPassword": "<KAFKA_SSL_PASSWORD>",
    "persisterMysqlUri": "jdbc:mysql://tt-dev-common-db-master-v1.csey8gyuoie6.ap-south-1.rds.amazonaws.com:3306/tt_dev_performance_amls_mig_test_db?nullNamePatternMatchesAll=true&enabledTLSProtocols=TLSv1.2",
    "persisterMysqlUsername": "tt_dev_performance_amls_db_admin",
    "persisterMysqlPassword": "<DB_PASSWORD>",
    "persisterMysqlDatabase": "tt_dev_performance_amls_mig_test_db",
    "persisterMysqlAuthenticationType": "Basic",
    "persisterScyllaDbSchema": "tt_dev_performance_scylla_mig_test_db",
    "persisterScyllaDbUri": "20.0.160.160,20.0.164.217,20.0.174.95",
    "suffixJobName": "6.3.3-drop2-0-v2"
}


TDSS_IMPORT_URL = "https://keycloak-qa-tdss-api.tookitaki.dev/v1/pipeline/import/1"
AUTH_TOKEN = "Bearer <YOUR_TOKEN_HERE>"  # Get from browser after logging into TDSS

# ---------------------------------------------------------------------------
# NOTHING BELOW HERE NORMALLY NEEDS CHANGING
# ---------------------------------------------------------------------------


def import_pipeline(file_path: pathlib.Path, preview: bool = False) -> None:
    # Ignore anything clearly marked as a migration JSON
    if "migration" in file_path.name.lower():
        print(f"SKIP  {file_path}  (migration pipeline)")
        return

    try:
        with file_path.open("r", encoding="utf-8") as fp:
            data = json.load(fp)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"ERROR {file_path}: cannot read/parse JSON – {exc}")
        return

    # Defensive JSON traversal
    try:
        name_field: str = data["pipelines"][0]["basicDetails"]["name"]
    except (KeyError, IndexError, TypeError) as exc:
        print(f"ERROR {file_path}: missing expected path pipelines[0].basicDetails.name – {exc}")
        return

    # Add suffix if not already present
    if not name_field.endswith(NAME_SUFFIX):
        data["pipelines"][0]["basicDetails"]["name"] = f"{name_field}{NAME_SUFFIX}"

    # Overwrite / add the top-level `param` key
    data["param"] = PARAM_REPLACEMENT

    headers = {
        "Authorization": AUTH_TOKEN,
        "Content-Type": "application/json",
    }

    # Preview request
    if preview:
        print("\n=== Preview ===")
        print("URL:", TDSS_IMPORT_URL)
        print("Headers:", headers)
        print("Body (truncated 2k chars):", json.dumps(data, indent=2)[:2000])
        return

    # Fire the request
    try:
        resp = requests.post(
            TDSS_IMPORT_URL,
            headers=headers,
            json=data,
            timeout=30,
        )
        status = resp.status_code
    except requests.RequestException as exc:
        print(f"FAIL  {file_path}: request error – {exc}")
        return

    print(f"{status:3}  {file_path}  →  {data['pipelines'][0]['basicDetails']['name']}")
    if status != 200:
        try:
            print("Response:", resp.json())
        except ValueError:
            print("Response:", resp.text[:1000])


from typing import Sequence

def main(limit: Optional[int] = None, preview: bool = False, verbose: bool = False, files: Optional[Sequence[str]] = None) -> None:
    repo_root = pathlib.Path(__file__).resolve().parent.parent

    # If explicit file list supplied, process those directly
    if files:
        for file_str in files:
            p = pathlib.Path(file_str)
            if not p.is_absolute():
                p = repo_root / file_str.lstrip('/')
            import_pipeline(p, preview=preview or verbose)
        return

    pipelines_root = pathlib.Path("/Users/ravi/tookitaki/product-amls/be/pipelines")
    processed = 0
    for module in TARGET_MODULES:
        module_dir = pipelines_root / module
        if not module_dir.exists():
            print(f"WARNING: {module_dir} does not exist – skipping")
            continue

        for json_path in module_dir.rglob("*.json"):
            # Exclude disallowed directories (e.g. 'incremental')
            if any(part in EXCLUDE_DIR_NAMES for part in json_path.parts):
                continue
            # Exclude disallowed filenames (e.g. containing 'migration')
            if any(substr in json_path.name.lower() for substr in EXCLUDE_NAME_CONTAINS):
                continue

            import_pipeline(json_path, preview=preview or verbose)
            if verbose:
                print("--- processed", processed + 1)
            processed += 1
            if limit is not None and processed >= limit:
                return


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Import TDSS pipeline JSONs")
    parser.add_argument("--limit", type=int, help="Process only the first N JSON files (useful for dry-run/debug)")
    parser.add_argument("--preview", action="store_true", help="Print request details and skip sending")
    parser.add_argument("--verbose", action="store_true", help="Print response body and processing info")
    parser.add_argument("--files", nargs='+', help="Explicit list of JSON files to process (overrides automatic discovery)")
    args = parser.parse_args()

    try:
        import requests  # noqa: F401 (ensures dependency present)
    except ImportError:
        sys.exit("Please `pip install requests` before running this script.")
    main(limit=args.limit, preview=args.preview, verbose=args.verbose, files=args.files)
