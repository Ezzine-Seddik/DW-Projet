-- Analysis queries on the games warehouse. Run them in any SQLite client (DB Browser, VS Code extension, sqlite3).

-- 1. Hours played per genre (weighted, so the genre totals add up to the real total)
SELECT g.genre_name,
       ROUND(SUM(f.hours_played * b.weight), 1) AS hours
FROM fact_play f
JOIN bridge_game_genre b ON b.game_id = f.game_id
JOIN dim_genre g         ON g.genre_id = b.genre_id
GROUP BY g.genre_name
ORDER BY hours DESC;

-- 2. Average personal rating per genre (weighted average, rated games only)
SELECT g.genre_name,
       ROUND(SUM(f.personal_rating * b.weight) / SUM(b.weight), 1) AS avg_rating,
       COUNT(*) AS games
FROM fact_play f
JOIN bridge_game_genre b ON b.game_id = f.game_id
JOIN dim_genre g         ON g.genre_id = b.genre_id
WHERE f.personal_rating IS NOT NULL
GROUP BY g.genre_name
ORDER BY avg_rating DESC;

-- 3. Hours and games played per month
SELECT d.year, d.month_name,
       COUNT(*)                        AS games_played,
       ROUND(SUM(f.hours_played), 1)   AS hours
FROM fact_play f
JOIN dim_date d ON d.date_id = f.play_month_id
GROUP BY d.date_id
ORDER BY d.date_id;

-- 4. Top developers by hours played (snowflake join: fact -> dim_game -> dim_developer)
SELECT dv.developer_name,
       COUNT(*)                        AS games_played,
       ROUND(SUM(f.hours_played), 1)   AS hours
FROM fact_play f
JOIN dim_game g        ON g.game_id = f.game_id
JOIN dim_developer dv  ON dv.developer_id = g.developer_id
GROUP BY dv.developer_name
ORDER BY hours DESC
LIMIT 10;

-- 5. Library overview per category: how much is played, completed, owned
SELECT c.category_name,
       COUNT(*)                                                    AS games,
       SUM(l.played)                                               AS played,
       SUM(l.completion_status = 'Yes')                            AS completed,
       SUM(l.completion_status = 'Infinite')                       AS endless,
       SUM(l.owned)                                                AS owned
FROM fact_library l
JOIN dim_game g      ON g.game_id = l.game_id
LEFT JOIN dim_category c ON c.category_id = g.category_id
GROUP BY c.category_name
ORDER BY games DESC;

-- 6. Critic score vs my own rating (both on a 0-100 scale)
SELECT g.game_name,
       l.critic_score,
       f.personal_rating,
       ROUND(f.personal_rating - l.critic_score, 1) AS difference
FROM fact_play f
JOIN fact_library l ON l.game_id = f.game_id
JOIN dim_game g     ON g.game_id = f.game_id
WHERE f.personal_rating IS NOT NULL AND l.critic_score IS NOT NULL
ORDER BY difference DESC;

-- 7. Backlog: owned games not played yet, best critic score first
SELECT g.game_name, l.critic_score
FROM fact_library l
JOIN dim_game g ON g.game_id = l.game_id
WHERE l.owned = 1 AND l.played = 0
ORDER BY l.critic_score DESC;

-- 8. Completion rate per slot type (Week vs Month)
SELECT slot_type,
       COUNT(*)                                   AS entries,
       ROUND(100.0 * SUM(completed) / COUNT(*), 1) AS completion_pct,
       ROUND(AVG(hours_played), 1)                AS avg_hours
FROM fact_play
GROUP BY slot_type;
