import asyncio
import logging
from datetime import date
from functools import lru_cache
from typing import Optional

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from bot.config import settings

logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
SHEET_RANGE = "Sheet1!A:F"


@lru_cache(maxsize=1)
def _get_service():
    """
    Return a cached, authenticated Google Sheets API client (synchronous).
    We wrap calls to this client in asyncio.to_thread to keep the event loop free.
    """
    logger.info("Initializing Google Sheets client...")
    credentials = Credentials.from_service_account_file(
        settings.GOOGLE_SERVICE_ACCOUNT_FILE,
        scopes=SCOPES,
    )
    service = build("sheets", "v4", credentials=credentials, cache_discovery=False)
    logger.info("Google Sheets client ready")
    return service


def _append_expense_row_sync(
    expense_date: date,
    vendor: str,
    amount: float,
    currency: str,
    category: str,
    notes: Optional[str] = None,
) -> dict:
    """Synchronous append. Called from the async wrapper via asyncio.to_thread."""
    service = _get_service()

    row = [
        expense_date.isoformat(),
        vendor,
        amount,
        currency.upper(),
        category,
        notes or "",
    ]
    body = {"values": [row]}

    try:
        result = service.spreadsheets().values().append(
            spreadsheetId=settings.GOOGLE_SHEET_ID,
            range=SHEET_RANGE,
            valueInputOption="USER_ENTERED",
            insertDataOption="INSERT_ROWS",
            body=body,
        ).execute()

        updated_range = result.get("updates", {}).get("updatedRange", "unknown")
        logger.info(f"Appended expense row to {updated_range}: {vendor} {amount} {currency}")
        return {
            "range": updated_range,
            "sheet_id": settings.GOOGLE_SHEET_ID,
        }

    except HttpError as e:
        logger.error(f"Sheets API error while appending: {e}")
        raise


async def append_expense_row(
    expense_date: date,
    vendor: str,
    amount: float,
    currency: str,
    category: str,
    notes: Optional[str] = None,
) -> dict:
    """
    Append an expense row asynchronously (non-blocking).
    Runs the sync Google API call in a thread pool.
    """
    return await asyncio.to_thread(
        _append_expense_row_sync,
        expense_date,
        vendor,
        amount,
        currency,
        category,
        notes,
    )


def _check_sheet_access_sync() -> bool:
    """Synchronous access check. Called from the async wrapper via asyncio.to_thread."""
    try:
        service = _get_service()
        meta = service.spreadsheets().get(
            spreadsheetId=settings.GOOGLE_SHEET_ID,
            fields="properties.title",
        ).execute()
        title = meta["properties"]["title"]
        logger.info(f"Sheet access OK — '{title}'")
        return True
    except Exception as e:
        logger.error(f"Sheet access failed: {e}")
        return False


async def check_sheet_access() -> bool:
    """Verify we can reach the configured spreadsheet (non-blocking)."""
    return await asyncio.to_thread(_check_sheet_access_sync)