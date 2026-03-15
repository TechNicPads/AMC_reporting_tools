import os
import sys
from pathlib import Path

# Add the project root directory to the Python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import io
import logging
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import time
from typing import Optional

import pandas as pd

from src.config import AmazonConfig

logger = logging.getLogger(__name__)


def _build_retry_session(
    retries: int = 3,
    backoff_factor: float = 1.0,
    status_forcelist: tuple = (429, 500, 502, 503, 504),
) -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=retries,
        backoff_factor=backoff_factor,
        status_forcelist=status_forcelist,
        allowed_methods=["GET", "POST", "DELETE"],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


class Workflows(AmazonConfig):
    def __init__(self, location: str, marketplace_id: str, advertiser_id: str, instance_id: str):
        super().__init__(location)
        self.marketplace_id = marketplace_id
        self.advertiser_id = advertiser_id
        self.instance_id = instance_id
        self.session = _build_retry_session()

        self.headers.update({
            "Amazon-Advertising-API-MarketplaceId": self.marketplace_id,
            "Amazon-Advertising-API-AdvertiserId": self.advertiser_id
        })

    def _request(self, method: str, url: str, **kwargs) -> requests.Response:
        response = self.session.request(method, url, headers=self.headers, **kwargs)
        if response.status_code in (401, 403):
            logger.warning("Auth error (%s) for %s, refreshing token and retrying.", response.status_code, url)
            self.refresh_access_token()
            response = self.session.request(method, url, headers=self.headers, **kwargs)
        response.raise_for_status()
        return response

    def create_workflow(
        self,
        sql_query: str,
        workflow_id: str,
        time_window_start: str,
        time_window_end: str,
        time_window_timezone: str = "UTC",
        time_window_type: str = "CUSTOM_DATE_RANGE",
        custom_parameters: list[dict] = None,
    ):
        url = self.api_url + f"/amc/reporting/{self.instance_id}/workflows"

        body = {
            "workflowId": workflow_id,
            "sqlQuery": sql_query,
            "timeWindowTimeZone": time_window_timezone,
            "timeWindowType": time_window_type,
            "timeWindowStart": time_window_start,
            "timeWindowEnd": time_window_end,
        }

        if custom_parameters:
            body["inputParameters"] = custom_parameters

        return self._request("POST", url, json=body).json()

    def list_workflows(self):
        url = self.api_url + f"/amc/reporting/{self.instance_id}/workflows"
        return self._request("GET", url).json()

    def get_workflow(self, workflow_id: str):
        url = self.api_url + f"/amc/reporting/{self.instance_id}/workflows/{workflow_id}"
        return self._request("GET", url).json()

    def delete_workflow(self, workflow_id: str):
        url = self.api_url + f"/amc/reporting/{self.instance_id}/workflows/{workflow_id}"
        return self._request("DELETE", url).json()

    def execute_workflow(
        self,
        workflow_id: str,
        time_window_start: str,
        time_window_end: str,
        time_window_timezone: str = "Europe/Brussels",
        time_window_type: str = "EXPLICIT",
    ):
        url = self.api_url + f"/amc/reporting/{self.instance_id}/workflowExecutions"
        body = {
            "workflowId": workflow_id,
            "timeWindowStart": time_window_start,
            "timeWindowEnd": time_window_end,
            "timeWindowType": time_window_type,
            "timeWindowTimeZone": time_window_timezone,
        }
        return self._request("POST", url, json=body).json()

    def get_workflow_execution_status(self, workflowExecutionId: str):
        url = self.api_url + f"/amc/reporting/{self.instance_id}/workflowExecutions/{workflowExecutionId}"
        return self._request("GET", url).json()

    def get_download_url(self, workflowExecutionId: str):
        url = self.api_url + f"/amc/reporting/{self.instance_id}/workflowExecutions/{workflowExecutionId}/downloadUrls"
        return self._request("GET", url).json()

    def download_to_dataframe(self, download_url: str, report_date: str) -> pd.DataFrame:
        response = self.session.get(download_url, timeout=300)
        response.raise_for_status()

        df = pd.read_csv(io.StringIO(response.text))
        return df

    def safe_delete_workflow(self, workflow_id: str) -> Optional[dict]:
        url = self.api_url + f"/amc/reporting/{self.instance_id}/workflows/{workflow_id}"
        response = self.session.request("DELETE", url, headers=self.headers)
        if response.status_code in (401, 403):
            logger.warning("Auth error (%s) on safe_delete, refreshing token and retrying.", response.status_code)
            self.refresh_access_token()
            response = self.session.request("DELETE", url, headers=self.headers)
        if response.status_code in {404, 400}:
            return None
        response.raise_for_status()
        return response.json()


if __name__ == "__main__":
    query_path = (
        Path(__file__).resolve().parents[1]
        / "queries"
        / "path_to_conversion_by_campaign_type.sql"
    )
    sql_query = query_path.read_text()

    custom_parameters = [
        {
            "name": "ad_product_type",
            "dataType": {
                "elementDataType": "STRING",
                "type": "ARRAY"
            },
            "defaultValue": [
                "sponsored_products",
                "sponsored_brands",
                "sponsored_display",
                "DSP"
            ]
        }
    ]

    workflows = Workflows(
        location="eu",
        marketplace_id="A13V1IB3VIYZZH",
        advertiser_id="ENTITY1TYA4TTAIQ1T2",
        instance_id="amcvwkyn58z"
    )
    workflow_id = "path_to_conversion"
    workflows.safe_delete_workflow(workflow_id)
    workflow = workflows.create_workflow(
        sql_query,
        workflow_id,
        time_window_start="2025-01-01",
        time_window_end="2025-12-31",
        time_window_timezone="UTC",
        time_window_type="CUSTOM_DATE_RANGE"
    )
    workflow_execution = workflows.execute_workflow(
        workflow_id,
        time_window_start="2025-01-01T00:00:00",
        time_window_end="2025-12-31T00:00:00",
        time_window_timezone="Europe/Brussels",
        time_window_type="EXPLICIT",
    )

    workflow_execution_id = workflow_execution.get("workflowExecutionId")
    waiting_time = 30

    while True:
        workflow_execution_status = workflows.get_workflow_execution_status(workflow_execution_id)
        status = workflow_execution_status.get("status")

        if status == "SUCCEEDED":
            break

        print(f"Report still {status}, waiting for {waiting_time} seconds")

        time.sleep(waiting_time)
        waiting_time += 1

    if status == "SUCCEEDED":
        workflow_download_url = workflows.get_download_url(workflow_execution_id).get("downloadUrls")[0]
        print(workflow_download_url)
        
        df = workflows.download_to_dataframe(workflow_download_url, "2025-12-01")
        print(df.head())
    else:
        print(f"Report failed with status {status}")
    
    workflows.delete_workflow("path_to_conversion")