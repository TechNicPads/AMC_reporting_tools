WITH impressions AS (
  SELECT
    advertiser,
    advertiser_id,
    campaign,
    entity_id,
    campaign_id,
    SUM(total_cost) AS total_cost,
    SUM(impressions) AS impressions
  FROM dsp_impressions
  WHERE user_id IS NULL
  GROUP BY
    advertiser,
    advertiser_id,
    entity_id,
    campaign,
    campaign_id
),
clicks AS (
  SELECT
    advertiser,
    advertiser_id,
    campaign,
    entity_id,
    campaign_id,
    SUM(clicks) AS clicks
  FROM dsp_clicks
  WHERE user_id IS NULL
  GROUP BY
    advertiser,
    advertiser_id,
    campaign,
    entity_id,
    campaign_id
),
converted AS (
  SELECT
    advertiser,
    advertiser_id,
    campaign,
    entity_id,
    campaign_id,
    SUM(total_purchases) AS purchases
  FROM amazon_attributed_events_by_traffic_time
  WHERE user_id IS NULL
  GROUP BY
    advertiser,
    advertiser_id,
    campaign,
    entity_id,
    campaign_id
)
SELECT
  i.advertiser,
  i.advertiser_id,
  i.campaign,
  i.entity_id,
  i.campaign_id,
  SUM(i.total_cost) / 1e5 AS total_cost,
  SUM(cl.clicks) AS clicks,
  SUM(i.impressions) AS impressions,
  SUM(c.purchases) AS purchases
FROM impressions AS i
LEFT JOIN clicks AS cl
ON
  i.advertiser_id = cl.advertiser_id AND
  i.campaign_id = cl.campaign_id
LEFT JOIN converted AS c
ON
  i.advertiser_id = c.advertiser_id AND
  i.campaign_id = c.campaign_id
GROUP BY
  i.advertiser,
  i.advertiser_id,
  i.campaign,
  i.entity_id,
  i.campaign_id