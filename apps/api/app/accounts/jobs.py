import logging
import uuid
from typing import Any

from app.accounts.models import Account

log = logging.getLogger("app.accounts")


async def send_welcome_email(ctx: dict[str, Any], account_id: str) -> None:
    async with ctx["sessionmaker"]() as db:
        account = await db.get(Account, uuid.UUID(account_id))
    if account is None:
        return
    # Replace with your email provider (e.g. Amazon SES). Never log the address itself.
    log.info("welcome email sent", extra={"fields": {"account_id": account_id}})
