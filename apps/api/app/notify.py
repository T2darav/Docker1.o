import logging

import httpx

from app.config import Settings

log = logging.getLogger("app.notify")


async def notify_slack(settings: Settings, text: str) -> None:
    """Post to the team's Slack channel (incoming webhook). Never fails the caller."""
    url = settings.slack_webhook_url.get_secret_value()
    if not url:
        return
    try:
        async with httpx.AsyncClient(timeout=10) as http:
            (await http.post(url, json={"text": text})).raise_for_status()
    except httpx.HTTPError:
        log.warning("slack notification failed", exc_info=True)
