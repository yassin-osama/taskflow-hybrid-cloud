import smtplib
from email.message import EmailMessage

from flask import current_app


def send_password_reset_email(to_email: str, full_name: str, reset_url: str) -> None:
    """
    Deliver a password reset email.
    - Production strictly enforces MAIL_BACKEND='smtp' at startup (never logs reset links).
    - Development/Testing may use MAIL_BACKEND='console' for local testing.
    """
    backend = current_app.config.get("MAIL_BACKEND", "smtp")

    if backend == "console":
        if current_app.config.get("ENV_NAME") == "production":
            raise RuntimeError("Console mail backend is forbidden in production.")
        current_app.logger.info(
            "[DEV MAIL] Password reset link generated for %s: %s",
            to_email,
            reset_url,
        )
        return

    msg = EmailMessage()
    msg["Subject"] = "TaskFlow — Reset Your Password"
    msg["From"] = current_app.config["MAIL_FROM"]
    msg["To"] = to_email
    msg.set_content(
        f"Hi {full_name},\n\n"
        f"We received a request to reset your TaskFlow password.\n"
        f"Use the link below within 30 minutes:\n\n"
        f"{reset_url}\n\n"
        f"If you did not request this, you can safely ignore this email.\n"
    )

    host = current_app.config["SMTP_HOST"]
    port = current_app.config["SMTP_PORT"]
    user = current_app.config.get("SMTP_USER")
    password = current_app.config.get("SMTP_PASSWORD")
    use_tls = current_app.config.get("SMTP_USE_TLS", True)

    with smtplib.SMTP(host, port, timeout=10) as smtp:
        if use_tls:
            smtp.starttls()
        if user and password:
            smtp.login(user, password)
        smtp.send_message(msg)
