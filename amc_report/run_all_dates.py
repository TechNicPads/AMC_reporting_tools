import os
import sys
from pathlib import Path

# Add the project root directory to the Python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from typing import Dict, List, Optional

import requests.exceptions
import pandas as pd
from google.cloud import bigquery
from src.google_sheets import GoogleSheetsTools
from src.config import AmazonConfig

from amc_reports import Workflows
from queries.query_datasets import QUERY_DATASETS


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


SHEET_ID = "1ZQKZbCQ5XpFW7cCZj-0D2M00DikgAXx6Ud7BHvjz02A"
SHEET_NAME = "AMC Instances"

QUERIES_DIR = Path(__file__).resolve().parents[1] / "queries"
OUTPUT_DIR = Path(__file__).resolve().parents[1] / "reports"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Respect API quotas by limiting concurrent workflows.
MAX_WORKERS = 5
MAX_QUERY_WORKERS = 9
POLL_SECONDS = 30
POLL_TIMEOUT_SECONDS = 1800
MAX_RETRIES = 3
RETRY_DELAY_SECONDS = 60

NETWORK_ERRORS = (
    requests.exceptions.ConnectionError,
    requests.exceptions.Timeout,
    ConnectionError,
    OSError,
)

BQ_PROJECT_ID = "patrickscriptproject"
START_DATE = date(2025, 1, 1)
END_DATE = date(2026, 3, 14)


def _sanitize_query_name(query_name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_\\-]", "_", query_name.strip()).lower()
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    return cleaned or "query"


def _sanitize_workflow_id(instance_id: str, query_name: str) -> str:
    suffix = re.sub(r"[^a-zA-Z0-9_\\-]", "_", instance_id)
    return f"{_sanitize_query_name(query_name)}_{suffix}"[:64]


def _parse_instances(rows: List[List[str]]) -> List[Dict[str, str]]:
    if not rows:
        return []
    header = [h.strip() for h in rows[0]]
    idx = {name.lower(): i for i, name in enumerate(header)}

    def get(row: List[str], key: str) -> Optional[str]:
        pos = idx.get(key)
        if pos is None or pos >= len(row):
            return None
        return row[pos].strip()

    instances = []
    for row in rows[1:]:
        instance_id = get(row, "instanceid")
        instance_name = get(row, "instancename")
        marketplace_id = get(row, "marketplaceid")
        entity_id = get(row, "entityid")
        if not instance_id or not marketplace_id or not entity_id:
            continue
        instances.append(
            {
                "instance_id": instance_id,
                "instance_name": instance_name or instance_id,
                "marketplace_id": marketplace_id,
                "entity_id": entity_id,
            }
        )
    return instances


def _run_instance(
    instance: Dict[str, str],
    query_name: str,
    sql_query: str,
    dataset_id: str,
    custom_parameters: Optional[List[Dict]] = None,
    run_date: Optional[date] = None,
) -> str:
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            return _run_instance_inner(
                instance, query_name, sql_query, dataset_id,
                custom_parameters, run_date,
            )
        except NETWORK_ERRORS as exc:
            if attempt < MAX_RETRIES:
                logger.warning(
                    "Network error for %s (%s), attempt %s/%s: %s. Retrying in %ss.",
                    instance["instance_id"], query_name, attempt, MAX_RETRIES,
                    exc, RETRY_DELAY_SECONDS,
                )
                time.sleep(RETRY_DELAY_SECONDS)
            else:
                logger.error(
                    "Network error for %s (%s), attempt %s/%s: %s. No retries left.",
                    instance["instance_id"], query_name, attempt, MAX_RETRIES, exc,
                )
                raise
    raise RuntimeError("Unreachable")


def _run_instance_inner(
    instance: Dict[str, str],
    query_name: str,
    sql_query: str,
    dataset_id: str,
    custom_parameters: Optional[List[Dict]] = None,
    run_date: Optional[date] = None,
) -> str:
    if run_date is None:
        run_date = END_DATE
    date_range_start = run_date
    date_range_end = run_date

    workflows = Workflows(
        location="eu",
        marketplace_id=instance["marketplace_id"],
        advertiser_id=instance["entity_id"],
        instance_id=instance["instance_id"],
    )
    workflow_id = _sanitize_workflow_id(instance["instance_id"], query_name)
    workflows.safe_delete_workflow(workflow_id)
    workflows.create_workflow(
        sql_query,
        workflow_id,
        time_window_start=date_range_start.strftime("%Y-%m-%d"),
        time_window_end=date_range_end.strftime("%Y-%m-%d"),
        time_window_timezone="UTC",
        time_window_type="CUSTOM_DATE_RANGE",
        custom_parameters=custom_parameters,
    )
    execution = workflows.execute_workflow(
        workflow_id,
        time_window_start=f"{date_range_start.strftime('%Y-%m-%d')}T00:00:00",
        time_window_end=f"{(date_range_end + timedelta(days=1)).strftime('%Y-%m-%d')}T00:00:00",
        time_window_timezone="Europe/Brussels",
        time_window_type="EXPLICIT",
    )

    workflow_execution_id = execution.get("workflowExecutionId")
    if not workflow_execution_id:
        raise RuntimeError(f"No workflowExecutionId for {instance['instance_id']}")

    poll_start = time.monotonic()
    while True:
        if time.monotonic() - poll_start > POLL_TIMEOUT_SECONDS:
            raise RuntimeError(
                f"Polling timeout ({POLL_TIMEOUT_SECONDS}s) for {instance['instance_id']}"
            )
        status_info = workflows.get_workflow_execution_status(workflow_execution_id)
        status = status_info.get("status")
        if status == "SUCCEEDED":
            break
        if status in {"FAILED", "ERROR"}:
            raise RuntimeError(f"Workflow failed for {instance['instance_id']}: {status_info}")
        logger.info(
            "Instance %s query %s status %s. Waiting %s seconds.",
            instance["instance_id"],
            query_name,
            status,
            POLL_SECONDS,
        )
        time.sleep(POLL_SECONDS)

    download_url = workflows.get_download_url(workflow_execution_id).get("downloadUrls", [None])[0]
    if not download_url:
        raise RuntimeError(f"No download URL for {instance['instance_id']}")

    df = workflows.download_to_dataframe(download_url, date_range_start.strftime("%Y-%m-%d"))
    df.insert(0, "instance_id", instance["instance_id"])
    df.insert(1, "entity_id", instance["entity_id"])
    df.insert(2, "run_date", run_date)
    if df.empty:
        logger.info(
            "No data for %s (%s). Skipping upload.",
            instance["instance_id"],
            query_name,
        )
    else:
        _upload_to_bigquery(df, instance["instance_name"], instance["instance_id"], query_name, dataset_id)
    workflows.safe_delete_workflow(workflow_id)

    return f"bigquery:{dataset_id}.{_sanitize_table_name(instance['instance_name'], query_name)}"


def _sanitize_table_name(instance_name: str, query_name: str) -> str:
    instance_cleaned = re.sub(r"[^a-zA-Z0-9_]", "_", instance_name.strip()).lower()
    instance_cleaned = re.sub(r"_+", "_", instance_cleaned).strip("_")
    return f"amc_{_sanitize_query_name(query_name)}_{instance_cleaned}"


def _upload_to_bigquery(
    df: pd.DataFrame,
    instance_name: str,
    instance_id: str,
    query_name: str,
    dataset_id: str,
) -> None:
    client = bigquery.Client(project=BQ_PROJECT_ID)
    table_id = f"{BQ_PROJECT_ID}.{dataset_id}.{_sanitize_table_name(instance_name, query_name)}"

    date_column = "ev_date" if "ev_date" in df.columns else "date"
    if date_column in df.columns:
        df[date_column] = pd.to_datetime(df[date_column], errors="coerce").dt.date
    if "run_date" in df.columns:
        df["run_date"] = pd.to_datetime(df["run_date"], errors="coerce").dt.date
    if "frequency_buckets" in df.columns:
        df["frequency_buckets"] = df["frequency_buckets"].astype(str)
    for col in ("advertiser", "tracked_asin"):
        if col in df.columns:
            df[col] = df[col].astype(str)

    # Ensure table exists before delete/append.
    try:
        client.get_table(table_id)
    except Exception:
        job_config = bigquery.LoadJobConfig(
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
        job_config = bigquery.QueryJobConfig(
            query_parameters=[
                bigquery.ScalarQueryParameter("run_date", "DATE", run_date_val),
                bigquery.ScalarQueryParameter("instance_id", "STRING", str(instance_id)),
            ]
        )
        client.query(delete_sql, job_config=job_config).result()
        logger.info(
            "Deleted existing rows for instance_id=%s run_date=%s from %s",
            instance_id, run_date_val, table_id,
        )

    job_config = bigquery.LoadJobConfig(
        autodetect=True,
        write_disposition="WRITE_APPEND",
        schema_update_options=[bigquery.SchemaUpdateOption.ALLOW_FIELD_ADDITION],
    )
    load_job = client.load_table_from_dataframe(df, table_id, job_config=job_config)
    load_job.result()
    logger.info("Uploaded %s rows to %s", len(df), table_id)


def _run_query(
    sql_filename: str,
    query_config: Dict,
    instances: List[Dict[str, str]],
    run_date: date,
) -> None:
    sql_path = QUERIES_DIR / sql_filename
    if not sql_path.exists():
        logger.error("SQL file not found: %s", sql_path)
        return
    dataset_id = query_config["dataset_id"]
    custom_parameters = query_config.get("custom_parameters")
    query_name = sql_path.stem
    sql_query = sql_path.read_text()

    logger.info(
        "Starting query %s for %s instances with max_workers=%s",
        query_name,
        len(instances),
        MAX_WORKERS,
    )

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {
            executor.submit(_run_instance, inst, query_name, sql_query, dataset_id, custom_parameters, run_date): inst
            for inst in instances
        }
        for future in as_completed(futures):
            inst = futures[future]
            try:
                output_path = future.result()
                logger.info("Saved report for %s (%s) to %s", inst["instance_id"], query_name, output_path)
            except Exception as exc:
                logger.error("Failed for %s (%s): %s", inst["instance_id"], query_name, exc)


def main() -> None:
    sheets = GoogleSheetsTools(SHEET_ID)
    rows = sheets.read_sheet(SHEET_NAME, "A1:G")
    instances = _parse_instances(rows)
    if not instances:
        raise RuntimeError("No instances found in sheet")

    current_date = END_DATE
    while current_date >= START_DATE:
        logger.info("=== Processing date: %s ===", current_date.isoformat())

        # Force Amazon token refresh by clearing the cache before each date
        AmazonConfig._token_cache.clear()
        logger.info("Cleared Amazon token cache for fresh authentication")

        with ThreadPoolExecutor(max_workers=MAX_QUERY_WORKERS) as query_executor:
            query_futures = {
                query_executor.submit(_run_query, sql_filename, query_config, instances, current_date): sql_filename
                for sql_filename, query_config in QUERY_DATASETS.items()
            }
            for future in as_completed(query_futures):
                sql_filename = query_futures[future]
                try:
                    future.result()
                except Exception as exc:
                    logger.error("Query %s failed for date %s: %s", sql_filename, current_date, exc)

        logger.info("=== Completed date: %s ===", current_date.isoformat())
        current_date -= timedelta(days=1)


if __name__ == "__main__":
    main()
