"""LOAD (to the clean layer): write cleaned DataFrames to data/clean as CSV."""
import logging
from pathlib import Path

import pandas as pd

log = logging.getLogger(__name__)

GAME_LIST_CLEAN = Path("./data/clean/game_list_clean.csv")
DONE_GAMES_CLEAN = Path("./data/clean/done_games_clean.csv")


def save_clean(df: pd.DataFrame, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, date_format="%Y-%m-%d", encoding="utf-8")
    log.info("saved %s rows -> %s", len(df), path)
    return path
