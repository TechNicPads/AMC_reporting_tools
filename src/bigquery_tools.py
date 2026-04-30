"""
Central BigQuery access for the project.

Import BigQuery types and helpers from here instead of ``google.cloud.bigquery`` elsewhere.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Repo root on sys.path so `python src/bigquery_tools.py` works (not only `python -m src.bigquery_tools`).
_root = Path(__file__).resolve().parents[1]
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

import logging
import re
import threading
from typing import Dict, Optional

import pandas as pd
from google.api_core.exceptions import BadRequest, NotFound
from google.cloud import bigquery as _bq

from src.config import get_bigquery_service_account_credentials
from src.google_retry import call_with_google_retries

logger = logging.getLogger(__name__)

# Re-export library symbols so callers do not import google.cloud.bigquery directly.
Client = _bq.Client
LoadJobConfig = _bq.LoadJobConfig
QueryJobConfig = _bq.QueryJobConfig
ScalarQueryParameter = _bq.ScalarQueryParameter
SchemaUpdateOption = _bq.SchemaUpdateOption
SchemaField = _bq.SchemaField
Table = _bq.Table

DEFAULT_BQ_PROJECT_ID = "patrickscriptproject"

_clients_lock = threading.Lock()
_clients: Dict[str, Client] = {}


def get_bigquery_client(project_id: Optional[str] = None) -> Client:
    """Return a cached BigQuery client for ``project_id`` (default: patrickscriptproject)."""
    pid = project_id or DEFAULT_BQ_PROJECT_ID
    with _clients_lock:
        if pid not in _clients:
            _clients[pid] = Client(
                credentials=get_bigquery_service_account_credentials(),
                project=pid,
            )
            logger.debug("Created BigQuery client for project %s", pid)
        return _clients[pid]


def prime_bigquery_client(project_id: Optional[str] = None) -> None:
    """Load credentials and cache the client before parallel work."""
    get_bigquery_client(project_id)


def upload_amc_report_dataframe(
    df: pd.DataFrame,
    *,
    project_id: str,
    dataset_id: str,
    table_name: str,
    instance_id: str,
    query_name: str,
) -> None:
    """
    Prepare ``df``, delete existing rows for (run_date, instance_id), append to BigQuery.

    Used by AMC reporting runners; retries transient Google / TLS errors.
    """
    table_id = f"{project_id}.{dataset_id}.{table_name}"

    def _do() -> None:
        client = get_bigquery_client(project_id)

        date_column = "ev_date" if "ev_date" in df.columns else "date"
        if date_column in df.columns:
            df[date_column] = pd.to_datetime(df[date_column], errors="coerce").dt.date
        if "run_date" in df.columns:
            df["run_date"] = pd.to_datetime(df["run_date"], errors="coerce").dt.date
        if "frequency_buckets" in df.columns:
            df["frequency_buckets"] = df["frequency_buckets"].astype(str)
        def _to_str_clean(val):
            if pd.isna(val):
                return None
            v_str = str(val)
            if v_str.endswith(".0"):
                return v_str[:-2]
            return v_str

        for col in ("advertiser", "tracked_asin", "campaign_id_string", "campaign", "ad_product_type", "attribution_model"):
            if col in df.columns:
                df[col] = df[col].apply(_to_str_clean)

        try:
            client.get_table(table_id)
        except Exception:
            job_config = LoadJobConfig(
                autodetect=True,
                write_disposition="WRITE_TRUNCATE",
            )
            client.load_table_from_dataframe(df, table_id, job_config=job_config).result()

        run_date_val = df["run_date"].iloc[0] if "run_date" in df.columns else None
        if run_date_val is not None:
            delete_sql = f"""
            DELETE FROM `{table_id}`
            WHERE run_date = @run_date
              AND instance_id = @instance_id
            """
            job_config = QueryJobConfig(
                query_parameters=[
                    ScalarQueryParameter("run_date", "DATE", run_date_val),
                    ScalarQueryParameter("instance_id", "STRING", str(instance_id)),
                ]
            )
            client.query(delete_sql, job_config=job_config).result()
            logger.info(
                "Deleted existing rows for instance_id=%s run_date=%s from %s",
                instance_id,
                run_date_val,
                table_id,
            )

        job_config = LoadJobConfig(
            autodetect=True,
            write_disposition="WRITE_APPEND",
            schema_update_options=[SchemaUpdateOption.ALLOW_FIELD_ADDITION],
        )
        load_job = client.load_table_from_dataframe(df, table_id, job_config=job_config)
        load_job.result()
        logger.info("Uploaded %s rows to %s", len(df), table_id)

    call_with_google_retries(
        _do,
        max_attempts=12,
        base_delay_seconds=8.0,
        operation_name=f"BigQuery upload {query_name} instance={instance_id}",
    )


def remove_data_month(periode_to_delete, project_id, dataset_id, table_id):
    """Removes data for a specific month from a BigQuery table."""
    query = f'''
        DECLARE selected_column_name STRING;
        DECLARE column_type STRING;
        DECLARE table_full_name STRING DEFAULT "{project_id}.{dataset_id}.{table_id}";

        -- Recherche de la colonne 'date' ou 'month'
        SET selected_column_name = (
            SELECT column_name
            FROM `{project_id}.{dataset_id}.INFORMATION_SCHEMA.COLUMNS`
            WHERE table_name = "{table_id}"
            AND LOWER(column_name) IN ("date", "month")
            LIMIT 1
        );

        IF selected_column_name IS NOT NULL THEN
            -- Récupérer le type de la colonne
            SET column_type = (
                SELECT data_type
                FROM `{project_id}.{dataset_id}.INFORMATION_SCHEMA.COLUMNS`
                WHERE table_name = "{table_id}"
                AND column_name = selected_column_name
                LIMIT 1
            );

            -- Suppression conditionnelle
            IF LOWER(selected_column_name) = "date" THEN
                IF LOWER(column_type) = "string" THEN
                    EXECUTE IMMEDIATE FORMAT("""
                        DELETE FROM `%s`
                        WHERE PARSE_DATE('%%Y-%%m-%%d', %s) BETWEEN DATE('%s') AND DATE('%s')
                    """, table_full_name, selected_column_name, "{periode_to_delete["start_date_to_delete"]}", "{periode_to_delete["end_date_to_delete"]}"");
                ELSE
                    EXECUTE IMMEDIATE FORMAT("""
                        DELETE FROM `%s`
                        WHERE %s BETWEEN DATE('%s') AND DATE('%s')
                    """, table_full_name, selected_column_name, "{periode_to_delete["start_date_to_delete"]}", "{periode_to_delete["end_date_to_delete"]}");
                END IF;

            ELSEIF LOWER(selected_column_name) = "month" THEN
                IF LOWER(column_type) = "string" THEN
                    EXECUTE IMMEDIATE FORMAT("""
                        DELETE FROM `%s`
                        WHERE PARSE_DATE('%%Y-%%m-%%d', %s) = DATE('%s')
                    """, table_full_name, selected_column_name, "{periode_to_delete["month"]}"");
                ELSE
                    EXECUTE IMMEDIATE FORMAT("""
                        DELETE FROM `%s`
                        WHERE %s = DATE('%s')
                    """, table_full_name, selected_column_name, "{periode_to_delete["month"]}"");
                END IF;
            END IF;

        ELSE
            RAISE USING MESSAGE = "Aucune colonne 'date' ou 'month' trouvée dans la table.";
        END IF;
    '''

    client = get_bigquery_client(project_id)
    try:
        client.query(query).result()
    except BadRequest as error:
        logger.error("Error deleting data from BigQuery: %s", error)


def upload_data_to_bq(df, project_id, dataset_id, table_id):
    """Uploads data from a DataFrame to a BigQuery table."""
    table_ref = f"{project_id}.{dataset_id}.{table_id}"
    client = get_bigquery_client(project_id)
    job_config = LoadJobConfig(write_disposition="WRITE_APPEND")
    client.load_table_from_dataframe(df, table_ref, job_config=job_config).result()


def get_table_schema(project_id, dataset_id, table_id, data=None):
    table_ref = f"{project_id}.{dataset_id}.{table_id}"
    client = get_bigquery_client(project_id)

    try:
        table = client.get_table(table_ref)
        return table.schema
    except NotFound:
        create_bigquery_table_from_dataframe(table_ref, data)
        table = client.get_table(table_ref)
        return table.schema
    except Exception as e:
        logger.error("Error fetching schema: %s", e)
        raise


def map_pandas_dtype_to_bq(pandas_dtype, column):
    """Map pandas data types to BigQuery schema types."""
    if re.search(r"fee|rate", column.lower()):
        return "FLOAT"
    if pandas_dtype == "int64":
        return "INTEGER"
    if pandas_dtype == "float64":
        return "FLOAT"
    if pandas_dtype == "bool":
        return "BOOLEAN"
    if pandas_dtype == "datetime64[ns]" or pandas_dtype == "object" and column.lower() == "date" or column.lower() == "month":
        return "DATE"
    if pandas_dtype == "object":
        return "STRING"
    return "STRING"


def update_table_schema(project_id, dataset_id, table_id, dataframe):
    """Update the schema of a BigQuery table with new columns, setting types dynamically."""
    table_ref = f"{project_id}.{dataset_id}.{table_id}"
    schema = get_table_schema(project_id, dataset_id, table_id, dataframe)
    new_columns = [col for col in dataframe.columns if col not in {field.name for field in schema}]

    if new_columns:
        logger.info("New columns detected: %s", new_columns)

        new_fields = []
        for col in new_columns:
            pandas_dtype = dataframe[col].dtype
            bq_type = map_pandas_dtype_to_bq(pandas_dtype, col)
            new_fields.append(SchemaField(col, bq_type))

        updated_schema = schema + new_fields
        client = get_bigquery_client(project_id)
        table = client.get_table(table_ref)
        table.schema = updated_schema

        try:
            client.update_table(table, ["schema"])
            logger.info("Updated schema with new columns: %s", new_columns)
        except Exception as e:
            logger.error("Error updating schema: %s", e)
            raise

    return get_table_schema(project_id, dataset_id, table_id)


def create_bigquery_table_from_dataframe(table_ref, dataframe):
    """Create a BigQuery table from a DataFrame's schema."""
    schema = []
    for column in dataframe.columns:
        pandas_dtype = dataframe[column].dtype
        bq_type = map_pandas_dtype_to_bq(pandas_dtype, column)
        schema.append(SchemaField(column, bq_type))

    table = Table(table_ref, schema=schema)
    # table_ref is "project.dataset.table"
    parts = table_ref.split(".")
    project_id = parts[0] if len(parts) >= 3 else DEFAULT_BQ_PROJECT_ID
    client = get_bigquery_client(project_id)

    try:
        client.create_table(table)
    except Exception as e:
        logger.error("Error creating table: %s", e)


def get_view_query(project_id, dataset_id, view_id):
    """Retrieve the SQL query that defines a BigQuery view."""
    view_ref = f"{project_id}.{dataset_id}.{view_id}"
    client = get_bigquery_client(project_id)
    table = client.get_table(view_ref)
    if table.view_query:
        return table.view_query
    raise ValueError(f"{view_ref} is not a view or has no query defined.")


__all__ = [
    "Client",
    "LoadJobConfig",
    "QueryJobConfig",
    "ScalarQueryParameter",
    "SchemaUpdateOption",
    "SchemaField",
    "Table",
    "DEFAULT_BQ_PROJECT_ID",
    "get_bigquery_client",
    "prime_bigquery_client",
    "get_bigquery_service_account_credentials",
    "upload_amc_report_dataframe",
    "remove_data_month",
    "upload_data_to_bq",
    "get_table_schema",
    "map_pandas_dtype_to_bq",
    "update_table_schema",
    "create_bigquery_table_from_dataframe",
    "get_view_query",
]


if __name__ == "__main__":
    # Depuis la racine du repo : python -m src.bigquery_tools
    # ou : python src/bigquery_tools.py
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    _project = DEFAULT_BQ_PROJECT_ID
    logger.info("BigQuery smoke test, project=%s", _project)
    prime_bigquery_client(_project)
    _client = get_bigquery_client(_project)
    _job = _client.query("SELECT 1 AS ok")
    _rows = list(_job.result())
    _val = _rows[0]["ok"] if _rows else None
    logger.info("SELECT 1 succeeded, ok=%s", _val)
    print("bigquery_tools: OK (SELECT 1 ->", _val, ")")
