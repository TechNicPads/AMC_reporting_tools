import os
import sys

# Add the project root directory to the Python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import logging
import pandas as pd
import requests

from src.config import AmazonConfig
from src.tools import retry_on_failure, save_df_to_sheets

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class Accounts(AmazonConfig):
    def __init__(self, location: str):
        super().__init__(location)

    @retry_on_failure(max_retries=3)
    def get_all_amc_accounts(self):
        url = f"{self.api_url}/amc/accounts"

        response = requests.get(url, headers=self.headers)
        response.raise_for_status()

        response_data = response.json()
        logger.info("Successfully retrieved AMC accounts")
        
        return response_data


if __name__ == "__main__":
    location = "eu"
    accounts_client = Accounts(location)
    
    # Fetch data
    response_data = accounts_client.get_all_amc_accounts()
    
    # Process data
    amc_accounts_list = response_data.get("amcAccounts", [])
    df = pd.DataFrame(amc_accounts_list)
    
    # Save to sheets
    if not df.empty:
        logger.info(f"Saving {len(df)} accounts to Google Sheet")
        save_df_to_sheets("1ZQKZbCQ5XpFW7cCZj-0D2M00DikgAXx6Ud7BHvjz02A", "AMC Accounts", df)
    else:
        logger.warning("No AMC accounts found to save.")
    
