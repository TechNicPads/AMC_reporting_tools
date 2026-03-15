-- Instructional Query: DSP Impression Frequency --
WITH impressions AS (
  SELECT
    user_id,
    advertiser,
    SUM(impressions) AS impressions
  FROM
    dsp_impressions
  WHERE
     user_id IS NOT NULL
  GROUP BY
    1,2
),
purchase as (
  SELECT 
  user_id,
  advertiser,
  ad_product_type, 
  SUM(purchases) purchases
  FROM amazon_attributed_events_by_conversion_time 
  WHERE
      PURCHASES > 0
    GROUP BY 
    1,2,3
)
SELECT
  IF(
    impressions < 20,
    CONCAT('', impressions),
    '20+'
  ) AS frequency_buckets,
  i.advertiser,
  ad_product_type, 
  COUNT(DISTINCT i.user_id) AS reach,
  COUNT(DISTINCT p.user_id) AS user_that_purchased,
  (COUNT(DISTINCT p.user_id)/COUNT(DISTINCT i.user_id)) PR
FROM
  impressions i
  left join purchase p
  on i.user_id = p.user_id
     --and i.advertiser = p.advertiser
where ad_product_type is null
GROUP BY
  frequency_buckets, ad_product_type, advertiser