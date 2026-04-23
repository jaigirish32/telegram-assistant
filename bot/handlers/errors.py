import html
import logging
import traceback

from telegram import Update
from telegram.ext import ContextTypes

logger = logging.getLogger(__name__)


async def global_error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    """
    Catches any exception raised by any handler.
    Logs the error with full traceback, and sends the user a graceful message.
    """
    # Log the full exception with stack trace
    logger.error(
        "Exception while handling an update",
        exc_info=context.error,
    )

    # Build a concise traceback string for logging
    tb_list = traceback.format_exception(
        None, context.error, context.error.__traceback__
    )
    tb_string = "".join(tb_list)

    # Log a summary that's easy to find
    update_repr = "N/A"
    if isinstance(update, Update):
        update_repr = (
            f"user_id={update.effective_user.id if update.effective_user else 'unknown'} "
            f"chat_id={update.effective_chat.id if update.effective_chat else 'unknown'} "
            f"text={update.effective_message.text if update.effective_message and update.effective_message.text else 'N/A'}"
        )
    logger.error(f"Error context: {update_repr}")
    logger.debug(f"Full traceback:\n{tb_string}")

    # Reply to the user — but only if we have a message to reply to
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text(
                "Sorry, something went wrong on my end. Please try again in a moment."
            )
        except Exception as reply_err:
            # If even the reply fails, log and give up gracefully
            logger.error(f"Failed to send error reply: {reply_err}")