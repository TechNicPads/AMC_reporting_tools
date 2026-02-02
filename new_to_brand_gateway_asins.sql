SELECT
    conversion_event_date AS ev_date,
    advertiser,
    tracked_asin,
    COUNT(DISTINCT user_id) AS all_users_with_purchase,
    (IF(new_to_brand = TRUE, 1, 0)) AS ntb_users
FROM
    amazon_attributed_events_by_conversion_time
WHERE
    purchases > 0
    AND advertiser IS NOT NULL
GROUP BY
    ev_date,
    advertiser,
    tracked_asin,
    new_to_brand