import json
import logging
import os
import sys
import time
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Dict, Optional, Sequence

import pandas as pd
import requests

# Add project root to path so `src` can be imported when running from amc_report/
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.config import AmazonConfig
from src.tools import retry_on_failure


logger = logging.getLogger(__name__)


@dataclass
class AmcQueryResult:
    query_id: str
    status: str
    result_url: Optional[str] = None


class AmcQueryClient(AmazonConfig):
    def __init__(self, location: str, marketplace_id: str, advertiser_id: str, instance_id: str) -> None:
        super().__init__(location)
        self.marketplace_id = marketplace_id
        self.advertiser_id = advertiser_id
        self.instance_id = instance_id
        self.headers.update(
            {
                "Amazon-Advertising-API-MarketplaceId": self.marketplace_id,
                "Amazon-Advertising-API-AdvertiserId": self.advertiser_id,
                "Content-Type": "application/json",
            }
        )
        scope = os.getenv("AMAZON_ADS_SCOPE")
        if scope:
            self.headers["Amazon-Advertising-API-Scope"] = scope

    def _instance_base_url(self) -> str:
        return f"{self.api_url}/amc/instances/{self.instance_id}"

    def _post(self, url: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        response = requests.post(url, headers=self.headers, data=json.dumps(payload), timeout=300)
        try:
            response.raise_for_status()
        except requests.exceptions.HTTPError as exc:
            logger.warning("AMC POST failed %s: %s", url, response.text)
            raise exc
        return response.json()

    def _get(self, url: str) -> Dict[str, Any]:
        response = requests.get(url, headers=self.headers, timeout=300)
        response.raise_for_status()
        return response.json()

    @retry_on_failure(max_retries=3)
    def submit_query(self, sql: str) -> str:
        payload = {"query": sql}

        candidate_paths: Sequence[str] = (
            f"{self._instance_base_url()}/queries",
            f"{self._instance_base_url()}/query",
            f"{self.api_url}/amc/queries",
        )
        last_error: Optional[Exception] = None
        for endpoint in candidate_paths:
            try:
                request_payload = dict(payload)
                if endpoint.endswith("/amc/queries"):
                    request_payload["instanceId"] = self.instance_id
                response_data = self._post(endpoint, request_payload)
                query_id = response_data.get("queryId") or response_data.get("id")
                if not query_id:
                    raise ValueError(f"Missing query id in response: {response_data}")
                logger.info("Submitted AMC query %s", query_id)
                return query_id
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                logger.warning("Failed to submit query to %s: %s", endpoint, exc)
        raise last_error or RuntimeError("Failed to submit AMC query")

    def poll_query(self, query_id: str, poll_seconds: int = 30, timeout_minutes: int = 60) -> AmcQueryResult:
        status_url_candidates = (
            f"{self._instance_base_url()}/queries/{query_id}",
            f"{self._instance_base_url()}/query/{query_id}",
            f"{self.api_url}/amc/queries/{query_id}",
        )
        deadline = time.time() + (timeout_minutes * 60)

        while time.time() < deadline:
            for status_url in status_url_candidates:
                try:
                    status_data = self._get(status_url)
                    status = status_data.get("status") or status_data.get("state")
                    result_url = (
                        status_data.get("resultUrl")
                        or status_data.get("downloadUrl")
                        or status_data.get("resultDownloadUrl")
                    )
                    if status in {"COMPLETED", "SUCCEEDED"}:
                        return AmcQueryResult(query_id=query_id, status=status, result_url=result_url)
                    if status in {"FAILED", "ERROR"}:
                        raise RuntimeError(f"AMC query failed: {status_data}")
                except requests.exceptions.HTTPError as exc:
                    logger.warning("Status check failed at %s: %s", status_url, exc)
                    continue
            logger.info("Waiting %s seconds for query %s", poll_seconds, query_id)
            time.sleep(poll_seconds)

        raise TimeoutError(f"Timed out waiting for AMC query {query_id}")

    def _download_results(self, query_id: str, result_url: Optional[str] = None) -> str:
        if result_url:
            logger.info("Downloading results from URL")
            response = requests.get(result_url, timeout=300)
            response.raise_for_status()
            return response.text

        download_url_candidates = (
            f"{self._instance_base_url()}/queries/{query_id}/results",
            f"{self._instance_base_url()}/queries/{query_id}/result",
            f"{self._instance_base_url()}/query/{query_id}/results",
            f"{self._instance_base_url()}/query/{query_id}/result",
            f"{self.api_url}/amc/queries/{query_id}/results",
            f"{self.api_url}/amc/queries/{query_id}/result",
        )
        last_error: Optional[Exception] = None
        for url in download_url_candidates:
            try:
                response = requests.get(url, headers=self.headers, timeout=300)
                response.raise_for_status()
                return response.text
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                logger.warning("Failed to download results from %s: %s", url, exc)
        raise last_error or RuntimeError("Failed to download AMC query results")

    @staticmethod
    def apply_date_filter(sql: str, start_date: date, end_date: date) -> str:
        end_exclusive = end_date + timedelta(days=1)
        filter_snippet = (
            f"  AND report_date >= TIMESTAMP '{start_date:%Y-%m-%d} 00:00:00'\n"
            f"  AND report_date < TIMESTAMP '{end_exclusive:%Y-%m-%d} 00:00:00'\n"
        )
        marker = "AND report_date IS NOT NULL"
        if marker in sql:
            return sql.replace(marker, f"{marker}\n{filter_snippet}")
        return sql + "\n" + filter_snippet

    def run_query_to_xlsx(
        self,
        sql: str,
        output_path: str,
        start_date: date,
        end_date: date,
    ) -> None:
        sql_with_filter = self.apply_date_filter(sql, start_date, end_date)
        query_id = self.submit_query(sql_with_filter)
        result_info = self.poll_query(query_id)
        csv_text = self._download_results(query_id, result_info.result_url)

        df = pd.read_csv(pd.io.common.StringIO(csv_text))
        df.to_excel(output_path, index=False)
        logger.info("Saved AMC report to %s", output_path)
