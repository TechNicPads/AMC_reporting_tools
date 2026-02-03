-- Instructional Query: Path to Conversion by Campaign Groups

WITH campaign_group (campaign_id_or_name, campaign_group) AS (
  VALUES
  -- DSP Campaigns
('', 'DSP'),
('', 'DSP'),


  -- Sponsored brands campaigns  
('', 'SB'),
('', 'SB'),

  -- Sponsored display camapigns
('', 'SD'),
('', 'SD'),

 -- Sponsored product campaigns
('', 'SP'),
('', 'SP')
),
/* Campaign Group End */

/* Query Start */
impressions AS (
  SELECT
    COALESCE(campaign_group, 'DSP-Others') AS campaign_group,
    'DSP' AS product_type,
    user_id,
    advertiser,
    MIN(impression_dt) AS impression_dt_first,
    MAX(impression_dt) AS impression_dt_last,
    SUM(impressions) AS impressions,
    SUM(total_cost) AS total_cost
  FROM
    dsp_impressions i 
    LEFT JOIN campaign_group G ON g.campaign_id_or_name = i.campaign_id
  WHERE
    user_id IS NOT NULL
  GROUP BY
    1,
    2,
    3,
    4 -- Sponsored Products Section START
  UNION ALL
  SELECT
    COALESCE(campaign_group, 'SP-Others') AS campaign_group,
    'SP' AS product_type,
    user_id,
    advertiser,
    MIN(event_dt) AS impression_dt_first,
    MAX(event_dt) AS impression_dt_last,
    SUM(impressions) AS impressions,
    SUM(spend) AS total_cost
  FROM
    sponsored_ads_traffic a 
    LEFT JOIN campaign_group G ON g.campaign_id_or_name = a.campaign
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
    COALESCE(campaign_group, 'SD-Others') AS campaign_group,
    'SD' AS product_type,
    user_id,
    advertiser,
    MIN(event_dt) AS impression_dt_first,
    MAX(event_dt) AS impression_dt_last,
    SUM(impressions) AS impressions,
    SUM(spend) AS total_cost
  FROM
    sponsored_ads_traffic a 
    LEFT JOIN campaign_group G ON g.campaign_id_or_name = a.campaign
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
    COALESCE(campaign_group, 'SB-Others') AS campaign_group,
    'SB' AS product_type,
    user_id,
    advertiser,
    MIN(event_dt) AS impression_dt_first,
    MAX(event_dt) AS impression_dt_last,
    SUM(impressions) AS impressions,
    SUM(spend) AS total_cost
  FROM
    sponsored_ads_traffic a 
    LEFT JOIN campaign_group G ON g.campaign_id_or_name = a.campaign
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
    COALESCE(campaign_group, 'ST-Others') AS campaign_group,
    'ST' AS product_type,
    user_id,
    Advertiser,
    MIN(event_dt) AS impression_dt_first,
    MAX(event_dt) AS impression_dt_last,
    SUM(impressions) AS impressions,
    SUM(spend) AS total_cost
  FROM
    sponsored_ads_traffic a 
    LEFT JOIN campaign_group G ON g.campaign_id_or_name = a.campaign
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
    conversion_event_date AS ev_date,
    user_id,
    advertiser,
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
    AND user_id IS NOT NULL 
  GROUP BY
    1,
    2,
    3
),
-- only include impressions that happened before conversion event time --
filter_impressions AS (
  SELECT
    i.user_id AS imp_user_id,
    c.user_id AS pur_user_id,
    c.ev_date AS ev_date,
    i.advertiser,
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
        PARTITION BY f.imp_user_id, f.ev_date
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
    ev_date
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
    a.ev_date
  FROM
    ranked a
  GROUP BY
    a.imp_user_id,
    a.ev_date
),
-- dedupe table conversions to represent each row as each user --
filter_impressions_dedupe AS (
  SELECT
    ev_date,
    advertiser,
    imp_user_id AS imp_user_id,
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
    ev_date, imp_user_id, advertiser
),
-- assemble impressions and conversions --
assembled_with_imp_conv AS (
  SELECT
    a.ev_date AS ev_date,
    advertiser,
    path AS path,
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
    LEFT JOIN filter_impressions_dedupe b ON a.imp_user_id = b.imp_user_id AND a.ev_date = b.ev_date
  GROUP BY
    ev_date, path, advertiser
) 

-- FINAL SELECT
SELECT
  ev_date,
  advertiser,
  path,
  reach AS path_occurrences,
  impressions AS impressions,
  total_cost AS total_cost,
  users_that_purchased AS users_that_purchased,
  sales_amount AS sales_amount,
  purchases AS purchases,
  (purchases / total_cost) AS ROAS,
  (users_that_purchased / reach) AS user_purchase_rate,
  ntb_users_that_purchased AS ntb_users_that_purchased,
  ntb_sales_amount AS ntb_sales_amount,
  ntb_purchases AS ntb_purchases,
    CASE 
    WHEN total_cost > 0 THEN ntb_sales_amount / total_cost 
    ELSE 0 
  END AS ntb_roas,

  (ntb_users_that_purchased / users_that_purchased) AS ntb_percentage
FROM
  assembled_with_imp_conv
  /* Query End */