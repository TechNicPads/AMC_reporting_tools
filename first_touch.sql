-- first touch
WITH 
traffic AS (
  SELECT
    user_id,
    advertiser,
    'dsp' AS ad_product_type,
    campaign_id,
    campaign,
    impression_dt AS traffic_dt,
    'IMP' AS traffic_event_type,
    impressions,
    0 AS clicks
  FROM
    TABLE(
      EXTEND_TIME_WINDOW('dsp_impressions', 'P28D', 'P0D')
    )
  WHERE
    user_id IS NOT NULL ---------- start DSP view-aware section ----------
    -- Only include impressions for non-view-aware placements. For view-aware placements, we will use view events.
    AND NOT COALESCE(supply_source_is_view_aware, TRUE)
    AND NOT COALESCE(placement_is_view_aware, TRUE) -- Estimate whether or not the impression was viewable based on the view rate.
    AND RANDOM() < COALESCE(placement_view_rate, supply_source_view_rate, 1.0)
  UNION ALL
  SELECT
    user_id,
    advertiser,
    'dsp' AS ad_product_type,
    campaign_id,
    campaign,
    event_dt AS traffic_dt,
    'IMP' AS traffic_event_type,
    viewable_impressions AS impressions,
    0 AS clicks
  FROM
    TABLE(EXTEND_TIME_WINDOW('dsp_views', 'P28D', 'P0D'))
  WHERE
    -- dsp_views contains other types of events such as measurable impressions, so we filter to just views
    event_type = 'VIEW'
    OR event_type = 'SYNTHETIC_VIEW'
    AND user_id IS NOT NULL ---------- end DSP view-aware section ----------
  UNION ALL
  -- Read DSP click events.
  SELECT
    user_id,
    advertiser,
    'dsp' AS ad_product_type,
    campaign_id,
    campaign,
    click_dt AS traffic_dt,
    'CLICK' AS traffic_event_type,
    0 AS impressions,
    clicks
  FROM
    TABLE(EXTEND_TIME_WINDOW('dsp_clicks', 'P28D', 'P0D'))
  WHERE
user_id IS NOT NULL 
  UNION ALL
  -- Read Sponsored Ads click and impression events.
  SELECT
    user_id,
    advertiser,
    ad_product_type,
    -- Sponsored Products do not have customer-facing campaign ids.
    '' AS campaign_id,
    campaign,
    event_dt AS traffic_dt,
    (
      CASE
        WHEN clicks < 1 THEN 'IMP'
        ELSE 'CLICK'
      END
    ) AS traffic_event_type,
    impressions,
    clicks
  FROM
    TABLE(
      EXTEND_TIME_WINDOW('sponsored_ads_traffic', 'P28D', 'P0D')
    )
  WHERE
     user_id IS NOT NULL
  UNION ALL
  -- Read Sponsored Display click and impression events.
  SELECT
    user_id,
    advertiser,
    ad_product_type,
    -- Sponsored Ads do not have customer-facing campaign ids.
    '' AS campaign_id,
    campaign,
    event_dt AS traffic_dt,
    (
      CASE
        WHEN clicks < 1 THEN 'IMP'
        ELSE 'CLICK'
      END
    ) AS traffic_event_type,
    impressions,
    clicks
  FROM
    TABLE(
      EXTEND_TIME_WINDOW('sponsored_ads_traffic', 'P28D', 'P0D')
    )
  WHERE
    user_id IS NOT NULL
  UNION ALL
  -- Read Sponsored Brands click and impression events.
  SELECT
    user_id,
    advertiser,
    ad_product_type,
    -- Sponsored Ads do not have customer-facing campaign ids.
    '' AS campaign_id,
    campaign,
    event_dt AS traffic_dt,
    (
      CASE
        WHEN clicks < 1 THEN 'IMP'
        ELSE 'CLICK'
      END
    ) AS traffic_event_type,
    impressions,
    clicks
  FROM
    TABLE(
      EXTEND_TIME_WINDOW('sponsored_ads_traffic', 'P28D', 'P0D')
    )
  WHERE
     user_id IS NOT NULL ---------- end Sponsored Ads-specific section 2 of 3----------
),
-- Read conversion events with campaign relevance from the conversions_with_relevance data source.
cwr AS(
  SELECT
    conversion_id,
    campaign_id,
    campaign,
    advertiser,
    conversions,
    total_units_sold,
    total_product_sales,
    user_id,
    event_category,
    event_dt
  FROM
    conversions_with_relevance
  WHERE
    event_category = 'purchase'
    AND user_id IS NOT NULL
    
),
-- Join conversion events to traffic events based on the user ID and relevant campaign ID.
matched AS (
  ---------- start DSP-specific section 3 of 3 ----------
  -- matched DSP conversions and traffic
  SELECT
    c.conversion_id,
    c.campaign_id,
    c.campaign,
    c.advertiser,
    c.event_dt,
    IF(t.traffic_event_type = 'CLICK', 1, 2) AS match_type,
    SECONDS_BETWEEN(t.traffic_dt, c.event_dt) AS match_age,
    c.conversions,
    c.total_units_sold,
    c.total_product_sales,
    c.user_id
  FROM
    cwr c
    JOIN traffic t ON (
      c.user_id = t.user_id
      AND c.campaign_id = t.campaign_id and c.advertiser = t.advertiser
    )
  
  UNION ALL
  -- matched Sponsored Products conversions and traffic
  SELECT
    c.conversion_id,
    c.campaign_id,
    c.campaign,
    c.advertiser,
    c.event_dt,
    IF(t.traffic_event_type = 'CLICK', 1, 2) AS match_type,
    SECONDS_BETWEEN(t.traffic_dt, c.event_dt) AS match_age,
    c.conversions,
    c.total_units_sold,
    c.total_product_sales,
    c.user_id
  FROM
    traffic t
    JOIN cwr c ON (
      c.user_id = t.user_id
      AND c.campaign = t.campaign and c.advertiser = t.advertiser
    )

   
  UNION ALL
  -- matched Sponsored Display conversions and traffic
  SELECT
    c.conversion_id,
    c.campaign_id,
    c.campaign,
    c.advertiser,
    c.event_dt,
    IF(t.traffic_event_type = 'CLICK', 1, 2) AS match_type,
    SECONDS_BETWEEN(t.traffic_dt, c.event_dt) AS match_age,
    c.conversions,
    c.total_units_sold,
    c.total_product_sales,
    c.user_id
  FROM
    traffic t
    JOIN cwr c ON (
      c.user_id = t.user_id
      AND c.campaign = t.campaign and c.advertiser = t.advertiser
    )
 
  UNION ALL
  -- matched Sponsored Brands conversions and traffic
  SELECT
    c.conversion_id,
    c.campaign_id,
    c.campaign,
    c.advertiser,
    c.event_dt,
    IF(t.traffic_event_type = 'CLICK', 1, 2) AS match_type,
    SECONDS_BETWEEN(t.traffic_dt, c.event_dt) AS match_age,
    c.conversions,
    c.total_units_sold,
    c.total_product_sales,
    c.user_id
  FROM
    traffic t
    JOIN cwr c ON (
      c.user_id = t.user_id
      AND c.campaign = t.campaign and c.advertiser = t.advertiser
    )
  
),
-- For each conversion event, rank all the matching traffic events based on match type and age, and filter out traffic outside of the lookback window.
ranked AS (
  SELECT
    campaign_id,
    campaign,
    advertiser,
    event_dt,
    --OPTIONAL UPDATE traffic priority if your query includes traffic from both clicks and impressions.
    --By default, the ranking below prioritizes clicks over impressions. Remove 'match_type ASC,' to prioritize based on match_age only.
    ROW_NUMBER() OVER(
      PARTITION BY conversion_id
      ORDER BY
        match_age DESC,
        match_type ASC
    ) AS match_rank,
    conversions,
    total_units_sold,
    total_product_sales,
    user_id
  FROM
    matched
  WHERE
    -- OPTIONAL UPDATE Filter out matches where the traffic event is after or more than 28 days before the conversion event.
    match_age BETWEEN 0 AND 28 * 24 * 60 * 60
),
-- Filter to only the best matching traffic event for each conversion event.
-- Calculate conversion metric sums for each campaign.
attributed_conversions AS (
  SELECT
    r.campaign_id,
    r.campaign,
    r.advertiser,
    r.event_dt AS ev_date,
    COUNT(DISTINCT user_id) users_that_converted,
    SUM(r.conversions) AS conversions,
    SUM(r.total_units_sold) AS total_units_sold,
    SUM(r.total_product_sales) AS total_product_sales
  FROM
    ranked r
  WHERE
    -- Filter to only the best matching traffic event.
    r.match_rank = 1
  GROUP BY
    1,
    2,
    3,
    4
),
-- Include campaign impressions, clicks and user reach info.
traffic_campaigns AS (
  SELECT
    campaign_id,
    campaign,
    Advertiser,
    ad_product_type,
    COUNT(DISTINCT user_id) user_reach,
    SUM(impressions) AS impressions,
    SUM(clicks) AS clicks
  FROM
    traffic
  GROUP BY
    1,
    2,
    3,
    4
)
SELECT
  c.ev_date,
  'First Touch' AS attribution_model,
  t.ad_product_type,
  c.advertiser,
  t.campaign,
  sum(t.user_reach) reach

FROM
  attributed_conversions c
  JOIN traffic_campaigns t ON c.campaign = t.campaign and c.advertiser = t.advertiser
  group by 1,2,3,4,5