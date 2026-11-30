import smtplib
from pathlib import Path

from blogpub import notify
from blogpub.config import Config
from blogpub.notify import send_notification


def cfg():
    return Config(
        mode="draft", drive_dir=Path("d"), state_dir=Path("s"), profile_dir=Path("p"),
        out_dir=Path("o"), blog_id="x", forbidden_terms=[], mail_to="to@example.com",
        mail_from="from@example.com", smtp_host="smtp.example.com", smtp_port=465,
    )


class FakeSMTP:
    sent = []
    fail = False

    def __init__(self, host, port, *a, **k):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def login(self, user, password):
        self.login_args = (user, password)

    def send_message(self, msg):
        if FakeSMTP.fail:
            raise smtplib.SMTPException("boom")
        FakeSMTP.sent.append(msg)


def setup_function(_):
    FakeSMTP.sent = []
    FakeSMTP.fail = False


def test_send_builds_message_with_subject_and_body(monkeypatch):
    monkeypatch.setattr(notify.smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.setenv("BLOGPUB_SMTP_PASSWORD", "pw")
    send_notification("[블로그 자동 발행] 결과", "임시저장 완료", cfg())
    msg = FakeSMTP.sent[0]
    assert msg["To"] == "to@example.com"
    assert msg["From"] == "from@example.com"
    assert msg["Subject"] == "[블로그 자동 발행] 결과"
    assert "임시저장 완료" in msg.get_content()


def test_send_swallows_smtp_errors(monkeypatch):
    monkeypatch.setattr(notify.smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.setenv("BLOGPUB_SMTP_PASSWORD", "pw")
    FakeSMTP.fail = True
    send_notification("s", "b", cfg())  # 예외 없이 반환


def test_send_missing_password_does_not_raise(monkeypatch):
    monkeypatch.setattr(notify.smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.delenv("BLOGPUB_SMTP_PASSWORD", raising=False)
    send_notification("s", "b", cfg())
    assert FakeSMTP.sent == []
