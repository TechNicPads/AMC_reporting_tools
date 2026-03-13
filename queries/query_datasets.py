"""Mapping of SQL filenames to BigQuery dataset IDs."""

QUERY_DATASETS = {
    "time_to_conversion.sql": {
        "dataset_id": "amc_time_to_conversion",
        "custom_parameters": [
            {
                "name": "tracked",
                "dataType": {
                    "elementDataType": "STRING",
                    "type": "ARRAY"
                },
                "defaultValue": []
            },
            {
                "name": "campaign_id",
                "dataType": {
                    "elementDataType": "STRING",
                    "type": "ARRAY"
                },
                "defaultValue": []
            }
        ]
    },
    
    "path_to_convversion_by_devices.sql": {
        "dataset_id": "amc_path_to_convversion_by_devices"
    },
    
    "path_to_conversion_by_campaign_groups.sql": {
        "dataset_id": "amc_path_to_conversion_by_campaign_groups",
    },
    
    "first_touch.sql": {
        "dataset_id": "amc_first_touch"
    }
    
}