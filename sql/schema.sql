-- Star/snowflake schema for the games warehouse (SQLite).
-- Relationships are declared here, at table creation: SQLite cannot add a foreign key later.
PRAGMA foreign_keys = ON;

-- drop in reverse dependency order so the script can be re-run
DROP TABLE IF EXISTS fact_play;
DROP TABLE IF EXISTS fact_library;
DROP TABLE IF EXISTS bridge_game_genre;
DROP TABLE IF EXISTS dim_game;
DROP TABLE IF EXISTS dim_date;
DROP TABLE IF EXISTS dim_genre;
DROP TABLE IF EXISTS dim_category;
DROP TABLE IF EXISTS dim_publisher;
DROP TABLE IF EXISTS dim_developer;
DROP TABLE IF EXISTS dim_series;

-- ---------- dimensions ----------
CREATE TABLE dim_series (
    series_id    INTEGER PRIMARY KEY,
    series_name  TEXT NOT NULL UNIQUE
);

CREATE TABLE dim_developer (
    developer_id    INTEGER PRIMARY KEY,
    developer_name  TEXT NOT NULL UNIQUE
);

CREATE TABLE dim_publisher (
    publisher_id    INTEGER PRIMARY KEY,
    publisher_name  TEXT NOT NULL UNIQUE
);

CREATE TABLE dim_category (
    category_id    INTEGER PRIMARY KEY,
    category_name  TEXT NOT NULL UNIQUE
);

CREATE TABLE dim_genre (
    genre_id    INTEGER PRIMARY KEY,
    genre_name  TEXT NOT NULL UNIQUE
);

CREATE TABLE dim_date (               -- one row per month
    date_id     INTEGER PRIMARY KEY,  -- YYYYMM, e.g. 202312
    month_start TEXT NOT NULL,        -- YYYY-MM-DD
    year        INTEGER NOT NULL,
    quarter     INTEGER NOT NULL CHECK (quarter BETWEEN 1 AND 4),
    month       INTEGER NOT NULL CHECK (month BETWEEN 1 AND 12),
    month_name  TEXT NOT NULL
);

CREATE TABLE dim_game (
    game_id       INTEGER PRIMARY KEY,
    game_key      TEXT NOT NULL UNIQUE,   -- normalized name (business key)
    game_name     TEXT NOT NULL,
    release_date  TEXT,
    series_id     INTEGER REFERENCES dim_series(series_id),        -- NULL = standalone game
    developer_id  INTEGER REFERENCES dim_developer(developer_id),
    publisher_id  INTEGER REFERENCES dim_publisher(publisher_id),
    category_id   INTEGER REFERENCES dim_category(category_id)
);

-- many-to-many: a game has several genres, a genre has several games.
-- weight = 1 / number of genres of the game, so weighted sums add up to the real total.
CREATE TABLE bridge_game_genre (
    game_id   INTEGER NOT NULL REFERENCES dim_game(game_id),
    genre_id  INTEGER NOT NULL REFERENCES dim_genre(genre_id),
    weight    REAL NOT NULL CHECK (weight > 0 AND weight <= 1),
    PRIMARY KEY (game_id, genre_id)
);

-- ---------- facts ----------
-- grain: one row per game in the library
CREATE TABLE fact_library (
    game_id            INTEGER PRIMARY KEY REFERENCES dim_game(game_id),
    critic_score       REAL CHECK (critic_score BETWEEN 0 AND 100),
    played             INTEGER NOT NULL CHECK (played IN (0, 1)),
    completion_status  TEXT CHECK (completion_status IN ('Yes', 'No', 'Infinite')),
    owned              INTEGER CHECK (owned IN (0, 1)),
    anticipated        INTEGER CHECK (anticipated IN (0, 1))       -- NULL = already done
);

-- grain: one row per played-game entry (a week or month slot)
CREATE TABLE fact_play (
    play_id          INTEGER PRIMARY KEY,
    game_id          INTEGER NOT NULL REFERENCES dim_game(game_id),
    play_month_id    INTEGER NOT NULL REFERENCES dim_date(date_id),
    slot_type        TEXT NOT NULL CHECK (slot_type IN ('Week', 'Month')),
    slot_number      INTEGER NOT NULL,
    hours_played     REAL NOT NULL CHECK (hours_played >= 0),
    personal_rating  REAL CHECK (personal_rating BETWEEN 0 AND 100),   -- NULL = not rated
    completed        INTEGER NOT NULL CHECK (completed IN (0, 1)),
    date_played      TEXT,
    UNIQUE (slot_type, slot_number)
);

CREATE INDEX idx_game_series     ON dim_game(series_id);
CREATE INDEX idx_game_developer  ON dim_game(developer_id);
CREATE INDEX idx_game_publisher  ON dim_game(publisher_id);
CREATE INDEX idx_game_category   ON dim_game(category_id);
CREATE INDEX idx_bridge_genre    ON bridge_game_genre(genre_id);
CREATE INDEX idx_play_game       ON fact_play(game_id);
CREATE INDEX idx_play_month      ON fact_play(play_month_id);
