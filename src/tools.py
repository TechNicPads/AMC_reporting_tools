import logging
import pandas as pd
import time

from functools import wraps
from src.google_sheets import GoogleSheetsTools

logger = logging.getLogger(__name__)


def retry_on_failure(max_retries: int = 3, initial_delay: float = 1.0):
    """Decorator for retrying functions on failure with exponential backoff."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            delay = initial_delay
            last_exception = None
            
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    last_exception = e
                    if attempt < max_retries - 1:
                        logger.warning(f"Attempt {attempt + 1} failed: {str(e)}. Retrying in {delay} seconds...")
                        time.sleep(delay)
                        delay *= 2
                    else:
                        logger.error(f"All {max_retries} attempts failed. Last error: {str(e)}")
                        raise last_exception
            return None
        return wrapper
    return decorator


def save_df_to_sheets(sheet_id: str, sheet_name: str, data_frame: pd.DataFrame, range_name: str = "A1") -> None:
    """
    Save a pandas DataFrame to a Google Sheet.
    
    Args:
        sheet_id: The ID of the target spreadsheet
        sheet_name: The name of the sheet
        data_frame: The DataFrame to save
        range_name: The start cell (default: "A1")
    """
    ws = GoogleSheetsTools(sheet_id)
    ws.update_sheet_from_df(sheet_name, data_frame, range_name)
