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
from typing import Any, Dict, List, Optional

import requests.exceptions
import pandas as pd
from src.bigquery_tools import prime_bigquery_client, upload_amc_report_dataframe
from src.google_retry import call_with_google_retries
from src.google_sheets import GoogleSheetsTools

from amc_reports import Workflows
from queries.query_datasets import QUERY_DATASETS


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# TODO: USER_CONFIG - Mettre à jour avec l'ID de votre propre Google Sheet
SHEET_ID = "13SaW1pSc35zVjtAZCuTn-heiOaLZ5PmmbOEEC_oy_Bw"
SHEET_NAME = "AMC Instances"

QUERIES_DIR = Path(__file__).resolve().parents[1] / "queries"
OUTPUT_DIR = Path(__file__).resolve().parents[1] / "reports"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Respect API quotas: lower concurrency than run_all_instances.py (multi-day × parallel queries).
MAX_WORKERS_MULTI_DATE = 5
MAX_QUERY_WORKERS_MULTI_DATE = 10
POLL_SECONDS = 30
POLL_TIMEOUT_SECONDS = 1800
MAX_RETRIES = 3
RETRY_DELAY_SECONDS = 60

NETWORK_ERRORS = (
    requests.exceptions.ConnectionError,
    requests.exceptions.SSLError,
    requests.exceptions.Timeout,
    ConnectionError,
    OSError,
)

# TODO: USER_CONFIG - Mettre à jour avec votre ID de projet Google Cloud
BQ_PROJECT_ID = "patrickscriptproject"
START_DATE = date(2026, 4, 1)
END_DATE = date(2026, 4, 27)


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
        if status == "REJECTED":
            logger.warning(
                "Workflow REJECTED for instance %s query %s. Deleting workflow and retrying.",
                instance["instance_id"], query_name,
            )
            workflows.safe_delete_workflow(workflow_id)
            raise RuntimeError(f"Workflow REJECTED for {instance['instance_id']} ({query_name})")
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
    upload_amc_report_dataframe(
        df,
        project_id=BQ_PROJECT_ID,
        dataset_id=dataset_id,
        table_name=_sanitize_table_name(instance_name, query_name),
        instance_id=instance_id,
        query_name=query_name,
    )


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
        MAX_WORKERS_MULTI_DATE,
    )

    with ThreadPoolExecutor(max_workers=MAX_WORKERS_MULTI_DATE) as executor:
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
    def _read_instances_sheet() -> List[List[Any]]:
        sheets = GoogleSheetsTools(SHEET_ID)
        return sheets.read_sheet(SHEET_NAME, "A1:G")

    rows = call_with_google_retries(
        _read_instances_sheet,
        operation_name="Google Sheets read AMC Instances",
    )
    instances = _parse_instances(rows)
    if not instances:
        raise RuntimeError("No instances found in sheet")

    prime_bigquery_client(BQ_PROJECT_ID)

    current_date = END_DATE
    while current_date >= START_DATE:
        logger.info("=== Processing date: %s ===", current_date.isoformat())

        with ThreadPoolExecutor(max_workers=MAX_QUERY_WORKERS_MULTI_DATE) as query_executor:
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
