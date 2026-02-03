"""Mapping of SQL filenames to BigQuery dataset IDs."""

QUERY_DATASETS = {
    "time_to_conversion.sql": {
        "dataset_id": "amc_time_to_conversion",
        "custom_parameters": [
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
    }
}
