"""The SMTP sender against a tiny real SMTP server on this machine: what Gmail would receive."""

import asyncio
import base64

from app.adapters.email import SmtpEmailSender


async def serve(received: list[dict]):
    """Just enough SMTP: greets, offers AUTH, takes one message."""

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        msg: dict = {"auth": None, "from": None, "to": [], "data": ""}

        def say(line: str) -> None:
            writer.write((line + "\r\n").encode())

        say("220 test ESMTP")
        while True:
            line = (await reader.readline()).decode().rstrip("\r\n")
            cmd = line.upper()
            if cmd.startswith("EHLO") or cmd.startswith("HELO"):
                say("250-test")
                say("250 AUTH PLAIN LOGIN")
            elif cmd.startswith("AUTH PLAIN"):
                msg["auth"] = base64.b64decode(line.split()[2]).split(b"\0")[1:]
                say("235 ok")
            elif cmd.startswith("MAIL FROM"):
                msg["from"] = line
                say("250 ok")
            elif cmd.startswith("RCPT TO"):
                msg["to"].append(line)
                say("250 ok")
            elif cmd == "DATA":
                say("354 go")
                body = b""
                while not body.endswith(b"\r\n.\r\n"):
                    body += await reader.read(1024)
                msg["data"] = body.decode()
                say("250 queued")
            elif cmd == "QUIT":
                say("221 bye")
                await writer.drain()
                break
            else:
                say("250 ok")
            await writer.drain()
        received.append(msg)
        writer.close()

    return await asyncio.start_server(handle, "127.0.0.1", 0)


async def test_a_message_arrives_with_login_sender_date_and_message_id():
    received: list[dict] = []
    server = await serve(received)
    port = server.sockets[0].getsockname()[1]
    sender = SmtpEmailSender(
        "127.0.0.1", port, "me@gmail.com", "app password", False, "Project Party <me@gmail.com>"
    )
    await sender.send("friend@example.com", "Confirm your email", "Hello", "<p>Hello</p>")
    server.close()
    (msg,) = received
    assert msg["auth"] == [b"me@gmail.com", b"app password"]  # it logged in with the settings
    assert "me@gmail.com" in msg["from"] and "friend@example.com" in msg["to"][0]
    data = msg["data"]
    assert "Subject: Confirm your email" in data
    assert "\r\nDate: " in data and "\r\nMessage-ID: <" in data and "@gmail.com>" in data
    assert "From: Project Party <me@gmail.com>" in data
    assert "text/html" in data  # the nice version rides along with the plain one


async def test_port_465_uses_the_encrypted_from_the_start_connection(monkeypatch):
    from app.adapters import email as email_adapter

    seen: dict = {}

    class FakeSSL:
        def __init__(self, host, port, timeout=None, context=None):
            seen["ssl"] = (host, port, context is not None)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def login(self, user, password):
            seen["login"] = (user, password)

        def send_message(self, message):
            seen["sent"] = message["To"]

    monkeypatch.setattr(email_adapter.smtplib, "SMTP_SSL", FakeSSL)
    sender = SmtpEmailSender("smtp.gmail.com", 465, "me@gmail.com", "pw", True, "me@gmail.com")
    await sender.send("a@example.com", "Hi", "Hello")
    assert seen == {
        "ssl": ("smtp.gmail.com", 465, True),
        "login": ("me@gmail.com", "pw"),
        "sent": "a@example.com",
    }
