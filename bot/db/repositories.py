import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from bot.db.models import PendingExpense, User

logger = logging.getLogger(__name__)


def upsert_user(
    session: Session,
    telegram_id: int,
    username: str | None,
    first_name: str | None,
    last_name: str | None,
) -> User:
    
    user = session.query(User).filter_by(telegram_id=telegram_id).first()

    if user is None:
        user = User(
            telegram_id=telegram_id,
            username=username,
            first_name=first_name,
            last_name=last_name,
        )
        session.add(user)
        logger.info(f"Created new user telegram_id={telegram_id} username={username}")
    else:
        user.username = username
        user.first_name = first_name
        user.last_name = last_name
        user.last_seen_at = datetime.now(timezone.utc)

    return user

def create_pending_expense(
    session: Session,
    telegram_id: int,
    expense_date: str,
    vendor: str,
    amount: float,
    currency: str,
    category: str,
    notes: str | None = None,
) -> PendingExpense:
    
    pending = PendingExpense(
        telegram_id=telegram_id,
        expense_date=expense_date,
        vendor=vendor,
        amount=amount,
        currency=currency,
        category=category,
        notes=notes,
    )
    session.add(pending)
    session.flush()  # assigns the auto-increment id without committing
    logger.info(
        f"Created pending_expense id={pending.id} for user {telegram_id}: "
        f"{vendor} {amount} {currency}"
    )
    return pending


def get_pending_expense(session: Session, pending_id: int) -> PendingExpense | None:
    """Look up a pending expense by its database ID."""
    return session.query(PendingExpense).filter_by(id=pending_id).first()


def delete_pending_expense(session: Session, pending_id: int) -> bool:
    """Delete a pending expense. Returns True if deleted, False if not found."""
    pending = session.query(PendingExpense).filter_by(id=pending_id).first()
    if pending is None:
        logger.warning(f"Tried to delete non-existent pending_expense id={pending_id}")
        return False
    session.delete(pending)
    logger.info(f"Deleted pending_expense id={pending_id}")
    return True