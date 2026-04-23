import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from bot.db.connection import get_session
from bot.db.repositories import create_pending_expense, upsert_user
from bot.services.llm_service import extract_receipt_data
#from bot.utils.auth import authorized_only
from bot.utils.telegram_utils import download_photo_bytes
from datetime import date as date_type

from telegram.ext import ContextTypes

from bot.db.repositories import delete_pending_expense, get_pending_expense
from bot.services.sheets_service import append_expense_row

logger = logging.getLogger(__name__)

async def handle_receipt_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    message = update.message

    logger.info(f"Photo received from user {user.id}")

    with get_session() as session:
        upsert_user(
            session=session,
            telegram_id=user.id,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
        )
    status_message = await message.reply_text("Processing ...")

    try:
        image_bytes = await download_photo_bytes(message.photo)
    except Exception as e:
        logger.error(f"Failed to download photo: {e}")
        await status_message.edit_text("Couldn't download the photo. Please try sending it again.")
        return
    
    extracted = await extract_receipt_data(image_bytes)
    if "error" in extracted:
        reason = extracted.get("reason","unknown reason")
        logger.warning(f"Extraction returned error for user {user.id}: {reason}")
        await status_message.edit_text(
            f"I couldn't read that receipt.\n\n"
            f"Reason: {reason}\n\n"
            f"Try a clearer photo, or make sure the receipt isn't cropped or blurry."
        )
        return
    required_fields = {"date", "vendor", "amount", "currency", "category"}
    missing = required_fields - set(extracted.keys())
    if missing:
        logger.error(f"Extraction returned incomplete data for user {user.id}: missing {missing}")
        await status_message.edit_text(
            "The extracted data was incomplete. Please try again with a clearer photo."
        )
        return
    try:
        with get_session() as session:
            pending = create_pending_expense(
                session=session,
                telegram_id=user.id,
                expense_date=extracted["date"],
                vendor=extracted["vendor"],
                amount=float(extracted["amount"]),
                currency=extracted["currency"],
                category=extracted["category"],
                notes=extracted.get("notes") or None,
            )
        pending_id = pending.id
    except Exception as e:
        logger.error(f"Failed to save pending expense: {e}")
        await status_message.edit_text(
            "Something went wrong saving the extraction. Please try again."
        )
        return
    
    preview_text = _format_receipt_preview(extracted)
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("Save", callback_data=f"expense_save:{pending_id}"),
            InlineKeyboardButton("Discard", callback_data=f"expense_discard:{pending_id}"),
        ]
    ])
    await status_message.edit_text(
        preview_text,
        reply_markup=keyboard,
        parse_mode="HTML",
    )

    logger.info(f"Sent receipt preview to user {user.id}, pending_id={pending_id}")

def _format_receipt_preview(data: dict) -> str:
    """Format extracted receipt data as an HTML-formatted preview message."""
    notes = data.get("notes") or ""
    notes_line = f"\n <i>{notes}</i>" if notes else ""

    return (
        f"<b>Receipt detected</b>\n\n"
        f"<b>Vendor:</b> {data['vendor']}\n"
        f"<b>Date:</b> {data['date']}\n"
        f"<b>Amount:</b> {data['amount']} {data['currency']}\n"
        f"<b>Category:</b> {data['category']}"
        f"{notes_line}\n\n"
        f"Save to spreadsheet?"
    )

async def handle_expense_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = update.effective_user
    await query.answer()
    
    try:
        action, pending_id_str = query.data.split(":",1)
        pending_id = int(pending_id_str)
    except (ValueError, AttributeError) as e:
        logger.error(f"Invalid callback data {query.data!r}: {e}")
        await query.edit_message_text("Invalid button data. Please try again.")
        return
    logger.info(f"Callback from user {user.id}: action={action} pending_id={pending_id}")

    if action == "expense_discard":
        await _handle_discrad(query,pending_id,user.id)
    elif action == "expense_save":
        await _handle_save(query, pending_id, user.id)
    else:
        logger.warning(f"Unknown expense action: {action}")
        await query.edit_message_text("Unknown action. Please try again.")

async def _handle_discrad(query, pending_id: int, user_id: int):
    with get_session() as session:
        deleted  = delete_pending_expense(session,pending_id)
    
    if not deleted:
        await query.edit_message_text(
            "That receipt was already saved or discarded."
        )
        return
    
    await query.edit_message_text(
        text=f"{query.message.text_html}\n\n<i>✗ Discarded.</i>",
        parse_mode="HTML",
    )

    logger.info(f"User {user_id} discarded pending_expense id={pending_id}")

async def _handle_save(query,pending_id: int, user_id: int):
    with get_session() as session:
        pending = get_pending_expense(session, pending_id)
        if pending is None:
            await query.edit_message_text(
                "That receipt was already saved or discarded."
            )
            return

        expense_data = {
            "expense_date": pending.expense_date,
            "vendor": pending.vendor,
            "amount": pending.amount,
            "currency": pending.currency,
            "category": pending.category,
            "notes": pending.notes,
        }
    try:
        await append_expense_row(
            expense_date=date_type.fromisoformat(expense_data["expense_date"]),
            vendor=expense_data["vendor"],
            amount=expense_data["amount"],
            currency=expense_data["currency"],
            category=expense_data["category"],
            notes=expense_data["notes"],
        )
    except Exception as e:
        logger.error(f"Failed to save expense to Sheets: {e}")
        await query.edit_message_text(
            text=(
                f"{query.message.text_html}\n\n"
                f"<i>Failed to save to spreadsheet. Please try again later.</i>"
            ),
            parse_mode="HTML",
        )
        return
    with get_session() as session:
        delete_pending_expense(session, pending_id)
    await query.edit_message_text(
        text=f"{query.message.text_html}\n\n<i>✓ Saved to spreadsheet.</i>",
        parse_mode="HTML",
    )
    logger.info(f"User {user_id} saved pending_expense id={pending_id} to Sheets")