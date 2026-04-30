import os
import sys
from pathlib import Path

# Add the project root directory to the Python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import logging
from typing import Dict, List, Optional

from src.google_sheets import GoogleSheetsTools
from amc_reports import Workflows


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


SHEET_ID = "13SaW1pSc35zVjtAZCuTn-heiOaLZ5PmmbOEEC_oy_Bw"
SHEET_NAME = "AMC Instances"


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


def list_and_delete_all_workflows(instance: Dict[str, str]) -> None:
    """List all workflows for an instance and delete them all."""
    workflows_client = Workflows(
        location="eu",
        marketplace_id=instance["marketplace_id"],
        advertiser_id=instance["entity_id"],
        instance_id=instance["instance_id"],
    )

    result = workflows_client.list_workflows()
    workflow_list = result.get("workflows", [])

    if not workflow_list:
        logger.info("Instance %s: no workflows found.", instance["instance_id"])
        return

    logger.info(
        "Instance %s: found %s workflow(s) to delete.",
        instance["instance_id"],
        len(workflow_list),
    )

    for wf in workflow_list:
        wf_id = wf.get("workflowId")
        if not wf_id:
            logger.warning("Instance %s: workflow entry has no workflowId, skipping.", instance["instance_id"])
            continue
        logger.info("Instance %s: deleting workflow %s ...", instance["instance_id"], wf_id)
        workflows_client.safe_delete_workflow(wf_id)
        logger.info("Instance %s: deleted workflow %s.", instance["instance_id"], wf_id)


def main() -> None:
    sheets = GoogleSheetsTools(SHEET_ID)
    rows = sheets.read_sheet(SHEET_NAME, "A1:G")
    instances = _parse_instances(rows)

    if not instances:
        raise RuntimeError("No instances found in sheet")

    logger.info("Starting workflow cleanup for %s instance(s).", len(instances))

    for instance in instances:
        try:
            list_and_delete_all_workflows(instance)
        except Exception as exc:
            logger.error("Failed to cleanup workflows for instance %s: %s", instance["instance_id"], exc)

    logger.info("Workflow cleanup completed.")


if __name__ == "__main__":
    main()
