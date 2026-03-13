-- Instructional Query: Custom Attribution - Last Touch --
/*
 ------- Customization Instructions -------
 1) All advertisers should run the exploratory query first to select the appropriate campaign filters (required) and ASIN filters
 (optional, but recommended for ASIN advertisers). Campaigns are updated at the top of the query. Search 'ASIN' to find ASIN filters.
 2) To run this query across DSP and Sponsored Ads campaigns, search 'UPDATE' to identify all filters to update. Do not remove any sections.
 3) To run this query across DSP campaigns only, search 'Sponsored Ads-specific'. Delete the Sponsored Ads sections.
 Then search 'UPDATE' to update the remaining sections of the query.
 4) To run this query across DSP campaigns only for off-amazon conversions, follow the instructions from #3.
 Then search for 'off-amazon' in this query to change the conversion metric to off-amazon conversions.
 You have the option to remove the calculated value for total_units_sold and total_product_sales, since they will not return values
 for off-amazon conversions.
 5) This query is view-aware by default for DSP campaigns.
 To make this query non-view-aware for DSP campaigns, search 'DSP view-aware'. Remove this section.
 6a) This query considers views and clicks for DSP.
 The query will prioritize clicks over impressions. To only consider clicks for DSP attribution, search for 'UPDATE DSP Traffic Qualifications'.
 6b) This query considers clicks only for Sponsored Products.
 If you want to consider both clicks and impressions for Sponsored Products and prioritize clicks over impressions, search for 'UPDATE SP Traffic Qualifications'.
 6c) This query considers clicks only for Sponsored Display.
 If you want to consider both clicks and impressions for Sponsored Display and prioritize clicks over impressions, search for 'UPDATE SD Traffic Qualifications'.
 6d) This query considers clicks only for Sponsored Brands.
 If you want to consider both clicks and impressions for Sponsored Brands and prioritize clicks over impressions, search for 'UPDATE SB Traffic Qualifications'.
 6e) To change the traffic priority and make clicks and impression equal, search 'UPDATE traffic priority'.
 If you include both clicks and impressions, the query will prioritize clicks over impressions.
 To change this, search 'UPDATE traffic priority'.
 7) To run this query across Sponsored Ads campaigns only, search 'DSP-specific'. Delete the three DSP sections.
 Then search 'UPDATE' to update the remaining sections of the query.
 8) To change the lookback window from the default setting of 28 days, search 'UPDATE Lookback Window' for instructions.
 */
WITH ---------- start DSP-specific section 1 of 3 ----------
dsp_traffic_type (traffic_event_type) AS (
  /* OPTIONAL UPDATE DSP Traffic Qualifications: Delete '('IMP'),' below to attribute based on DSP clicks only. 
   To attribute based on the most recent traffic event (either the impression or click), do not make any changes below.*/
  VALUES
    ('IMP'),
    ('CLICK')
),
---------- end DSP-specific section 1 of 3 ----------
---------- start Sponsored Ads-specific section 1 of 3 ----------
sp_traffic_type (traffic_event_type) AS (
  /* OPTIONAL UPDATE SP Traffic Qualifications: Uncomment '('IMP'),' below to attribute based on SP clicks + impressions. This is not recommended. The default setting is to keep clicks only.*/
  VALUES
    -- ('IMP'),
    ('CLICK')
),
sd_traffic_type (traffic_event_type) AS (
  /* OPTIONAL UPDATE SD Traffic Qualifications: Uncomment '('IMP'),' below to attribute based on SD clicks + impressions. This is not recommended. The default setting is to keep clicks only.*/
  VALUES
    -- ('IMP'),
    ('CLICK')
),
sb_traffic_type (traffic_event_type) AS (
  /* OPTIONAL UPDATE SB Traffic Qualifications: Uncomment '('IMP'),' below to attribute based on SB clicks + impressions. This is not recommended. The default setting is to keep clicks only.*/
  VALUES
    -- ('IMP'),
    ('CLICK')
),
st_traffic_type (traffic_event_type) AS (
  /* OPTIONAL UPDATE ST Traffic Qualifications: Uncomment '('IMP'),' below to attribute based on SB clicks + impressions. This is not recommended. The default setting is to keep clicks only.*/
  VALUES
    ('IMP'),
    ('CLICK')
),
---------- end Sponsored Ads-specific section 1 of 3 ----------
traffic AS (
  ---------- start DSP-specific section 2 of 3 ----------
  -- Read DSP impression events.
  -- Deduplicate DSP clicks and views for the same impression
  SELECT
    user_id,
    advertiser,
    'dsp' AS ad_product_type,
    campaign_id_string,
    campaign,
    traffic_dt_utc,
    traffic_event_type,
    impressions,
    clicks
  FROM
    (
      SELECT
        user_id,
        advertiser,
        campaign_id_string,
        campaign,
        traffic_dt_utc,
        traffic_event_type,
        impressions,
        clicks,
        -- Prioritize clicks over views for the same impression
        ROW_NUMBER() OVER (
          PARTITION BY user_id,
          campaign_id_string,
          request_tag
          ORDER BY
            CASE
              WHEN traffic_event_type = 'CLICK' THEN 1
              WHEN traffic_event_type = 'IMP' THEN 2
              ELSE 3
            END ASC,
            traffic_dt_utc DESC
        ) AS event_priority
      FROM
        (
          -- Collect all DSP events
          SELECT
            user_id,
            advertiser,
            'dsp' AS ad_product_type,
            campaign_id_string,
            campaign,
            request_tag,
            impression_dt_utc AS traffic_dt_utc,
            'IMP' AS traffic_event_type,
            impressions,
            0 AS clicks
          FROM
            /* OPTIONAL UPDATE Lookback Window: Include impression events from up to X days before conversion events. The setting below is 28 days.
             It's not recommended to extend the window beyond 28 days for ASIN conversion advertisers because the conversions in conversions_with_relevance are 
             only included if a customer was served a traffic event over the last 28 days. Search 'custom attribution' in the instructional query library to learn more.
             Off-Amazon conversion advertisers have the option extend this beyond 28 days. If updating, search 'TABLE(EXTEND_TIME_WINDOW' and update in all locations in this query. 
             And also search 'match_age BETWEEN 0 AND 28' to update this as well.*/
            TABLE(
              EXTEND_TIME_WINDOW('dsp_impressions', 'P28D', 'P0D')
            )
          WHERE
            user_id IS NOT NULL ---------- start DSP view-aware section ----------
            -- Only include impressions for non-view-aware placements. For view-aware placements, we will use view events.
            AND NOT COALESCE(supply_source_is_view_aware, TRUE)
            AND NOT COALESCE(placement_is_view_aware, TRUE)
            AND RANDOM() < COALESCE(placement_view_rate, supply_source_view_rate, 1.0)
          UNION ALL
          SELECT
            user_id,
            advertiser,
            'dsp' AS ad_product_type,
            campaign_id_string,
            campaign,
            impression_id AS request_tag,
            event_dt_utc AS traffic_dt_utc,
            'IMP' AS traffic_event_type,
            viewable_impressions + unmeasurable_viewable_impressions AS impressions,
            0 AS clicks
          FROM
            /* OPTIONAL UPDATE Lookback Window: Include impression events from up to X days before conversion events. The setting below is 28 days.
             It's not recommended to extend the window beyond 28 days for ASIN conversion advertisers because the conversions in conversions_with_relevance are only 
             included if a customer was served a traffic event over the last 28 days. Search 'custom attribution' in the instructional query library to learn more.
             Off-Amazon conversion advertisers have the option extend this beyond 28 days. If updating, search 'TABLE(EXTEND_TIME_WINDOW' and update in all locations in this query. 
             And also search 'match_age BETWEEN 0 AND 28' to update this as well. */
            TABLE(EXTEND_TIME_WINDOW('dsp_views', 'P28D', 'P0D'))
          WHERE
            -- dsp_views contains other types of events such as measurable impressions, so we filter to just views
            (
              event_type = 'VIEW'
              OR event_type = 'SYNTHETIC_VIEW'
            )
            AND user_id IS NOT NULL ---------- end DSP view-aware section ----------
          UNION ALL
          SELECT
            -- Read DSP click events.
            user_id,
            advertiser,
            'dsp' AS ad_product_type,
            campaign_id_string,
            campaign,
            request_tag,
            impression_dt_utc AS traffic_dt_utc,
            'CLICK' AS traffic_event_type,
            0 AS impressions,
            clicks
          FROM
            /* OPTIONAL UPDATE Lookback Window: Include click events from up to X days before conversion events. The setting below is 28 days. 
             It's not recommended to extend the window beyond 28 days for ASIN conversion advertisers. Off-Amazon conversion advertisers have the option extend this beyond 28 days.
             If updating, search 'TABLE(EXTEND_TIME_WINDOW' and update in all locations in this query. And also search 'match_age BETWEEN 0 AND 28' to update this as well.*/
            TABLE(EXTEND_TIME_WINDOW('dsp_clicks', 'P28D', 'P0D'))
          WHERE
            user_id IS NOT NULL
        )
    )
  WHERE
    event_priority = 1 ---------- end DSP view-aware section ----------
    ---------- start Sponsored Ads-specific section 2 of 3 ----------
  UNION ALL
  -- Read all sponsored ads click and impression events (all ad product types, all campaigns).
  SELECT
    user_id,
    advertiser,
    ad_product_type,
    campaign_id_string,
    campaign,
    event_dt_utc AS traffic_dt_utc,
    (
      CASE
        WHEN clicks < 1 THEN 'IMP'
        ELSE 'CLICK'
      END
    ) AS traffic_event_type,
    impressions,
    clicks
  FROM
    /*OPTIONAL UPDATE Lookback Window: Include impression and click events from up to X days before conversion events. The setting below is 28 days. 
     It's not recommended to extend the window beyond 28 days for Sponsored Ads.
     If updating, search 'TABLE(EXTEND_TIME_WINDOW' and update in all locations in this query. 
     And also search 'match_age BETWEEN 0 AND 28' to update this as well.*/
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
    advertiser,
    campaign_id_string,
    campaign,
    conversions,
    total_units_sold,
    total_product_sales,
    user_id,
    event_category,
    event_dt_utc
  FROM
    conversions_with_relevance
  WHERE
    -- OPTIONAL UPDATE change event_category to 'off-Amazon' for off-Amazon conversion advertisers.
    -- event_category = 'off-Amazon'
    event_category = 'purchase'
    AND user_id IS NOT NULL -- OPTIONAL UPDATE the ASINs based on your exploratory query. The column tracked_item includes the ASINs tracked.
    -- AND tracked_item in ('ASIN1234', 'ASIN5678')
    -- If including event category = 'off-Amazon', if desired, you can add a filter for selecting Mobile  Measurement Partner, Conversions API, and/or Amazon Ad Tag in conversion_event_source_name.
    -- AND conversion_event_source_name in ('Mobile Measurement Partner', 'Conversions API', 'Amazon Ad Tag')
    -- Also, if including event_category = 'off-Amazon', then include a filter for selecting a single event_subtype (potentially grouped by similarity). Below are the label keys for nubers and adjust the query template below with the corresponding value.
    -- event_subtype = '53' it means Add to shopping cart
    -- event_subtype = '7' it means Application
    -- event_subtype = '140' it means Checkout
    -- event_subtype = '136' it means Contact
    -- event_subtype = '141' it means Lead
    -- event_subtype = '54' it means Off-Amazon purchase
    -- event_subtype = '133' it means Other
    -- event_subtype = '134' it means Page View
    -- event_subtype = '135' it means Search
    -- event_subtype = '21' it means Sign-up
    -- event_subtype = '5' it means Subscribe
    -- event_subtype = '37' it means Mobile app first starts
    -- AND conversion_event_subtype in ('53', '7', '140', '136', '141', '54', '133', '134', '135', '21', '5', '37') -- Select the numbers you wish to use
),
-- Join conversion events to traffic events based on the user ID and relevant campaign ID.
matched AS (
  ---------- start DSP-specific section 3 of 3 ----------
  -- matched DSP conversions and traffic
  SELECT
    c.conversion_id,
    c.advertiser,
    c.campaign_id_string,
    c.campaign,
    IF(t.traffic_event_type = 'CLICK', 1, 2) AS match_type,
    SECONDS_BETWEEN(t.traffic_dt_utc, c.event_dt_utc) AS match_age,
    c.conversions,
    c.total_units_sold,
    c.total_product_sales,
    c.user_id
  FROM
    cwr c
    JOIN traffic t ON (
      c.user_id = t.user_id
      AND c.campaign_id_string = t.campaign_id_string
      AND c.advertiser = t.advertiser
    )
  WHERE
    t.ad_product_type = 'dsp'
    AND t.traffic_event_type IN (
      SELECT
        traffic_event_type
      FROM
        dsp_traffic_type
    ) ---------- end DSP-specific section 3 of 3 ----------
    ---------- start Sponsored Ads-specific section 3 of 3 ----------
  UNION ALL
  -- matched all sponsored ads conversions and traffic (all ad product types, all campaigns)
  SELECT
    c.conversion_id,
    c.advertiser,
    c.campaign_id_string,
    c.campaign,
    IF(t.traffic_event_type = 'CLICK', 1, 2) AS match_type,
    SECONDS_BETWEEN(t.traffic_dt_utc, c.event_dt_utc) AS match_age,
    c.conversions,
    c.total_units_sold,
    c.total_product_sales,
    c.user_id
  FROM
    traffic t
    JOIN cwr c ON (
      c.user_id = t.user_id
      AND c.campaign = t.campaign
      AND c.advertiser = t.advertiser
    )
  WHERE
    t.ad_product_type != 'dsp'
    AND (
      (t.ad_product_type = 'sponsored_products' AND t.traffic_event_type IN (SELECT traffic_event_type FROM sp_traffic_type))
      OR (t.ad_product_type = 'sponsored_display' AND t.traffic_event_type IN (SELECT traffic_event_type FROM sd_traffic_type))
      OR (t.ad_product_type = 'sponsored_brands' AND t.traffic_event_type IN (SELECT traffic_event_type FROM sb_traffic_type))
      OR (t.ad_product_type = 'sponsored_television' AND t.traffic_event_type IN (SELECT traffic_event_type FROM st_traffic_type))
    ) ---------- end Sponsored Ads-specific section 3 of 3 ----------
),
-- For each conversion event, rank all the matching traffic events based on match type and age, and filter out traffic outside of the lookback window.
ranked AS (
  SELECT
    advertiser,
    campaign_id_string,
    campaign,
    -- Calculate the match rank for just this campaign-conversion event pair. Rank the match based on last touch.
    --OPTIONAL UPDATE traffic priority if your query includes traffic from both clicks and impressions.
    --By default, the ranking below prioritizes clicks over impressions. Remove 'match_type ASC,' to prioritize based on match_age only.
    ROW_NUMBER() OVER(
      PARTITION BY conversion_id
      ORDER BY
        match_age ASC,
        match_type ASC
    ) AS match_rank,
    conversions,
    total_units_sold,
    total_product_sales,
    user_id
  FROM
    matched
  WHERE
    -- Filter out matches where the traffic event is after or more than 28 days before the conversion event.
    match_age BETWEEN 0 AND 28 * 24 * 60 * 60
),
-- Filter to only the best matching traffic event for each conversion event.
-- Calculate conversion metric sums for each campaign.
attributed_conversions AS (
  SELECT
    r.advertiser,
    r.campaign_id_string,
    r.campaign,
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
    3
),
-- Include campaign impressions, clicks and user reach info.
traffic_campaigns AS (
  SELECT
    advertiser,
    campaign_id_string,
    campaign,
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
  'Last Touch' AS attribution_model,
  t.advertiser,
  c.campaign_id_string,
  c.campaign,
  t.ad_product_type,
  t.impressions,
  t.clicks,
  t.user_reach,
  c.users_that_converted,
  c.conversions,
  c.users_that_converted / t.user_reach AS conversion_rate,
  c.total_units_sold,
  c.total_product_sales
FROM
  attributed_conversions c
  JOIN traffic_campaigns t
    ON c.campaign = t.campaign
    AND c.advertiser = t.advertiser