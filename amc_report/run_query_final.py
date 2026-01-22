import logging
from datetime import date
from pathlib import Path

from amc_reports import AmcQueryClient


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


INSTANCE_ID = "amcvwkyn58z"
INSTANCE_NAME = "etailwirquinfr"
LOCATION = "eu"
MARKETPLACE_ID = "A13V1IB3VIYZZH"
ADVERTISER_ID = "ENTITY1TYA4TTAIQ1T2"

START_DATE = date(2025, 12, 1)
END_DATE = date(2025, 12, 31)

QUERY_PATH = (
    Path(__file__).resolve().parents[1]
    / "queries"
    / "path_to_conversion_by_campaign_type.sql"
)
OUTPUT_PATH = Path(__file__).resolve().parents[1] / "amc_report_etailwirquinfr_2025-12.xlsx"


def main() -> None:
    sql = QUERY_PATH.read_text()
    client = AmcQueryClient(
        location=LOCATION,
        marketplace_id=MARKETPLACE_ID,
        advertiser_id=ADVERTISER_ID,
        instance_id=INSTANCE_ID,
    )
    logger.info("Running AMC query for instance %s (%s)", INSTANCE_ID, INSTANCE_NAME)
    client.run_query_to_xlsx(sql, str(OUTPUT_PATH), START_DATE, END_DATE)


if __name__ == "__main__":
    main()
