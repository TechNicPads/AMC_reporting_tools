/*Query Template : Time to Conversion On-Amazon*/
WITH campaign_avg AS (
  SELECT
    advertiser,
    campaign,
    CAST(
      ROUND(
        AVG(
          CASE
            WHEN traffic_event_subtype = 'AD_IMP' THEN SECONDS_BETWEEN(impression_dt, conversion_event_dt) / 3600.0
            WHEN traffic_event_subtype = 'AD_CLICK' THEN SECONDS_BETWEEN(click_dt, conversion_event_dt) / 3600.0
            ELSE NULL
          END
        )
      ) AS INTEGER
    ) AS avg_time_to_conversion_per_campaign
  FROM
    amazon_attributed_events_by_conversion_time
  WHERE
    purchases > 0
    AND (
      ARRAY_CONTAINS(CUSTOM_PARAMETER('tracked'), 'ALL')
      OR ARRAY_CONTAINS(CUSTOM_PARAMETER('tracked'), tracked_asin)
      OR CUSTOM_PARAMETER('tracked') IS NULL
      OR CARDINALITY(CUSTOM_PARAMETER('tracked')) = 0
    )
    OR (
      ARRAY_CONTAINS(CUSTOM_PARAMETER('campaign_id'), 'ALL')
      OR CUSTOM_PARAMETER('campaign_id') IS NULL
      OR CARDINALITY(CUSTOM_PARAMETER('campaign_id')) = 0
      OR ARRAY_CONTAINS(
        CUSTOM_PARAMETER('campaign_id'),
        campaign_id_string
      )
    )
  GROUP BY
    advertiser,
    campaign
)
SELECT
  main.advertiser,
  main.campaign,
  main.campaign_id_string,
  main.campaign_id,
  CASE
    WHEN main.traffic_event_subtype = 'AD_IMP' THEN (
      CASE
        WHEN SECONDS_BETWEEN(main.impression_dt, main.conversion_event_dt) <= 60 THEN '1 | < 1 MIN'
        WHEN SECONDS_BETWEEN(main.impression_dt, main.conversion_event_dt) <= 600 THEN '2 | 1 - 10 MIN'
        WHEN SECONDS_BETWEEN(main.impression_dt, main.conversion_event_dt) <= 1800 THEN '3 | 10 - 30 MIN'
        WHEN SECONDS_BETWEEN(main.impression_dt, main.conversion_event_dt) <= 3600 THEN '4 | 30 - 60 MIN'
        WHEN SECONDS_BETWEEN(main.impression_dt, main.conversion_event_dt) <= 7200 THEN '5 | 1 - 2 HRS'
        WHEN SECONDS_BETWEEN(main.impression_dt, main.conversion_event_dt) <= 43200 THEN '6 | 2 - 12 HRS'
        WHEN SECONDS_BETWEEN(main.impression_dt, main.conversion_event_dt) <= 86400 THEN '7 | 12 - 24 HRS'
        WHEN SECONDS_BETWEEN(main.impression_dt, main.conversion_event_dt) <= 604800 THEN '8 | 1 - 7 DAYS'
        ELSE '9 | 7+ DAYS'
      END
    )
    WHEN main.traffic_event_subtype = 'AD_CLICK' THEN (
      CASE
        WHEN SECONDS_BETWEEN(main.click_dt, main.conversion_event_dt) <= 60 THEN '1 | < 1 MIN'
        WHEN SECONDS_BETWEEN(main.click_dt, main.conversion_event_dt) <= 600 THEN '2 | 1 - 10 MIN'
        WHEN SECONDS_BETWEEN(main.click_dt, main.conversion_event_dt) <= 1800 THEN '3 | 10 - 30 MIN'
        WHEN SECONDS_BETWEEN(main.click_dt, main.conversion_event_dt) <= 3600 THEN '4 | 30 - 60 MIN'
        WHEN SECONDS_BETWEEN(main.click_dt, main.conversion_event_dt) <= 7200 THEN '5 | 1 - 2 HRS'
        WHEN SECONDS_BETWEEN(main.click_dt, main.conversion_event_dt) <= 43200 THEN '6 | 2 - 12 HRS'
        WHEN SECONDS_BETWEEN(main.click_dt, main.conversion_event_dt) <= 86400 THEN '7 | 12 - 24 HRS'
        WHEN SECONDS_BETWEEN(main.click_dt, main.conversion_event_dt) <= 604800 THEN '8 | 1 - 7 DAYS'
        ELSE '9 | 7+ DAYS'
      END
    )
    ELSE 'Other'
  END AS time_to_conversion,
  ROUND(
    AVG(
      CASE
        WHEN main.traffic_event_subtype = 'AD_IMP' THEN SECONDS_BETWEEN(main.impression_dt, main.conversion_event_dt) / 3600.0
        WHEN main.traffic_event_subtype = 'AD_CLICK' THEN SECONDS_BETWEEN(main.click_dt, main.conversion_event_dt) / 3600.0
        ELSE NULL
      END
    ),
    2
  ) AS avg_time_to_conversion_hours,
  ca.avg_time_to_conversion_per_campaign,
  SUM(main.purchases) AS purchases,
  SUM(main.total_purchases) AS total_brand_purchases
FROM
  amazon_attributed_events_by_conversion_time main
  LEFT JOIN campaign_avg ca ON main.campaign = ca.campaign AND main.advertiser = ca.advertiser
WHERE
  purchases > 0
  AND (
    ARRAY_CONTAINS(CUSTOM_PARAMETER('tracked'), 'ALL')
    OR ARRAY_CONTAINS(CUSTOM_PARAMETER('tracked'), tracked_asin)
    OR CUSTOM_PARAMETER('tracked') IS NULL
    OR CARDINALITY(CUSTOM_PARAMETER('tracked')) = 0
  )
  OR (
    ARRAY_CONTAINS(CUSTOM_PARAMETER('campaign_id'), 'ALL')
    OR CUSTOM_PARAMETER('campaign_id') IS NULL
    OR CARDINALITY(CUSTOM_PARAMETER('campaign_id')) = 0
    OR ARRAY_CONTAINS(
      CUSTOM_PARAMETER('campaign_id'),
      main.campaign_id_string
    )
  )
GROUP BY
  main.advertiser,
  main.campaign,
  main.campaign_id_string,
  main.campaign_id,
  time_to_conversion,
  ca.avg_time_to_conversion_per_campaign