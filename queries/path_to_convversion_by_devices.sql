-- Instructional Query: DSP Path to Conversion by Device --
WITH ranked AS (
  SELECT
    NAMED_ROW('device', a.device_type) AS device,
    a.advertiser,
    a.user_id
  FROM
    dsp_impressions a
  WHERE
    user_id IS NOT NULL
),
assembled AS (
  SELECT
    ARRAY_SORT(COLLECT(DISTINCT a.device)) AS path,
    a.advertiser,
    a.user_id
  FROM
    ranked a
  GROUP BY
    a.advertiser,
    a.user_id
),
impressions AS (
  SELECT
    user_id,
    advertiser,
    SUM(impressions) AS impressions,
    SUM(total_cost) AS total_cost
  FROM
    dsp_impressions
  GROUP BY
    user_id,
    advertiser
),
clicks AS (
  SELECT
    user_id,
    advertiser,
    SUM(clicks) AS clicks
  FROM
    dsp_clicks
  GROUP BY
    user_id,
    advertiser
),
converted AS (
  SELECT
    user_id,
    advertiser,
    SUM(product_sales) AS product_sales,
    SUM(purchases) AS purchases,
    SUM(total_product_sales) AS total_product_sales
  FROM
    amazon_attributed_events_by_traffic_time
  WHERE
    purchases > 0
    AND user_id IS NOT NULL
  GROUP BY
    user_id,
    advertiser
),
assembled_with_imp_conv AS (
  SELECT
    a.advertiser,
    a.path AS path,
    COUNT(DISTINCT a.user_id) AS reach,
    SUM(b.impressions) AS impressions,
    SUM(b.total_cost) / 100000 AS imp_total_cost,
    SUM(cl.CLICKS) AS TOTAL_CLICKS,
    COUNT(DISTINCT c.user_id) AS users_that_purchased,
    SUM(c.product_sales) AS sales_amount,
    SUM(c.purchases) AS purchases,
    SUM(c.total_product_sales) AS sales_amount_brand
  FROM
    assembled a
    LEFT JOIN impressions b ON a.user_id = b.user_id AND a.advertiser = b.advertiser
    LEFT JOIN clicks cl ON a.user_id = cl.user_id AND a.advertiser = cl.advertiser
    LEFT JOIN converted c ON a.user_id = c.user_id AND a.advertiser = c.advertiser
  GROUP BY
    a.advertiser,
    a.path
)
SELECT
  advertiser,
  path,
  reach AS path_occurrences,
  impressions,
  imp_total_cost,
  users_that_purchased,
  sales_amount,
  sales_amount_brand,
  purchases,
  (purchases / reach) AS conversion_rate_perc_target,
  (users_that_purchased / reach) AS conversion_rate_perc_all,
  TOTAL_CLICKS,
  (sales_amount_brand / imp_total_cost) AS ROAS_sales_amount_brand,
  (sales_amount / imp_total_cost) AS ROAS_sales_amount
FROM
  assembled_with_imp_conv
