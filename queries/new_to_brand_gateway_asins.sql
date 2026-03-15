-- Instructional Query: NTB Gateway ASINs --
WITH users AS (
  SELECT
    advertiser,
    tracked_asin,
    user_id,
    (IF(new_to_brand = TRUE, 1, 0)) AS ntb_users
  FROM
    amazon_attributed_events_by_conversion_time
  WHERE
    purchases > 0
    AND advertiser IS NOT NULL
  GROUP BY
    advertiser,
    tracked_asin,
    user_id,
    new_to_brand
),
asin_ranks AS (
  SELECT
    advertiser,
    tracked_asin,
    COUNT(DISTINCT user_id) AS all_users_with_purchase,
    SUM(ntb_users) AS ntb_users,
    SUM(ntb_users) / COUNT(DISTINCT user_id) * 100 AS ntb_percentage
  FROM
    users
  GROUP BY
    advertiser,
    tracked_asin
)
SELECT
  advertiser,
  tracked_asin,
  all_users_with_purchase,
  ntb_users,
  ntb_percentage,
  RANK() OVER (
    PARTITION BY advertiser
    ORDER BY
      -- OPTIONAL UPDATE: if you want to rank by ntb_percentage instead of ntb_users, change ntb_users to ntb_percentage.
      ntb_users DESC
  ) AS gateway_asin_rank
FROM
  asin_ranks