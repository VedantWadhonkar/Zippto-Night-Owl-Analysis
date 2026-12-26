-- SQLite SQL. Load orders, raw_orders, experiment_assignment and store_night_calendar as in notebook 04.
DROP VIEW IF EXISTS post_launch_orders;

CREATE VIEW post_launch_orders AS
SELECT * FROM orders WHERE created_at_ist >= '2026-09-28 00:00:00';

-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT COUNT(*) AS delivered_orders FROM orders;

-- Q2: Net GMV by city since launch, ranked.
SELECT DENSE_RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS city_rank,
       city, ROUND(SUM(net_gmv), 2) AS net_gmv_inr
FROM post_launch_orders
GROUP BY city
ORDER BY city_rank, city;

-- Q3: Share of orders since launch that are night orders (%).
SELECT COUNT(*) AS total_orders,
       SUM(CASE WHEN hour_band = 'Night' THEN 1 ELSE 0 END) AS night_orders,
       ROUND(100.0 * SUM(CASE WHEN hour_band = 'Night' THEN 1 ELSE 0 END)
             / NULLIF(COUNT(*), 0), 2) AS night_share_pct
FROM post_launch_orders;

-- Q4: Average order value (GMV) of night and day orders since launch.
SELECT hour_band, COUNT(*) AS orders,
       ROUND(AVG(gmv), 2) AS aov_inr
FROM post_launch_orders
GROUP BY hour_band
ORDER BY hour_band;

-- Q5: On-time % for night and day orders since launch.
SELECT hour_band, COUNT(*) AS orders,
       SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) AS on_time_orders,
       ROUND(100.0 * SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END)
             / NULLIF(COUNT(*), 0), 2) AS on_time_pct
FROM post_launch_orders
GROUP BY hour_band
ORDER BY hour_band;

-- Q6: Contribution margin per order for night and day orders since launch.
WITH order_totals AS (
    SELECT hour_band, COUNT(*) AS orders,
           SUM(net_revenue - rider_cost_per_order - packaging_cost) AS before_store_cost
    FROM post_launch_orders
    GROUP BY hour_band
), costs AS (
    SELECT SUM(night_store_cost) AS total_store_cost
    FROM store_night_calendar
    WHERE order_date >= '2026-09-28' AND order_date < '2026-11-23'
)
SELECT hour_band, orders,
       ROUND(CASE WHEN hour_band = 'Night' THEN total_store_cost ELSE 0 END, 2) AS store_cost_inr,
       ROUND(before_store_cost - CASE WHEN hour_band = 'Night' THEN total_store_cost ELSE 0 END, 2) AS total_contribution_inr,
       ROUND((before_store_cost - CASE WHEN hour_band = 'Night' THEN total_store_cost ELSE 0 END)
             / NULLIF(orders, 0), 2) AS margin_per_order_inr
FROM order_totals CROSS JOIN costs
ORDER BY hour_band;

-- Q7: Which city has the most negative contribution margin per night order?
WITH city_orders AS (
    SELECT city, COUNT(*) AS orders,
           SUM(net_revenue - rider_cost_per_order - packaging_cost) AS before_store_cost
    FROM post_launch_orders WHERE hour_band = 'Night'
    GROUP BY city
), city_costs AS (
    SELECT city, SUM(night_store_cost) AS store_cost
    FROM store_night_calendar
    WHERE order_date >= '2026-09-28' AND order_date < '2026-11-23'
    GROUP BY city
), city_margin AS (
    SELECT c.city, COALESCE(o.orders, 0) AS orders,
           COALESCE(o.before_store_cost, 0) - c.store_cost AS contribution,
           (COALESCE(o.before_store_cost, 0) - c.store_cost)
             / NULLIF(o.orders, 0) AS margin
    FROM city_costs c LEFT JOIN city_orders o ON c.city = o.city
)
SELECT city, orders, ROUND(contribution, 2) AS total_contribution_inr,
       ROUND(margin, 2) AS margin_per_night_order_inr
FROM city_margin
WHERE orders > 0
ORDER BY margin ASC, city
LIMIT 1;

-- Q8: Night repeat rate since launch: of customers with a night order, what percentage placed at least two night orders?
WITH customer_nights AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM post_launch_orders WHERE hour_band = 'Night'
    GROUP BY customer_id
)
SELECT COUNT(*) AS night_customers,
       SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
       ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END)
             / NULLIF(COUNT(*), 0), 2) AS night_repeat_rate_pct
FROM customer_nights;

-- Q9: Refund rate (refunded GMV as % of GMV) for night and day orders since launch.
SELECT hour_band, ROUND(SUM(refund_amount), 2) AS refunds_inr,
       ROUND(SUM(gmv), 2) AS gross_gmv_inr,
       ROUND(100.0 * SUM(refund_amount) / NULLIF(SUM(gmv), 0), 2) AS refund_rate_pct
FROM post_launch_orders
GROUP BY hour_band
ORDER BY hour_band;

-- Q10: How many duplicate order rows did you remove?
SELECT COUNT(*) AS raw_rows, COUNT(DISTINCT order_id) AS unique_order_ids,
       COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed
FROM raw_orders;

-- Q11: How many raw rows have timestamps in UTC?
SELECT COUNT(*) AS utc_raw_rows
FROM raw_orders
WHERE SUBSTR(TRIM(created_at), -1) = 'Z';

-- Q12: Experiment: night orders per assigned user in free delivery and control since launch, and percent lift.
WITH night_counts AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM post_launch_orders WHERE hour_band = 'Night'
    GROUP BY customer_id
), group_rates AS (
    SELECT e.experiment_group, COUNT(*) AS assigned_users,
           SUM(COALESCE(n.night_orders, 0)) AS night_orders,
           1.0 * SUM(COALESCE(n.night_orders, 0)) / NULLIF(COUNT(*), 0) AS rate
    FROM experiment_assignment e
    LEFT JOIN night_counts n ON e.customer_id = n.customer_id
    GROUP BY e.experiment_group
)
SELECT f.assigned_users AS free_assigned_users,
       f.night_orders AS free_night_orders,
       ROUND(f.rate, 6) AS free_night_orders_per_user,
       c.assigned_users AS control_assigned_users,
       c.night_orders AS control_night_orders,
       ROUND(c.rate, 6) AS control_night_orders_per_user,
       ROUND(100.0 * (f.rate / NULLIF(c.rate, 0) - 1), 2) AS lift_pct
FROM group_rates f CROSS JOIN group_rates c
WHERE f.experiment_group = 'free_delivery' AND c.experiment_group = 'control';
