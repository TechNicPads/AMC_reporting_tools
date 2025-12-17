
import os
import sys

# Add the project root directory to the Python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import pandas as pd
import requests

from src.config import AmazonConfig
from src.tools import retry_on_failure, save_df_to_sheets


import logging

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class Instances(AmazonConfig):
    def __init__(self, location: str, marketplace_id: str, entity_id: str):
        super().__init__(location)
        self.marketplace_id = marketplace_id
        self.entity_id = entity_id

    @retry_on_failure(max_retries=3)
    def get_all_amc_instances(self):
        self.headers.update({
            "Amazon-Advertising-API-MarketplaceId": self.marketplace_id,
            "Amazon-Advertising-API-AdvertiserId": self.entity_id
        })

        url = f"{self.api_url}/amc/instances"
        
        params = {}
        all_instances = []
        
        while True:
            response = requests.get(url, headers=self.headers, params=params)
            response.raise_for_status()
            
            data = response.json()

            if "instances" in data:
                 all_instances.extend(data["instances"])
            else:
                if isinstance(data, dict):
                    found_list = False
                    for k, v in data.items():
                        if isinstance(v, list):
                            all_instances.extend(v)
                            found_list = True
                    if not found_list:
                         all_instances.append(data)
            
            next_token = data.get("nextToken")
            if not next_token:
                break
            
            params["nextToken"] = next_token
        
        all_instances = [{
                "instanceId": instance.get("instanceId"),
                "instanceName": instance.get("instanceName"),
                "creationDatetime": instance.get("creationDatetime"),
                "creationStatus": instance.get("creationStatus"),
                "advertiserType": instance.get("advertiserType"),
                "marketplaceId": self.marketplace_id,
                "entityId": self.entity_id
            }
            for instance in all_instances
        ]
            
        logger.info(f"Total instances found: {len(all_instances)}")
        return all_instances


if __name__ == "__main__":
    instances = Instances("eu", "A13V1IB3VIYZZH", "ENTITY1TYA4TTAIQ1T2")
    instances_data = instances.get_all_amc_instances()
    df = pd.DataFrame(instances_data)
    save_df_to_sheets("1ZQKZbCQ5XpFW7cCZj-0D2M00DikgAXx6Ud7BHvjz02A", "AMC Instances", df)
