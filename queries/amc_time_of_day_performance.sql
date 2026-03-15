--Time of day performance for Amazon DSP only --
WITH impressions AS (
  SELECT
    user_id,
    SUM(impressions) AS impressions,
    SUM(total_cost / 100000) AS ad_spend,
    advertiser,
    impression_hour,
    impression_date,
    impression_dt_utc,
    campaign
  FROM
    dsp_impressions
  GROUP BY
    user_id,
    impression_hour,
    impression_date,
    impression_dt_utc,
    advertiser,
    campaign
) --Gather all sales information based on the impression hour and day
,
conversions AS (
  SELECT
    user_id,
    advertiser,
    SUM(product_sales) AS product_sales,
    SUM(purchases) AS purchases,
    SUM(units_sold) AS units_sold,
    campaign,
    ad_product_type,
    SUM(total_product_sales) AS total_product_sales,
    impression_hour,
    impression_date,
    traffic_event_dt_utc
  FROM
    amazon_attributed_events_by_conversion_time
  WHERE
    purchases > 0
    AND user_id IS NULL
    AND ad_product_type IS NULL
  GROUP BY
    user_id,
    impression_hour,
    impression_date,
    traffic_event_dt_utc,
    advertiser,
    campaign,
    ad_product_type
) --Combine the information from sales and KPIs from impression and clicks table to create the report
,
assembled_with_imp_conv AS (
  SELECT
    b.advertiser,
    b.campaign,
    (
      CASE
        WHEN b.impression_hour <= 8 THEN 'Early Morning'
        WHEN b.impression_hour <= 12 THEN 'Morning'
        WHEN b.impression_hour <= 16 THEN 'Afternoon'
        WHEN b.impression_hour <= 20 THEN 'Late Afternoon'
        WHEN b.impression_hour <= 23 THEN 'Evening'
        ELSE 'Unknown'
      END
    ) AS day_part,
    EXTRACT(
      DOW
      FROM
        b.impression_date
    ) AS day_of_week,
    b.impression_hour,
    b.impression_date,
    c.ad_product_type,
    SUM(b.impressions) AS impressions,
    SUM(b.ad_spend) AS ad_spend,
    COUNT(DISTINCT b.user_id) AS unique_reach,
    COUNT(DISTINCT c.user_id) AS users_that_purchased,
    SUM(c.product_sales) AS sales_amount,
    SUM(c.purchases) AS purchases,
    SUM(c.units_sold) AS units_sold,
    SUM(c.total_product_sales) AS sales_amount_brand
  FROM
    impressions b
    LEFT JOIN conversions c ON b.advertiser = c.advertiser
    AND b.user_id = c.user_id
    AND b.impression_hour = c.impression_hour
    AND b.impression_date = c.impression_date
    AND b.impression_dt_utc = c.traffic_event_dt_utc
    AND b.campaign = c.campaign
  GROUP BY
    b.impression_hour,
    b.impression_date,
    b.campaign,
    b.advertiser,
    day_part,
    day_of_week,
    c.ad_product_type
)
SELECT
  advertiser,
  CASE
    WHEN ad_product_type IS NULL THEN 'DSP'
    ELSE ad_product_type
  END AS ad_product_type,
  impression_hour,
  unique_reach,
  users_that_purchased,
  purchases,
  (purchases / unique_reach) AS purchase_rate
FROM
  assembled_with_imp_conv