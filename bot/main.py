import logging
from contextlib import asynccontextmanager
from telegram import Update
from fastapi import FastAPI, Request
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from bot.config import settings

from bot.db.connection import get_session
from bot.db.repositories import upsert_user
from bot.handlers.receipts import handle_expense_callback, handle_receipt_photo
from bot.handlers.errors import global_error_handler

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    logger.info(f"/start from user {user.id} ({user.first_name})")

    with get_session() as session:
        upsert_user(
            session=session,
            telegram_id=user.id,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
        )

    await update.message.reply_text(
        f"Hi {user.first_name}! I'm your assistant. "
        f"Send me any message and I'll echo it back for now."
    )
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):

    user = update.effective_user

    with get_session() as session:
        upsert_user(
            session=session,
            telegram_id=user.id,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
        )

    await update.message.reply_text(
         "Available commands:\n"
        "/start - Start the bot\n"
        "/help - Show this message\n\n"
        "More coming soon..."
    )
async def handle_message(update: Update, context:ContextTypes.DEFAULT_TYPE):
    user_text = update.message.text
    user_id = update.effective_user.id
    logger.info(f"Message from {user_id}: {user_text}")
    user = update.effective_user
    with get_session() as session:
        upsert_user(
            session=session,
            telegram_id=user.id,
            username=user.username,
            first_name=user.first_name,
            last_name=user.last_name,
        )

    await update.message.reply_text(f"You said: {user_text}")

def build_application() -> Application:
    app = Application.builder().token(settings.TELEGRAM_BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(MessageHandler(filters.PHOTO, handle_receipt_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(CallbackQueryHandler(handle_expense_callback, pattern="^expense_"))

    app.add_error_handler(global_error_handler)

    return app

def run_polling_mode():
    from bot.db.connection import check_connection
    
    logger.info("Starting bot in POLLING mode (development)...")
    
    if not check_connection():
        raise RuntimeError("Cannot start bot: database is not reachable")
    
    app = build_application()
    app.run_polling(allowed_updates=Update.ALL_TYPES)

def run_webhook_mode():
    from bot.db.connection import check_connection
    
    logger.info("Starting bot in WEBHOOK mode (production)...")
    
    if not check_connection():
        raise RuntimeError("Cannot start bot: database is not reachable")

    tg_app = build_application()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        # Startup
        await tg_app.initialize()
        await tg_app.start()
        if settings.WEBHOOK_URL:
            webhook_url = f"{settings.WEBHOOK_URL}/webhook"
            await tg_app.bot.set_webhook(
                url=webhook_url,
                allowed_updates=Update.ALL_TYPES,
            )
            logger.info(f"Webhook registered at {webhook_url}")
        else:
            logger.warning("WEBHOOK_URL is empty — webhook not registered")
        yield
        # Shutdown
        await tg_app.stop()
        await tg_app.shutdown()

    fastapi_app = FastAPI(lifespan=lifespan)

    @fastapi_app.get("/")
    async def health_check():
        return {"status": "ok", "env": settings.ENV}

    @fastapi_app.post("/webhook")
    async def telegram_webhook(request: Request):
        data = await request.json()
        update = Update.de_json(data, tg_app.bot)
        await tg_app.process_update(update)
        return {"ok": True}

    import uvicorn
    uvicorn.run(fastapi_app, host="0.0.0.0", port=8000)

def main():
    if settings.ENV == "production":
        run_webhook_mode()
    else:
        run_polling_mode()

if __name__ == "__main__":
    main()
