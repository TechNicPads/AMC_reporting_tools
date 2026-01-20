-- Path to Conversion by Campaign Type (Final)
-- All instances and advertisers, no date filters

WITH campaign_group (campaign_id_or_name, campaign_group) AS (
  VALUES
  -- Optional overrides if you want to force a specific grouping
  -- ('1234567890', 'Consideration'),
  -- ('My DSP Campaign Name', 'Conversion P+')
  -- ('SP_campaign_name', 'SP-Others'),
  -- ('SD_campaign_name', 'SD-Others'),
  -- ('SB_campaign_name', 'SB-Others'),
  -- ('ST_campaign_name', 'ST-Others')
  ('', '')
),

impressions AS (
  -- DSP
  SELECT
    COALESCE(
      cg.campaign_group,
      CASE
        WHEN LOWER(i.campaign) LIKE '%consideration%' THEN 'Consideration'
        WHEN LOWER(i.campaign) LIKE '%conversion p+%' THEN 'Conversion P+'
        WHEN LOWER(i.campaign) LIKE '%conversion custom audience%' THEN 'Conversion custom audience'
        WHEN LOWER(i.campaign) LIKE '%conversion%' THEN 'Conversion'
        ELSE 'DSP-Others'
      END
    ) AS campaign_group,
    'DSP' AS product_type,
    user_id,
    advertiser,
    DATE_TRUNC(
      'day',
      COALESCE(
        CAST(impression_dt AS TIMESTAMP),
        CAST(impression_dt_utc AS TIMESTAMP),
        TIMESTAMP '1900-01-01 00:00:00'
      )
    ) AS report_date,
    MIN(impression_dt) AS impression_dt_first,
    MAX(impression_dt) AS impression_dt_last,
    SUM(impressions) AS impressions,
    SUM(total_cost) AS total_cost
  FROM
    dsp_impressions i
    LEFT JOIN campaign_group cg
      ON cg.campaign_id_or_name IN (
        CAST(i.campaign_id AS VARCHAR),
        i.campaign_id_string,
        i.campaign
      )
  WHERE
    user_id IS NOT NULL
  GROUP BY
    1, 2, 3, 4, 5

  UNION ALL

  -- Sponsored Products
  SELECT
    COALESCE(cg.campaign_group, 'SP-Others') AS campaign_group,
    'SP' AS product_type,
    user_id,
    advertiser,
    DATE_TRUNC(
      'day',
      COALESCE(
        CAST(event_dt AS TIMESTAMP),
        CAST(event_dt_utc AS TIMESTAMP),
        TIMESTAMP '1900-01-01 00:00:00'
      )
    ) AS report_date,
    MIN(event_dt) AS impression_dt_first,
    MAX(event_dt) AS impression_dt_last,
    SUM(impressions) AS impressions,
    SUM(spend) AS total_cost
  FROM
    sponsored_ads_traffic a
    LEFT JOIN campaign_group cg
      ON cg.campaign_id_or_name IN (
        a.campaign_id_string,
        a.campaign
      )
  WHERE
    user_id IS NOT NULL
    AND ad_product_type = 'sponsored_products'
  GROUP BY
    1, 2, 3, 4, 5

  UNION ALL

  -- Sponsored Display
  SELECT
    COALESCE(cg.campaign_group, 'SD-Others') AS campaign_group,
    'SD' AS product_type,
    user_id,
    advertiser,
    DATE_TRUNC(
      'day',
      COALESCE(
        CAST(event_dt AS TIMESTAMP),
        CAST(event_dt_utc AS TIMESTAMP),
        TIMESTAMP '1900-01-01 00:00:00'
      )
    ) AS report_date,
    MIN(event_dt) AS impression_dt_first,
    MAX(event_dt) AS impression_dt_last,
    SUM(impressions) AS impressions,
    SUM(spend) AS total_cost
  FROM
    sponsored_ads_traffic a
    LEFT JOIN campaign_group cg
      ON cg.campaign_id_or_name IN (
        a.campaign_id_string,
        a.campaign
      )
  WHERE
    user_id IS NOT NULL
    AND ad_product_type = 'sponsored_display'
  GROUP BY
    1, 2, 3, 4, 5

  UNION ALL

  -- Sponsored Brands
  SELECT
    COALESCE(cg.campaign_group, 'SB-Others') AS campaign_group,
    'SB' AS product_type,
    user_id,
    advertiser,
    DATE_TRUNC(
      'day',
      COALESCE(
        CAST(event_dt AS TIMESTAMP),
        CAST(event_dt_utc AS TIMESTAMP),
        TIMESTAMP '1900-01-01 00:00:00'
      )
    ) AS report_date,
    MIN(event_dt) AS impression_dt_first,
    MAX(event_dt) AS impression_dt_last,
    SUM(impressions) AS impressions,
    SUM(spend) AS total_cost
  FROM
    sponsored_ads_traffic a
    LEFT JOIN campaign_group cg
      ON cg.campaign_id_or_name IN (
        a.campaign_id_string,
        a.campaign
      )
  WHERE
    user_id IS NOT NULL
    AND ad_product_type = 'sponsored_brands'
  GROUP BY
    1, 2, 3, 4, 5

  UNION ALL

  -- Sponsored Television
  SELECT
    COALESCE(cg.campaign_group, 'ST-Others') AS campaign_group,
    'ST' AS product_type,
    user_id,
    advertiser,
    DATE_TRUNC(
      'day',
      COALESCE(
        CAST(event_dt AS TIMESTAMP),
        CAST(event_dt_utc AS TIMESTAMP),
        TIMESTAMP '1900-01-01 00:00:00'
      )
    ) AS report_date,
    MIN(event_dt) AS impression_dt_first,
    MAX(event_dt) AS impression_dt_last,
    SUM(impressions) AS impressions,
    SUM(spend) AS total_cost
  FROM
    sponsored_ads_traffic a
    LEFT JOIN campaign_group cg
      ON cg.campaign_id_or_name IN (
        a.campaign_id_string,
        a.campaign
      )
  WHERE
    user_id IS NOT NULL
    AND ad_product_type = 'sponsored_television'
  GROUP BY
    1, 2, 3, 4, 5
),

converted AS (
  SELECT
    user_id,
    advertiser,
    DATE_TRUNC(
      'day',
      COALESCE(
        CAST(conversion_event_dt AS TIMESTAMP),
        TIMESTAMP '1900-01-01 00:00:00'
      )
    ) AS report_date,
    MAX(conversion_event_dt) AS conversion_event_dt_last,
    SUM(
      IF(
        ad_product_type IS NULL,
        product_sales,
        total_product_sales
      )
    ) AS product_sales,
    SUM(
      IF(ad_product_type IS NULL, purchases, total_purchases)
    ) AS purchases,
    MAX(IF(new_to_brand = TRUE, 1, 0)) AS ntb_cust,
    SUM(
      IF(
        ad_product_type IS NULL,
        new_to_brand_product_sales,
        new_to_brand_total_product_sales
      )
    ) AS ntb_product_sales,
    SUM(
      IF(
        ad_product_type IS NULL,
        new_to_brand_purchases,
        new_to_brand_total_purchases
      )
    ) AS ntb_purchases
  FROM
    amazon_attributed_events_by_traffic_time
  WHERE
    IF(ad_product_type IS NULL, purchases, total_purchases) > 0
    AND user_id IS NOT NULL
  GROUP BY
    1, 2, 3
),

filter_impressions AS (
  SELECT
    i.user_id AS imp_user_id,
    c.user_id AS pur_user_id,
    i.advertiser,
    i.report_date,
    i.campaign_group,
    i.impressions,
    i.impression_dt_first,
    i.impression_dt_last,
    i.product_type,
    IF(
      i.product_type = 'DSP',
      (i.total_cost / 1e5),
      (i.total_cost / 1e8)
    ) AS total_cost,
    c.conversion_event_dt_last,
    COALESCE(c.product_sales, 0) AS product_sales,
    COALESCE(c.purchases, 0) AS purchases,
    COALESCE(c.ntb_cust, 0) AS ntb_cust,
    COALESCE(c.ntb_purchases, 0) AS ntb_purchases,
    COALESCE(c.ntb_product_sales, 0) AS ntb_product_sales
  FROM
    impressions i
    LEFT JOIN converted c
      ON c.user_id = i.user_id
      AND c.advertiser = i.advertiser
      AND c.report_date = i.report_date
  WHERE
    (
      c.user_id IS NOT NULL
      AND i.impression_dt_first < c.conversion_event_dt_last
    )
    OR c.user_id IS NULL
),

ranked AS (
  SELECT
    ROW_NUMBER() OVER (
      PARTITION BY f.imp_user_id, f.advertiser, f.report_date
      ORDER BY
        f.impression_dt_first,
        f.impression_dt_last DESC,
        f.campaign_group,
        f.product_type
    ) AS rn,
    f.campaign_group,
    f.imp_user_id,
    f.advertiser,
    f.report_date
  FROM
    filter_impressions f
  WHERE
    f.imp_user_id IS NOT NULL
),

ranked_positions AS (
  SELECT
    imp_user_id,
    advertiser,
    report_date,
    MAX(CASE WHEN rn = 1 THEN campaign_group ELSE '' END) AS p1,
    MAX(CASE WHEN rn = 2 THEN campaign_group ELSE '' END) AS p2,
    MAX(CASE WHEN rn = 3 THEN campaign_group ELSE '' END) AS p3,
    MAX(CASE WHEN rn = 4 THEN campaign_group ELSE '' END) AS p4,
    MAX(CASE WHEN rn = 5 THEN campaign_group ELSE '' END) AS p5,
    MAX(CASE WHEN rn = 6 THEN campaign_group ELSE '' END) AS p6,
    MAX(CASE WHEN rn = 7 THEN campaign_group ELSE '' END) AS p7,
    MAX(CASE WHEN rn = 8 THEN campaign_group ELSE '' END) AS p8
  FROM
    ranked
  GROUP BY
    imp_user_id, advertiser, report_date
),

path_strings AS (
  SELECT
    imp_user_id,
    advertiser,
    report_date,
    CONCAT(
      p1,
      CASE WHEN p2 != '' THEN CONCAT(' > ', p2) ELSE '' END,
      CASE WHEN p3 != '' THEN CONCAT(' > ', p3) ELSE '' END,
      CASE WHEN p4 != '' THEN CONCAT(' > ', p4) ELSE '' END,
      CASE WHEN p5 != '' THEN CONCAT(' > ', p5) ELSE '' END,
      CASE WHEN p6 != '' THEN CONCAT(' > ', p6) ELSE '' END,
      CASE WHEN p7 != '' THEN CONCAT(' > ', p7) ELSE '' END,
      CASE WHEN p8 != '' THEN CONCAT(' > ', p8) ELSE '' END
    ) AS path
  FROM
    ranked_positions
),

filter_impressions_dedupe AS (
  SELECT
    advertiser,
    report_date,
    imp_user_id,
    SUM(impressions) AS impressions,
    SUM(total_cost) AS total_cost,
    MAX(IF(pur_user_id IS NOT NULL, 1, 0)) AS converted,
    MAX(product_sales) AS product_sales,
    MAX(purchases) AS purchases,
    MAX(ntb_cust) AS ntb_cust,
    MAX(ntb_purchases) AS ntb_purchases,
    MAX(ntb_product_sales) AS ntb_product_sales
  FROM
    filter_impressions
  GROUP BY
    imp_user_id, advertiser, report_date
),

assembled_with_imp_conv AS (
  SELECT
    p.advertiser,
    p.report_date,
    p.path,
    COUNT(DISTINCT p.imp_user_id) AS reach,
    SUM(b.impressions) AS impressions,
    SUM(b.total_cost) AS total_cost,
    SUM(b.converted) AS users_that_purchased,
    SUM(b.product_sales) AS sales_amount,
    SUM(b.purchases) AS purchases,
    SUM(b.ntb_cust) AS ntb_users_that_purchased,
    SUM(b.ntb_product_sales) AS ntb_sales_amount,
    SUM(b.ntb_purchases) AS ntb_purchases
  FROM
    path_strings p
    JOIN filter_impressions_dedupe b
      ON p.imp_user_id = b.imp_user_id
      AND p.advertiser = b.advertiser
      AND p.report_date = b.report_date
  GROUP BY
    p.advertiser, p.report_date, p.path
)

SELECT
  advertiser,
  path,
  reach AS path_occurrences,
  COALESCE(impressions, 0) AS impressions,
  COALESCE(total_cost, 0) AS total_cost,
  COALESCE(users_that_purchased, 0) AS users_that_purchased,
  COALESCE(sales_amount, 0) AS sales_amount,
  COALESCE(purchases, 0) AS purchases,
  CASE
    WHEN COALESCE(total_cost, 0) > 0 THEN purchases / total_cost
    ELSE 0
  END AS roas,
  CASE
    WHEN COALESCE(reach, 0) > 0 THEN users_that_purchased / reach
    ELSE 0
  END AS pr,
  COALESCE(ntb_users_that_purchased, 0) AS ntb_users_that_purchased,
  COALESCE(ntb_sales_amount, 0) AS ntb_sales_amount,
  COALESCE(ntb_purchases, 0) AS ntb_purchases,
  CASE
    WHEN COALESCE(total_cost, 0) > 0 THEN ntb_sales_amount / total_cost
    ELSE 0
  END AS ntb_roas,
  CASE
    WHEN COALESCE(users_that_purchased, 0) > 0 THEN ntb_users_that_purchased / users_that_purchased
    ELSE 0
  END AS ntb_percentage
FROM
  assembled_with_imp_conv
WHERE
  path IS NOT NULL
  AND path != ''
  AND advertiser IS NOT NULL
  AND report_date IS NOT NULL