-- =============================================================================
-- sample_data/seed.sql
-- SaaS metrics database — realistic enough to generate meaningful analytics.
-- Designed so natural language questions produce interesting answers.
--
-- Sample questions to try:
--   "What is our monthly revenue trend over the last 12 months?"
--   "Which plan generates the most revenue?"
--   "What is the average customer lifetime value by acquisition channel?"
--   "Show me churn rate by month"
--   "Which countries have the most enterprise customers?"
--   "What is the revenue breakdown by plan this quarter?"
-- =============================================================================

-- Users / customers table
CREATE TABLE IF NOT EXISTS customers (
    id              SERIAL PRIMARY KEY,
    email           VARCHAR(150),
    company_name    VARCHAR(200),
    plan            VARCHAR(20),          -- starter | growth | enterprise
    country         VARCHAR(50),
    acquisition_channel VARCHAR(50),      -- organic | paid | referral | partner
    mrr             NUMERIC(10,2),        -- monthly recurring revenue
    signup_date     DATE,
    churned_at      DATE,                 -- null if still active
    lifetime_value  NUMERIC(12,2)
);

-- Monthly revenue snapshots
CREATE TABLE IF NOT EXISTS monthly_revenue (
    id          SERIAL PRIMARY KEY,
    month       DATE,                     -- first day of month
    plan        VARCHAR(20),
    new_mrr     NUMERIC(12,2),            -- revenue from new customers
    churned_mrr NUMERIC(12,2),            -- revenue lost to churn
    expansion_mrr NUMERIC(12,2),          -- expansion from upgrades
    total_mrr   NUMERIC(12,2)
);

-- Product usage events
CREATE TABLE IF NOT EXISTS usage_events (
    id          SERIAL PRIMARY KEY,
    customer_id INTEGER REFERENCES customers(id),
    event_type  VARCHAR(50),              -- login | api_call | export | report_view
    event_date  DATE,
    value       INTEGER DEFAULT 1
);

-- Support tickets
CREATE TABLE IF NOT EXISTS support_tickets (
    id           SERIAL PRIMARY KEY,
    customer_id  INTEGER REFERENCES customers(id),
    category     VARCHAR(50),             -- billing | technical | feature_request | onboarding
    priority     VARCHAR(20),             -- low | medium | high | critical
    status       VARCHAR(20),             -- open | resolved | escalated
    created_at   DATE,
    resolved_at  DATE,
    satisfaction INTEGER                  -- 1-5 rating
);

-- ── Seed: Customers (800 rows) ─────────────────────────────────────────────

INSERT INTO customers (email, company_name, plan, country, acquisition_channel, mrr, signup_date, churned_at, lifetime_value)
SELECT
    'user' || i || '@company' || (i % 200) || '.com',
    'Company ' || i,
    CASE
        WHEN i % 10 < 5 THEN 'starter'
        WHEN i % 10 < 8 THEN 'growth'
        ELSE 'enterprise'
    END,
    (ARRAY['US','UK','CA','AU','DE','FR','IN','SG','BR','NL'])[1 + (i % 10)],
    (ARRAY['organic','paid','referral','partner'])[1 + (i % 4)],
    CASE
        WHEN i % 10 < 5 THEN ROUND((49 + random() * 51)::numeric, 2)          -- starter: $49-$99
        WHEN i % 10 < 8 THEN ROUND((199 + random() * 201)::numeric, 2)         -- growth: $199-$399
        ELSE              ROUND((999 + random() * 1001)::numeric, 2)            -- enterprise: $999-$1999
    END,
    CURRENT_DATE - (random() * 730 + 30)::int * INTERVAL '1 day',
    CASE WHEN random() < 0.12 THEN CURRENT_DATE - (random() * 180)::int * INTERVAL '1 day' ELSE NULL END,
    0  -- will update below
FROM generate_series(1, 800) AS i;

-- Update lifetime_value based on plan and tenure
UPDATE customers SET lifetime_value =
    ROUND((mrr * EXTRACT(EPOCH FROM (COALESCE(churned_at, CURRENT_DATE) - signup_date)) / 2592000)::numeric, 2);

-- ── Seed: Monthly Revenue (24 months) ─────────────────────────────────────

INSERT INTO monthly_revenue (month, plan, new_mrr, churned_mrr, expansion_mrr, total_mrr)
SELECT
    DATE_TRUNC('month', CURRENT_DATE - (n || ' months')::INTERVAL)::DATE,
    plan,
    ROUND((base_new + random() * variance)::numeric, 2),
    ROUND((base_churn + random() * 2000)::numeric, 2),
    ROUND((base_expansion + random() * 1000)::numeric, 2),
    0  -- computed below
FROM (
    SELECT
        generate_series(0, 23) AS n,
        unnest(ARRAY['starter','growth','enterprise']) AS plan,
        unnest(ARRAY[8000, 25000, 45000]) AS base_new,
        unnest(ARRAY[5000, 15000, 20000]) AS variance,
        unnest(ARRAY[1200, 2500, 5000]) AS base_churn,
        unnest(ARRAY[500, 1500, 3000]) AS base_expansion
) sub;

-- Compute total_mrr as cumulative (simplified: new - churn + expansion with growth trend)
UPDATE monthly_revenue mr SET total_mrr = (
    SELECT ROUND((
        base_total * (1 + 0.02 * (23 - EXTRACT(MONTH FROM AGE(CURRENT_DATE, mr.month))))
        + mr.new_mrr - mr.churned_mrr + mr.expansion_mrr
    )::numeric, 2)
    FROM (SELECT
        CASE mr2.plan
            WHEN 'starter'    THEN 85000
            WHEN 'growth'     THEN 210000
            WHEN 'enterprise' THEN 380000
        END AS base_total
    FROM monthly_revenue mr2 WHERE mr2.id = mr.id LIMIT 1) t
);

-- ── Seed: Usage Events (15,000 rows) ──────────────────────────────────────

INSERT INTO usage_events (customer_id, event_type, event_date, value)
SELECT
    1 + (random() * 799)::int,
    (ARRAY['login','api_call','export','report_view','dashboard_view'])[1 + (random() * 4)::int],
    CURRENT_DATE - (random() * 365)::int * INTERVAL '1 day',
    1 + (random() * 9)::int
FROM generate_series(1, 15000);

-- ── Seed: Support Tickets (2,500 rows) ────────────────────────────────────

INSERT INTO support_tickets (customer_id, category, priority, status, created_at, resolved_at, satisfaction)
SELECT
    1 + (random() * 799)::int,
    (ARRAY['billing','technical','feature_request','onboarding'])[1 + (random() * 3)::int],
    (ARRAY['low','medium','high','critical'])[1 + (random() * 3)::int],
    (ARRAY['open','resolved','escalated'])[1 + (random() * 2)::int],
    CURRENT_DATE - (random() * 365)::int * INTERVAL '1 day',
    CASE WHEN random() < 0.7 THEN CURRENT_DATE - (random() * 300)::int * INTERVAL '1 day' ELSE NULL END,
    CASE WHEN random() < 0.6 THEN 1 + (random() * 4)::int ELSE NULL END
FROM generate_series(1, 2500);

-- ── Helpful views ─────────────────────────────────────────────────────────

-- Monthly active customers by plan
CREATE VIEW monthly_active_customers AS
SELECT
    DATE_TRUNC('month', signup_date)::DATE AS month,
    plan,
    COUNT(*) AS new_customers
FROM customers
GROUP BY 1, 2;

-- Revenue by channel
CREATE VIEW revenue_by_channel AS
SELECT
    acquisition_channel,
    plan,
    COUNT(*) AS customers,
    ROUND(SUM(mrr)::numeric, 2) AS total_mrr,
    ROUND(AVG(lifetime_value)::numeric, 2) AS avg_ltv
FROM customers
WHERE churned_at IS NULL
GROUP BY 1, 2;
