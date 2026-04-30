import logging
from typing import List, Any, Optional
import pandas as pd
from googleapiclient.discovery import Resource
from googleapiclient.errors import HttpError

from src.config import GoogleCreds

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class GoogleSheetsTools:
    """
    A class to handle Google Sheets operations using the Google Sheets API.
    
    This class provides methods for reading and writing data to Google Sheets,
    with support for batch operations and error handling.
    
    Attributes:
        service (Resource): The Google Sheets API service instance
        spreadsheet_id (str): The ID of the target spreadsheet
    """
    
    def __init__(self, spreadsheet_id: str) -> None:
        """
        Initialize GoogleSheetsTools with a spreadsheet ID.

        Args:
            spreadsheet_id: The ID of the Google Spreadsheet to work with

        Raises:
            ValueError: If spreadsheet_id is empty
        """
        if not spreadsheet_id:
            raise ValueError("spreadsheet_id must not be empty")
            
        self.spreadsheet_id: str = spreadsheet_id
        self.service: Resource = GoogleCreds("sheets", "v4").create_service()
        logger.info(f"Initialized GoogleSheetsTools for spreadsheet: {spreadsheet_id}")

    def read_sheet(self, sheet_name: str, range_name: str = "A1:Z1000") -> List[List[Any]]:
        """
        Read data from a specific sheet and range.

        Args:
            sheet_name: Name of the sheet to read from
            range_name: Range to read (default: "A1:Z1000")

        Returns:
            List[List[Any]]: The data read from the sheet

        Raises:
            HttpError: If the API request fails
            ValueError: If sheet_name is empty
        """
        if not sheet_name:
            raise ValueError("sheet_name must not be empty")
            
        try:
            range_spec = f"{sheet_name}!{range_name}"
            logger.debug(f"Reading range: {range_spec}")
            
            result = self.service.spreadsheets().values().get(spreadsheetId=self.spreadsheet_id, range=range_spec).execute()
            
            values = result.get('values', [])
            logger.info(f"Successfully read {len(values)} rows from {sheet_name}")
            return values
            
        except HttpError as e:
            logger.error(f"Failed to read sheet {sheet_name}: {str(e)}")
            raise

    def write_sheet(self, sheet_name: str, data: List[List[Any]], range_name: Optional[str] = None) -> None:
        """
        Write data to a specific sheet.

        Args:
            sheet_name: Name of the sheet to write to
            data: 2D array of data to write
            range_name: Optional range specification (default: None)

        Raises:
            HttpError: If the API request fails
            ValueError: If sheet_name is empty or data is invalid
        """
        if not sheet_name:
            raise ValueError("sheet_name must not be empty")
        if not data:
            raise ValueError("data must not be empty")
            
        try:
            range_spec = f"{sheet_name}!{range_name}" if range_name else sheet_name
            logger.debug(f"Writing to range: {range_spec}")
            
            body = {
                'values': data
            }
            
            self.service.spreadsheets().values().update(
                spreadsheetId=self.spreadsheet_id,
                range=range_spec,
                valueInputOption='RAW',
                body=body
            ).execute()
            
            logger.info(f"Successfully wrote {len(data)} rows to {sheet_name}")
            
        except HttpError as e:
            logger.error(f"Failed to write to sheet {sheet_name}: {str(e)}")
            raise

    def append_to_sheet(self, sheet_name: str, data: List[List[Any]]) -> None:
        """
        Append data to the end of a sheet.

        Args:
            sheet_name: Name of the sheet to append to
            data: 2D array of data to append

        Raises:
            HttpError: If the API request fails
            ValueError: If sheet_name is empty or data is invalid
        """
        if not sheet_name:
            raise ValueError("sheet_name must not be empty")
        if not data:
            raise ValueError("data must not be empty")
            
        try:
            range_spec = f"{sheet_name}!A1"
            logger.debug(f"Appending to sheet: {sheet_name}")
            
            body = {
                'values': data
            }
            
            self.service.spreadsheets().values().append(
                spreadsheetId=self.spreadsheet_id,
                range=range_spec,
                valueInputOption='RAW',
                insertDataOption='INSERT_ROWS',
                body=body
            ).execute()
            
            logger.info(f"Successfully appended {len(data)} rows to {sheet_name}")
            
        except HttpError as e:
            logger.error(f"Failed to append to sheet {sheet_name}: {str(e)}")
            raise

    def clear_sheet(self, sheet_name: str, range_name: Optional[str] = None) -> None:
        """
        Clear data from a specific sheet or range.

        Args:
            sheet_name: Name of the sheet to clear
            range_name: Optional range to clear (default: None, clears entire sheet)

        Raises:
            HttpError: If the API request fails
            ValueError: If sheet_name is empty
        """
        if not sheet_name:
            raise ValueError("sheet_name must not be empty")
            
        try:
            range_spec = f"{sheet_name}!{range_name}" if range_name else sheet_name
            logger.debug(f"Clearing range: {range_spec}")
            
            self.service.spreadsheets().values().clear(
                spreadsheetId=self.spreadsheet_id,
                range=range_spec
            ).execute()
            
            logger.info(f"Successfully cleared {range_spec}")
            
        except HttpError as e:
            logger.error(f"Failed to clear sheet {sheet_name}: {str(e)}")
            raise

    def get_sheet_names(self) -> List[str]:
        """
        Get a list of all sheet names in the spreadsheet.

        Returns:
            List[str]: List of sheet names

        Raises:
            HttpError: If the API request fails
        """
        try:
            spreadsheet = self.service.spreadsheets().get(
                spreadsheetId=self.spreadsheet_id
            ).execute()
            
            sheet_names = [sheet['properties']['title'] for sheet in spreadsheet['sheets']]
            logger.info(f"Retrieved {len(sheet_names)} sheet names")
            return sheet_names
            
        except HttpError as e:
            logger.error(f"Failed to get sheet names: {str(e)}")
            raise

    def update_sheet_from_df(self, sheet_name: str, df: pd.DataFrame, start_cell: str = "A1") -> None:
        """
        Update a sheet with data from a pandas DataFrame.
        Includes headers, excludes index.
        
        Args:
            sheet_name: Name of the sheet to write to
            df: pandas DataFrame containing the data
            start_cell: Top-left cell to start writing (default: "A1")
            
        Raises:
            ValueError: If sheet_name is empty or df is empty/invalid
        """
        if not sheet_name:
            raise ValueError("sheet_name must not be empty")
        if df is None:
             raise ValueError("DataFrame cannot be None")
             
        # Convert DataFrame to list of lists, including headers
        # df.columns.tolist() gives headers
        # df.values.tolist() gives data
        
        headers = df.columns.tolist()
        values = df.values.tolist()
        
        # Combine headers and values
        data = [headers] + values
        
        # Determine range if start_cell is A1, we can just write to sheet_name (starts at A1)
        # But write_sheet takes optional range_name.
        # If start_cell is provided, we construct the range, e.g. "A1" -> "A1".
        
        # Call write_sheet
        self.write_sheet(sheet_name, data, range_name=start_cell)



if __name__ == "__main__":
    ss = GoogleSheetsTools("13SaW1pSc35zVjtAZCuTn-heiOaLZ5PmmbOEEC_oy_Bw")
  
    df = pd.DataFrame({
        'ColA': [1, 2, 3],
        'ColB': ['A', 'B', 'C']
    })
    
    ss.update_sheet_from_df("AMC Accounts", df)
    
    print("GoogleSheetsTools initialized. 'update_sheet_from_df' is ready.")

