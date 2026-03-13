-- Instructional Query: Path to Conversion by Campaign Groups
-- Please follow through the instructions in comments to customize this insight
-- AD PRODUCTS: Sponsored ads and/or Amazon DSP
/* Campaign Group Start */
/* Manual campaign grouping removed to make the query fully dynamic on all campaigns. */
/* Campaign Group End */

/* Filters Start */
/* Manual filter CTEs (dsp_campaigns, sp_campaigns, sd_campaigns, sb_campaigns, st_campaigns, tracked_asins)
   have been removed so the query always runs on all campaigns and ASINs. */
/* Filters End */

/* Query Start */
WITH impressions AS (
  -- DSP
  SELECT
    CASE
      WHEN LOWER(i.campaign) LIKE '%awareness%' OR LOWER(i.campaign) LIKE '%upper%' THEN 'DSP-Awareness'
      WHEN LOWER(i.campaign) LIKE '%retarget%'  OR LOWER(i.campaign) LIKE '%remarket%'
        OR LOWER(i.campaign) LIKE '%conversion%' OR LOWER(i.campaign) LIKE '%lower%' THEN 'DSP-Conversion'
      ELSE 'DSP-Other'
    END AS campaign_group,
    'DSP' AS product_type,
    advertiser,
    user_id,
    MIN(impression_dt) AS impression_dt_first,
    MAX(impression_dt) AS impression_dt_last,
    SUM(impressions) AS impressions,
    SUM(total_cost) AS total_cost
  FROM
    dsp_impressions i
  WHERE
    user_id IS NOT NULL
  GROUP BY
    1,
    2,
    3,
    4 -- Sponsored Products Section START

  UNION ALL

  -- Sponsored Products
  SELECT
    CASE
      WHEN LOWER(a.campaign) LIKE '%awareness%' OR LOWER(a.campaign) LIKE '%upper%' THEN 'SP-Awareness'
      WHEN LOWER(a.campaign) LIKE '%retarget%'  OR LOWER(a.campaign) LIKE '%remarket%'
        OR LOWER(a.campaign) LIKE '%conversion%' OR LOWER(a.campaign) LIKE '%lower%' THEN 'SP-Conversion'
      ELSE 'SP-Other'
    END AS campaign_group,
    'SP' AS product_type,
    advertiser,
    user_id,
    MIN(event_dt) AS impression_dt_first,
    MAX(event_dt) AS impression_dt_last,
    SUM(impressions) AS impressions,
    SUM(spend) AS total_cost
  FROM
    sponsored_ads_traffic a
  WHERE
    user_id IS NOT NULL
    AND ad_product_type = 'sponsored_products'
  GROUP BY
    1,
    2,
    3,
    4 -- Sponsored Products Section END

  -- Sponsored Display Section START
  UNION ALL

  SELECT
    CASE
      WHEN LOWER(a.campaign) LIKE '%awareness%' OR LOWER(a.campaign) LIKE '%upper%' THEN 'SD-Awareness'
      WHEN LOWER(a.campaign) LIKE '%retarget%'  OR LOWER(a.campaign) LIKE '%remarket%'
        OR LOWER(a.campaign) LIKE '%conversion%' OR LOWER(a.campaign) LIKE '%lower%' THEN 'SD-Conversion'
      ELSE 'SD-Other'
    END AS campaign_group,
    'SD' AS product_type,
    advertiser,
    user_id,
    MIN(event_dt) AS impression_dt_first,
    MAX(event_dt) AS impression_dt_last,
    SUM(impressions) AS impressions,
    SUM(spend) AS total_cost
  FROM
    sponsored_ads_traffic a
  WHERE
    user_id IS NOT NULL
    AND ad_product_type = 'sponsored_display'
  GROUP BY
    1,
    2,
    3,
    4 -- Sponsored Display Section END

  -- Sponsored Brands Section START
  UNION ALL

  SELECT
    CASE
      WHEN LOWER(a.campaign) LIKE '%awareness%' OR LOWER(a.campaign) LIKE '%upper%' THEN 'SB-Awareness'
      WHEN LOWER(a.campaign) LIKE '%retarget%'  OR LOWER(a.campaign) LIKE '%remarket%'
        OR LOWER(a.campaign) LIKE '%conversion%' OR LOWER(a.campaign) LIKE '%lower%' THEN 'SB-Conversion'
      ELSE 'SB-Other'
    END AS campaign_group,
    'SB' AS product_type,
    advertiser,
    user_id,
    MIN(event_dt) AS impression_dt_first,
    MAX(event_dt) AS impression_dt_last,
    SUM(impressions) AS impressions,
    SUM(spend) AS total_cost
  FROM
    sponsored_ads_traffic a
  WHERE
    user_id IS NOT NULL
    AND ad_product_type = 'sponsored_brands'
  GROUP BY
    1,
    2,
    3,
    4 -- Sponsored Brands Section END

  -- Sponsored Television Section START
  UNION ALL

  SELECT
    CASE
      WHEN LOWER(a.campaign) LIKE '%awareness%' OR LOWER(a.campaign) LIKE '%upper%' THEN 'ST-Awareness'
      WHEN LOWER(a.campaign) LIKE '%retarget%'  OR LOWER(a.campaign) LIKE '%remarket%'
        OR LOWER(a.campaign) LIKE '%conversion%' OR LOWER(a.campaign) LIKE '%lower%' THEN 'ST-Conversion'
      ELSE 'ST-Other'
    END AS campaign_group,
    'ST' AS product_type,
    advertiser,
    user_id,
    MIN(event_dt) AS impression_dt_first,
    MAX(event_dt) AS impression_dt_last,
    SUM(impressions) AS impressions,
    SUM(spend) AS total_cost
  FROM
    sponsored_ads_traffic a
  WHERE
    user_id IS NOT NULL
    AND ad_product_type = 'sponsored_television'
  GROUP BY
    1,
    2,
    3,
    4 -- Sponsored Television Section END
),
-- gather conversions --
converted AS (
  SELECT
    user_id,
    MAX(conversion_event_dt) AS conversion_event_dt_last,
    -- Sales metrics
    SUM(
      IF(
        ad_product_type IS NULL,
        product_sales,
        total_product_sales
      )
    ) AS product_sales,
    -- replace product_sales with total_product_sales to include brand halo sales from DSP
    SUM(
      IF(ad_product_type IS NULL, purchases, total_purchases)
    ) AS purchases,
    -- replace purchases with total_purchases to include brand halo purchases from DSP
    -- NTB sales metrics
    MAX(IF(new_to_brand = TRUE, 1, 0)) AS ntb_cust,
    SUM(
      IF(
        ad_product_type IS NULL,
        new_to_brand_product_sales,
        new_to_brand_total_product_sales
      )
    ) AS ntb_product_sales,
    -- replace new_to_brand_product_sales with new_to_brand_total_product_sales to include brand halo sales from DSP
    SUM(
      IF(
        ad_product_type IS NULL,
        new_to_brand_purchases,
        new_to_brand_total_purchases
      )
    ) AS ntb_purchases -- replace new_to_brand_purchases with new_to_brand_total_purchases to include brand halo purchases from DSP
  FROM
    amazon_attributed_events_by_traffic_time
  WHERE
    IF(ad_product_type IS NULL, purchases, total_purchases) > 0 -- replace purchases with total_purchases to include brand halo conversions from DSP
    AND user_id IS NOT NULL --AND (campaign_id IN ( Select campaign_id from dsp_campaigns) OR campaign IN (Select campaign from sp_campaigns) OR campaign IN (Select campaign from sd_campaigns) OR campaign IN (Select campaign from sb_campaigns) OR campaign IN (Select campaign from st_campaigns))  /*[4 OF 5]: Uncomment this line to apply campaign filters. Keep this line commented to skip filters*/
    --AND tracked_asin IN (Select ASIN from tracked_asins) /*[5 OF 5]: Uncomment this line to apply ASIN filters. Keep this line commented to skip filters*/
  GROUP BY
    1
),
-- only include impressions that happened before conversion event time --
filter_impressions AS (
  SELECT
    i.user_id AS imp_user_id,
    c.user_id AS pur_user_id,
    i.advertiser,
    i.campaign_group,
    i.impressions,
    i.impression_dt_first,
    i.impression_dt_last,
    i.product_type,
    -- DSP cost is reported in millicents. To calculate the cost in dollars/your currency, divide the cost value by 100,000 (1e5). Sponsored Ads spend is reported as microcents. Divide by 100,000,000 (1e8) to get the cost in dollars/your currency.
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
    LEFT JOIN converted c ON c.user_id = i.user_id
  WHERE
    (
      c.user_id IS NOT NULL
      AND i.impression_dt_first < c.conversion_event_dt_last
    )
    OR c.user_id IS NULL
),
-- order campaigns based on impression event time--
ranked AS (
  SELECT
    NAMED_ROW(
      'order',
      ROW_NUMBER() OVER (
        PARTITION BY f.imp_user_id
        ORDER BY
          f.impression_dt_first,
          f.impression_dt_last desc,
          campaign_group,
          product_type
      ),
      'campaign_group',
      f.campaign_group
    ) AS campaign_order,
    imp_user_id,
    advertiser
  FROM
    filter_impressions f
  WHERE
    f.imp_user_id IS NOT NULL
),
-- create campaign path group by user --
assembled AS (
  SELECT
    ARRAY_SORT(COLLECT(DISTINCT a.campaign_order)) AS path,
    a.imp_user_id,
    a.advertiser
  FROM
    ranked a
  GROUP BY
    a.imp_user_id,
    a.advertiser
),
-- dedupe table conversions to represent each row as each user --
filter_impressions_dedupe AS (
  SELECT
    imp_user_id AS imp_user_id,
    advertiser,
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
    imp_user_id,
    advertiser
),
-- assemble impressions and conversions --
assembled_with_imp_conv AS (
  SELECT
    a.advertiser,
    a.path AS path,
    COUNT(DISTINCT a.imp_user_id) AS reach,
    SUM(b.impressions) AS impressions,
    SUM(b.total_cost) AS total_cost,
    SUM(b.converted) AS users_that_purchased,
    SUM(b.product_sales) AS sales_amount,
    SUM(b.purchases) AS purchases,
    SUM(b.ntb_cust) AS ntb_users_that_purchased,
    SUM(b.ntb_product_sales) AS ntb_sales_amount,
    SUM(b.ntb_purchases) AS ntb_purchases
  FROM
    assembled a
    LEFT JOIN filter_impressions_dedupe b ON a.imp_user_id = b.imp_user_id AND a.advertiser = b.advertiser
  GROUP BY
    a.advertiser,
    a.path
) -- FINAL SELECT
SELECT
  advertiser,
  path,
  reach AS path_occurrences,
  impressions AS impressions,
  total_cost AS total_cost,
  users_that_purchased AS users_that_purchased,
  sales_amount AS sales_amount,
  purchases AS purchases,
  (users_that_purchased / reach) AS user_purchase_rate,
  ntb_users_that_purchased AS ntb_users_that_purchased,
  ntb_sales_amount AS ntb_sales_amount,
  ntb_purchases AS ntb_purchases,
  (ntb_users_that_purchased / users_that_purchased) AS ntb_percentage
FROM
  assembled_with_imp_conv
  /* Query End */