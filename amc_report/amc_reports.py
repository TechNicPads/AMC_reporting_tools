import os
import sys
from pathlib import Path

# Add the project root directory to the Python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import io
import requests
import time
from typing import Optional

import pandas as pd

from src.config import AmazonConfig


class Workflows(AmazonConfig):
    def __init__(self, location: str, marketplace_id: str, advertiser_id: str, instance_id: str):
        super().__init__(location)
        self.marketplace_id = marketplace_id
        self.advertiser_id = advertiser_id
        self.instance_id = instance_id

        self.headers.update({
            "Amazon-Advertising-API-MarketplaceId": self.marketplace_id,
            "Amazon-Advertising-API-AdvertiserId": self.advertiser_id
        })

        pass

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

        response = requests.post(url, headers=self.headers, json=body)
        response.raise_for_status()

        return response.json()
    
    def list_workflows(self):
        url = self.api_url + f"/amc/reporting/{self.instance_id}/workflows"
        response = requests.get(url, headers=self.headers)
        response.raise_for_status()

        return response.json()
    
    def get_workflow(self, workflow_id: str):
        url = self.api_url + f"/amc/reporting/{self.instance_id}/workflows/{workflow_id}"
        response = requests.get(url, headers=self.headers)
        response.raise_for_status()

        return response.json()
    
    def delete_workflow(self, workflow_id: str):
        url = self.api_url + f"/amc/reporting/{self.instance_id}/workflows/{workflow_id}"
        response = requests.delete(url, headers=self.headers)
        response.raise_for_status()

        return response.json()
    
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
        response = requests.post(url, headers=self.headers, json=body)
        response.raise_for_status()

        return response.json()
    
    def get_workflow_execution_status(self, workflowExecutionId: str):
        url = self.api_url + f"/amc/reporting/{self.instance_id}/workflowExecutions/{workflowExecutionId}"
        response = requests.get(url, headers=self.headers)
        response.raise_for_status()

        return response.json()
    
    def get_download_url(self, workflowExecutionId: str):
        url = self.api_url + f"/amc/reporting/{self.instance_id}/workflowExecutions/{workflowExecutionId}/downloadUrls"
        response = requests.get(url, headers=self.headers)
        response.raise_for_status()

        return response.json()

    def download_to_dataframe(self, download_url: str, report_date: str) -> pd.DataFrame:
        response = requests.get(download_url, timeout=300)
        response.raise_for_status()

        df = pd.read_csv(io.StringIO(response.text))
        df.insert(0, "date", pd.to_datetime(report_date).date())
        return df

    def safe_delete_workflow(self, workflow_id: str) -> Optional[dict]:
        url = self.api_url + f"/amc/reporting/{self.instance_id}/workflows/{workflow_id}"
        response = requests.delete(url, headers=self.headers)
        if response.status_code in {404, 400}:
            return None
        response.raise_for_status()
        return response.json()


if __name__ == "__main__":
    query_path = (
        Path(__file__).resolve().parents[1]
        / "queries"
        / "time_to_conversion.sql"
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
        time_window_start="2025-12-01",
        time_window_end="2025-12-31",
        time_window_timezone="UTC",
        time_window_type="CUSTOM_DATE_RANGE",
        custom_parameters=custom_parameters
    )
    workflow_execution = workflows.execute_workflow(
        workflow_id,
        time_window_start="2025-12-01T00:00:00",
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