"""Notification tasks for Bol UP (SMS, WhatsApp, etc.)."""

from celery import shared_task
from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def send_sms_notification(
    self,
    phone_number: str,
    message: str,
    provider: str = "twilio",
) -> Dict[str, Any]:
    """
    Send SMS notification.

    Args:
        phone_number: Recipient phone number
        message: Message text
        provider: SMS provider (twilio, exotel, msg91)

    Returns:
        Delivery status
    """
    try:
        logger.info(f"Sending SMS via {provider} to {phone_number}: {message[:50]}...")

        # TODO: Implement actual SMS sending
        # Would use Twilio, Exotel, or MSG91 API

        return {
            "status": "sent",
            "provider": provider,
            "phone_number": phone_number,
            "message_id": f"msg_{__import__('uuid').uuid4().hex[:12]}",
            "sent_at": __import__("datetime").datetime.utcnow().isoformat(),
        }

    except Exception as exc:
        logger.error(f"SMS sending failed: {exc}")
        raise self.retry(exc=exc)


@shared_task(bind=True, max_retries=3, default_retry_delay=30)
def send_whatsapp_notification(
    self,
    phone_number: str,
    message: str,
    template_name: Optional[str] = None,
    template_params: Optional[list] = None,
) -> Dict[str, Any]:
    """
    Send WhatsApp notification via Meta Cloud API or Twilio.

    Args:
        phone_number: Recipient WhatsApp number
        message: Message text (or template)
        template_name: WhatsApp template name (optional)
        template_params: Template parameters (optional)

    Returns:
        Delivery status
    """
    try:
        logger.info(f"Sending WhatsApp to {phone_number}")

        # TODO: Implement actual WhatsApp sending
        # Would use Meta Cloud API or Twilio WhatsApp API

        return {
            "status": "sent",
            "phone_number": phone_number,
            "message_id": f"wa_{__import__('uuid').uuid4().hex[:12]}",
            "sent_at": __import__("datetime").datetime.utcnow().isoformat(),
        }

    except Exception as exc:
        logger.error(f"WhatsApp sending failed: {exc}")
        raise self.retry(exc=exc)


@shared_task
def send_case_id_notification(
    case_id: str,
    phone_number: str,
    channel: str = "sms",
) -> Dict[str, Any]:
    """
    Send case ID notification after grievance filing.

    Args:
        case_id: Generated case ID
        phone_number: Recipient phone number
        channel: Notification channel (sms, whatsapp, both)

    Returns:
        Delivery status for each channel
    """
    logger.info(f"Sending case ID {case_id} to {phone_number} via {channel}")

    message = f"आपकी शिकायत दर्ज हो गई है। केस आईडी: {case_id}. इसे संभाल कर रखें।"

    results = {}

    if channel in ["sms", "both"]:
        sms_result = send_sms_notification.delay(phone_number, message)
        results["sms"] = sms_result.get()

    if channel in ["whatsapp", "both"]:
        wa_result = send_whatsapp_notification.delay(phone_number, message)
        results["whatsapp"] = wa_result.get()

    return {"case_id": case_id, "phone_number": phone_number, "results": results}


@shared_task
def send_handoff_notification(
    case_id: str,
    phone_number: str,
    reason: str,
    estimated_callback_time: str,
) -> Dict[str, Any]:
    """
    Send handoff notification when human callback is requested.

    Args:
        case_id: Case identifier
        phone_number: User phone number
        reason: Handoff reason
        estimated_callback_time: Estimated callback time

    Returns:
        Delivery status
    """
    logger.info(f"Sending handoff notification for case {case_id}")

    message = (
        f"हम आपकी सहायता के लिए एक मानव ऑपरेटर से कनेक्ट कर रहे हैं। "
        f"केस आईडी: {case_id}. "
        f"कारण: {reason}. "
        f"अनुमानित कॉलबैक समय: {estimated_callback_time}."
    )

    # Send via both SMS and WhatsApp for handoff
    sms_result = send_sms_notification.delay(phone_number, message)
    wa_result = send_whatsapp_notification.delay(phone_number, message)

    return {"case_id": case_id, "sms": sms_result.get(), "whatsapp": wa_result.get()}


@shared_task
def send_consent_confirmation(
    phone_number: str,
    channel: str,
) -> Dict[str, Any]:
    """
    Send consent confirmation at call start.

    Args:
        phone_number: User phone number
        channel: Channel (phone, whatsapp)

    Returns:
        Delivery status
    """
    logger.info(f"Sending consent confirmation to {phone_number} via {channel}")

    # Consent messages in different languages
    consent_messages = {
        "hindi": "यह कॉल AI द्वारा प्रोसेस की जा सकती है।",
        "bhojpuri": "ई कॉल AI से प्रोसेस हो सकेला।",
        "awadhi": "ई कॉल AI द्वारे प्रोसेस होई सकेला।",
    }

    # Default to Hindi
    message = consent_messages["hindi"]

    return send_sms_notification.delay(phone_number, message).get()
