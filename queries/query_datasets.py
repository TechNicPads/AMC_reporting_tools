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
    },
    
    "last_touch.sql": {
        "dataset_id": "amc_last_touch"
    },
    
    "amc_sponsored_ads_and_dsp_overlap.sql": {
        "dataset_id": "amc_sponsored_ads_and_dsp_overlap"
    },

    "amc_time_of_day_performance.sql": {
        "dataset_id": "amc_time_of_day_performance"
    },

    "amc_impression_frequency.sql": {
        "dataset_id": "amc_impression_frequency"
    },

    "new_to_brand_gateway_asins.sql": {
        "dataset_id": "amc_new_to_brand_gateway_asins"
    },

    "non_tracked_users.sql": {
        "dataset_id": "amc_non_tracked_users"
    }
}