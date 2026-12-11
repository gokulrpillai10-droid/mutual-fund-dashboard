-- SQLite queries over data/mf.db (tables: schemes, nav). Same logic as metrics.py, for SQL-first review.

-- 1) Daily drawdown from running peak (window function)
CREATE VIEW IF NOT EXISTS v_drawdown AS
SELECT scheme_code, date, nav,
       MAX(nav) OVER (PARTITION BY scheme_code ORDER BY date
                      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS running_peak,
       nav * 1.0 / MAX(nav) OVER (PARTITION BY scheme_code ORDER BY date
                      ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) - 1 AS drawdown
FROM nav;

-- 2) Latest 3Y CAGR per scheme (NAV on/before the date exactly 3 calendar years earlier)
CREATE VIEW IF NOT EXISTS v_cagr_3y AS
WITH last AS (SELECT scheme_code, MAX(date) AS d1 FROM nav GROUP BY scheme_code),
base AS (
  SELECT l.scheme_code, l.d1,
         (SELECT MAX(date) FROM nav n WHERE n.scheme_code = l.scheme_code
            AND n.date <= date(l.d1, '-3 years')) AS d0
  FROM last l)
SELECT b.scheme_code, b.d1, b.d0,
       POWER(n1.nav / n0.nav, 1.0/3) - 1 AS cagr_3y
FROM base b
JOIN nav n1 ON n1.scheme_code = b.scheme_code AND n1.date = b.d1
JOIN nav n0 ON n0.scheme_code = b.scheme_code AND n0.date = b.d0;

-- 3) Category comparison on the latest 3Y CAGR (median needs a window; SQLite has no MEDIAN)
SELECT s.category, COUNT(*) AS n, ROUND(AVG(c.cagr_3y), 4) AS mean_3y
FROM v_cagr_3y c JOIN schemes s USING (scheme_code)
GROUP BY s.category ORDER BY mean_3y DESC;
