from __future__ import annotations

import json

import httpx

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

MSG91_SEND_URL = "https://api.msg91.com/api/v5/flow/"


class SMSService:
    def __init__(self) -> None:
        self._api_key = settings.MSG91_API_KEY
        self._otp_template_id = getattr(settings, "MSG91_OTP_TEMPLATE_ID", "")

    async def send_otp(self, phone: str, otp: str) -> bool:
        if not self._api_key:
            logger.warning("sms_api_key_missing", phone=phone)
            return False

        # Normalize phone: ensure +91 prefix for Indian numbers
        normalized = phone.strip()
        if not normalized.startswith("+"):
            normalized = f"+91{normalized.lstrip('0')}"

        try:
            payload = {
                "template_id": self._otp_template_id,
                "short_url": "0",
                "realTimeResponse": "1",
                "recipients": [{"mobiles": normalized, "otp": otp}],
            }
            headers = {
                "authkey": self._api_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            }
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(MSG91_SEND_URL, json=payload, headers=headers)
                data = resp.json()

            if data.get("type") == "success":
                logger.info("sms_otp_sent", phone=normalized)
                return True
            else:
                logger.warning("sms_otp_failed", phone=normalized, response=data)
                return False
        except Exception as exc:
            logger.error("sms_send_error", phone=normalized, error=str(exc))
            return False

    async def send_onboarding_link(self, phone: str, student_name: str, link: str) -> bool:
        if not self._api_key:
            logger.warning("sms_api_key_missing", phone=phone)
            return False

        normalized = phone.strip()
        if not normalized.startswith("+"):
            normalized = f"+91{normalized.lstrip('0')}"

        message = (
            f"Hi {student_name}, your iDisha career guidance link is ready: {link} "
            f"Start your journey today! -iDisha Team"
        )

        try:
            payload = {
                "sender": "IDISHA",
                "route": "4",
                "country": "91",
                "sms": [{"message": message, "to": [normalized]}],
            }
            headers = {
                "authkey": self._api_key,
                "Content-Type": "application/json",
            }
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    "https://api.msg91.com/api/sendhttp.php",
                    json=payload,
                    headers=headers,
                )
            logger.info("sms_link_sent", phone=normalized)
            return resp.status_code == 200
        except Exception as exc:
            logger.error("sms_link_error", phone=normalized, error=str(exc))
            return False


sms_service = SMSService()
