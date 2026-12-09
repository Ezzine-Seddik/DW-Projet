"""EXTRACT: read the raw Excel files, return untouched DataFrames."""
import logging
from pathlib import Path

import pandas as pd

log = logging.getLogger(__name__)

# paths are relative to the folder the script is run from (src/)
GAME_LIST_FILE = Path("./data/raw/Game List.xlsx")
DONE_GAMES_FILE = Path("./data/raw/Done Games.xlsx")


def read_game_list() -> pd.DataFrame:
    df = pd.read_excel(GAME_LIST_FILE, sheet_name="Full List")
    log.info("extracted Game List: %s rows x %s cols", *df.shape)
    return df


def read_done_games() -> pd.DataFrame:
    df = pd.read_excel(DONE_GAMES_FILE, sheet_name="Completed")
    log.info("extracted Done Games: %s rows x %s cols", *df.shape)
    return df
