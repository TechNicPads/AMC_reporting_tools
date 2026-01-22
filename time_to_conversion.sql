/*parameters
ad_product_type:
  description: Provide one or more ad product types.
  dataType:
    type: ARRAY
    elementDataType: STRING
  value:
    - sponsored_products
    - sponsored_brands
    - sponsored_display
    - DSP
campaign_id:
  description: Optional filter by campaign IDs.
  dataType:
    type: ARRAY
    elementDataType: STRING
  value: []
*/
SELECT
  advertiser,
  campaign,
  campaign_id_string,
  CASE
    WHEN traffic_event_subtype = 'AD_IMP' THEN (
      CASE
        WHEN SECONDS_BETWEEN (impression_dt, conversion_event_dt) <= 60 THEN '1 | < 1 MIN'
        WHEN SECONDS_BETWEEN (impression_dt, conversion_event_dt) <= 600 THEN '2 | 1 - 10 MIN'
        WHEN SECONDS_BETWEEN (impression_dt, conversion_event_dt) <= 1800 THEN '3 | 10 - 30 MIN'
        WHEN SECONDS_BETWEEN (impression_dt, conversion_event_dt) <= 3600 THEN '4 | 30 - 60 MIN'
        WHEN SECONDS_BETWEEN (impression_dt, conversion_event_dt) <= 7200 THEN '5 | 1 - 2 HRS'
        WHEN SECONDS_BETWEEN (impression_dt, conversion_event_dt) <= 43200 THEN '6 | 2 - 12 HRS'
        WHEN SECONDS_BETWEEN (impression_dt, conversion_event_dt) <= 86400 THEN '7 | 12 - 24 HRS'
        WHEN SECONDS_BETWEEN (impression_dt, conversion_event_dt) <= 604800 THEN '8 | 1 - 7 DAYS'
        ELSE '9 | 7+ DAYS'
      END
    )
    WHEN traffic_event_subtype = 'AD_CLICK' THEN (
      CASE
        WHEN SECONDS_BETWEEN (click_dt, conversion_event_dt) <= 60 THEN '1 | < 1 MIN'
        WHEN SECONDS_BETWEEN (click_dt, conversion_event_dt) <= 600 THEN '2 | 1 - 10 MIN'
        WHEN SECONDS_BETWEEN (click_dt, conversion_event_dt) <= 1800 THEN '3 | 10 - 30 MIN'
        WHEN SECONDS_BETWEEN (click_dt, conversion_event_dt) <= 3600 THEN '4 | 30 - 60 MIN'
        WHEN SECONDS_BETWEEN (click_dt, conversion_event_dt) <= 7200 THEN '5 | 1 - 2 HRS'
        WHEN SECONDS_BETWEEN (click_dt, conversion_event_dt) <= 43200 THEN '6 | 2 - 12 HRS'
        WHEN SECONDS_BETWEEN (click_dt, conversion_event_dt) <= 86400 THEN '7 | 12 - 24 HRS'
        WHEN SECONDS_BETWEEN (click_dt, conversion_event_dt) <= 604800 THEN '8 | 1 - 7 DAYS'
        ELSE '9 | 7+ DAYS'
      END
    )
    ELSE 'Other'
  END AS time_to_conversion,
  SUM(purchases) AS purchases,
  SUM(total_purchases) AS total_brand_purchases
FROM
  amazon_attributed_events_by_conversion_time
WHERE
  (
    CUSTOM_PARAMETER('ad_product_type') IS NULL
    OR CARDINALITY(CUSTOM_PARAMETER('ad_product_type')) = 0
    OR ARRAY_CONTAINS(
      CUSTOM_PARAMETER('ad_product_type'),
      COALESCE(ad_product_type, 'DSP')
    )
  )
  AND (
    CUSTOM_PARAMETER('campaign_id') IS NULL
    OR CARDINALITY(CUSTOM_PARAMETER('campaign_id')) = 0
    OR ARRAY_CONTAINS(
      CUSTOM_PARAMETER('campaign_id'),
      campaign_id_string
    )
  )
GROUP BY
  1,
  2,
  3,
  4