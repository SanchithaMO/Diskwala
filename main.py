import os
import re
import threading
from urllib.parse import urlparse

from flask import Flask
import telebot


API_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
if not API_TOKEN:
    raise RuntimeError("Set the TELEGRAM_BOT_TOKEN environment variable before starting the bot.")

bot = telebot.TeleBot(API_TOKEN)
app = Flask(__name__)


@app.get("/")
def health_check():
    return "Diskwala bot is running", 200


def run_web_server():
    port = int(os.getenv("PORT", "10000"))
    app.run(host="0.0.0.0", port=port, use_reloader=False)


URL_PATTERN = re.compile(r"https?://[^\s<>]+", re.IGNORECASE)
TRAILING_PUNCTUATION = ".,!?;:)]}>'\""


def extract_direct_mp4_url(text):
    """Return a user-provided direct MP4 URL; do not scrape or bypass web players."""
    if not text:
        return None

    for match in URL_PATTERN.findall(text):
        url = match.rstrip(TRAILING_PUNCTUATION)
        parsed = urlparse(url)
        if (
            parsed.scheme in ("http", "https")
            and parsed.hostname
            and parsed.path.lower().endswith(".mp4")
        ):
            return url
    return None


@bot.message_handler(commands=["start", "help"])
def send_welcome(message):
    bot.reply_to(
        message,
        "Send a direct, publicly accessible MP4 URL that you have permission to share. "
        "I can pass that URL to Telegram for playback, but I can’t extract streams "
        "from protected pages or bypass a site's embedding restrictions.",
    )


@bot.message_handler(func=lambda message: True, content_types=["text"])
def handle_message(message):
    video_url = extract_direct_mp4_url(message.text)
    if not video_url:
        bot.reply_to(
            message,
            "Please send a direct MP4 file URL (ending in .mp4), not a webpage/player link.",
        )
        return

    status_msg = bot.reply_to(message, "⏳ Sending the video to Telegram...")
    try:
        bot.send_video(
            chat_id=message.chat.id,
            video=video_url,
            caption="Video sent for in-chat playback.",
            supports_streaming=True,
        )
        bot.delete_message(message.chat.id, status_msg.message_id)
    except Exception:
        bot.edit_message_text(
            chat_id=message.chat.id,
            message_id=status_msg.message_id,
            text=(
                "❌ Telegram couldn’t retrieve that MP4. Check that the direct URL is "
                "publicly accessible, uses HTTPS, and that you have permission to share it."
            ),
        )


if __name__ == "__main__":
    # Clear any webhook so long polling can take over. This also discards queued updates.
    try:
        print("Removing webhook and clearing pending updates...")
        bot.delete_webhook(drop_pending_updates=True)
    except Exception as exc:
        print(f"Webhook reset note: {exc}")

    threading.Thread(target=run_web_server, daemon=True).start()
    print("Web server and Telegram bot launched successfully...")
    bot.infinity_polling()
