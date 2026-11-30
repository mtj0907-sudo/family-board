import logging
import os
import smtplib
from email.message import EmailMessage

from blogpub.config import Config

log = logging.getLogger(__name__)


def send_notification(subject: str, body: str, cfg: Config) -> None:
    """알림 실패가 발행 결과를 가리지 않도록 어떤 오류도 밖으로 던지지 않는다."""
    password = os.environ.get("BLOGPUB_SMTP_PASSWORD")
    if not password:
        log.error("BLOGPUB_SMTP_PASSWORD 가 없어 알림 메일을 보내지 못했습니다")
        return
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg.mail_from
    msg["To"] = cfg.mail_to
    msg.set_content(body)
    try:
        with smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=30) as smtp:
            smtp.login(cfg.mail_from, password)
            smtp.send_message(msg)
    except Exception as e:
        log.error("알림 메일 발송 실패: %s", e)
