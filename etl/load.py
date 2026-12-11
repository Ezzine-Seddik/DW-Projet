"""LOAD: write DataFrames to CSV (clean and marts layers) and load the marts into SQLite."""
import logging
import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd

log = logging.getLogger(__name__)

GAME_LIST_CLEAN = Path("./data/clean/game_list_clean.csv")
DONE_GAMES_CLEAN = Path("./data/clean/done_games_clean.csv")
MARTS_FOLDER = Path("./data/marts")
DB_FILE = Path("./sql/warehouse.db")
SCHEMA_FILE = Path("./sql/schema.sql")

# insertion order: a table must be loaded after the tables its foreign keys point to
TABLE_ORDER = ["dim_series", "dim_developer", "dim_publisher", "dim_category", "dim_genre",
               "dim_date", "dim_game", "bridge_game_genre", "fact_library", "fact_play"]


def save_csv(df: pd.DataFrame, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, date_format="%Y-%m-%d", encoding="utf-8")
    log.info("saved %s rows -> %s", len(df), path)
    return path


def save_marts(tables: dict) -> None:
    for name, df in tables.items():
        save_csv(df, MARTS_FOLDER / f"{name}.csv")


def create_database() -> None:
    """Create an empty SQLite database from sql/schema.sql (tables, keys, constraints)."""
    DB_FILE.parent.mkdir(parents=True, exist_ok=True)
    DB_FILE.unlink(missing_ok=True)          # always rebuild from scratch
    with closing(sqlite3.connect(DB_FILE)) as conn:
        conn.executescript(SCHEMA_FILE.read_text(encoding="utf-8"))
    log.info("created %s from %s", DB_FILE, SCHEMA_FILE)


def load_marts_to_sqlite() -> None:
    """Insert the marts CSVs into the tables created by schema.sql."""
    with closing(sqlite3.connect(DB_FILE)) as conn:
        conn.execute("PRAGMA foreign_keys = ON")      # per connection: reject broken relations
        for name in TABLE_ORDER:
            df = pd.read_csv(MARTS_FOLDER / f"{name}.csv").convert_dtypes()
            df.to_sql(name, conn, if_exists="append", index=False)
        conn.commit()
        broken = conn.execute("PRAGMA foreign_key_check").fetchall()
        assert not broken, f"broken foreign keys: {broken[:5]}"
        log.info("loaded %s tables into %s, foreign keys OK", len(TABLE_ORDER), DB_FILE)
