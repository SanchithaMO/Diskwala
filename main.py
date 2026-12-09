import os
import re
import time
import threading
import logging

import telebot
import requests

from bs4 import BeautifulSoup
from flask import Flask
from urllib.parse import quote, urljoin

# ---------------------------------------
# 1. Logging Configuration
# ---------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

logger = logging.getLogger(__name__)

# ---------------------------------------
# 2. Render Web Server
# ---------------------------------------

app = Flask(__name__)


@app.route("/")
def home():
    return "Diskwala Stream Engine Online!", 200


def run_web_server():
    port = int(os.environ.get("PORT", 10000))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False,
        use_reloader=False
    )


# ---------------------------------------
# 3. Telegram Bot Configuration
# ---------------------------------------

API_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

if not API_TOKEN:
    raise RuntimeError("TELEGRAM_BOT_TOKEN is missing!")

bot = telebot.TeleBot(API_TOKEN)

session = requests.Session()

session.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
    )
})


# ---------------------------------------
# 4. Extract Diskwala Video ID
# ---------------------------------------

def extract_diskwala_id(text):

    if not text:
        return None

    match = re.search(
        r'(?:https?://)?(?:www\.)?diskwala\.com/'
        r'(?:app/|video/)?([a-zA-Z0-9_-]+)',
        text,
        re.IGNORECASE
    )

    return match.group(1) if match else None


# ---------------------------------------
# 5. Generate Correct URLs
# ---------------------------------------

def generate_urls(file_id):

    original_url = f"https://diskwala.com/video/{file_id}"

    alternative_url = f"https://diskwala.net/{file_id}"

    return original_url, alternative_url


# ---------------------------------------
# 6. Extract Video URL
# ---------------------------------------

def extract_video_url(html_content, page_url):

    soup = BeautifulSoup(html_content, "html.parser")

    # Check video and source tags
    for tag in soup.find_all(["video", "source"]):

        video_url = tag.get("src")

        if video_url:
            return urljoin(page_url, video_url)

    # Check Open Graph metadata
    og_video = soup.find(
        "meta",
        property="og:video"
    )

    if og_video and og_video.get("content"):
        return urljoin(page_url, og_video["content"])

    # Check scripts for public media URLs
    for script in soup.find_all("script"):

        script_content = script.string or script.get_text()

        matches = re.findall(
            r'https?://[^\s"\'<>]+?\.(?:mp4|m3u8)(?:\?[^\s"\'<>]*)?',
            script_content,
            re.IGNORECASE
        )

        if matches:
            return matches[0]

    return None


# ---------------------------------------
# 7. Fetch Video Page
# ---------------------------------------

def fetch_video_page(target_url):

    proxy_gateway = (
        "https://api.allorigins.win/raw?url="
        + quote(target_url, safe="")
    )

    response = session.get(
        proxy_gateway,
        timeout=20
    )

    response.raise_for_status()

    return response.text


# ---------------------------------------
# 8. Welcome Command
# ---------------------------------------

@bot.message_handler(commands=["start", "help"])
def send_welcome(message):

    welcome_text = (
        "🎬 <b>Diskwala Video Bot</b>\n\n"
        "Send a valid Diskwala sharing link.\n\n"
        "I will check whether the page contains "
        "a publicly accessible video link."
    )

    bot.reply_to(
        message,
        welcome_text,
        parse_mode="HTML"
    )


# ---------------------------------------
# 9. Main Message Handler
# ---------------------------------------

@bot.message_handler(
    content_types=["text"]
)
def handle_message(message):

    file_id = extract_diskwala_id(message.text)

    if not file_id:

        bot.reply_to(
            message,
            "❌ Please send a valid Diskwala sharing link."
        )

        return

    status_msg = bot.reply_to(
        message,
        "⏳ <b>Checking your video link...</b>",
        parse_mode="HTML"
    )

    original_url, alternative_url = generate_urls(file_id)

    try:

        html_content = fetch_video_page(original_url)

        video_url = extract_video_url(
            html_content,
            original_url
        )

        if video_url:

            bot.delete_message(
                message.chat.id,
                status_msg.message_id
            )

            bot.send_message(
                message.chat.id,
                "✅ <b>Public video source found!</b>\n\n"
                f'<a href="{video_url}">▶️ Open video</a>',
                parse_mode="HTML",
                disable_web_page_preview=False
            )

            return

        # No publicly accessible video source found
        bot.delete_message(
            message.chat.id,
            status_msg.message_id
        )

        bot.send_message(
            message.chat.id,
            "⚠️ <b>Direct video source was not found.</b>\n\n"
            "The website may require authentication "
            "or use a protected video player.\n\n"
            f'🔗 <a href="{original_url}">Open original page</a>\n\n'
            f'🔗 <a href="{alternative_url}">Alternative link</a>',
            parse_mode="HTML"
        )

    except requests.exceptions.Timeout:

        logger.warning("Diskwala request timed out.")

        bot.delete_message(
            message.chat.id,
            status_msg.message_id
        )

        bot.send_message(
            message.chat.id,
            "⏰ <b>Connection timed out.</b>\n\n"
            f'🔗 <a href="{original_url}">Open original page</a>\n\n'
            f'🔗 <a href="{alternative_url}">Alternative link</a>',
            parse_mode="HTML"
        )

    except requests.exceptions.RequestException as error:

        logger.error("Request error: %s", error)

        bot.delete_message(
            message.chat.id,
            status_msg.message_id
        )

        bot.send_message(
            message.chat.id,
            "⚠️ <b>Unable to connect to the video website.</b>\n\n"
            f'🔗 <a href="{original_url}">Open original page</a>\n\n'
            f'🔗 <a href="{alternative_url}">Alternative link</a>',
            parse_mode="HTML"
        )

    except Exception:

        logger.exception("Unexpected bot error.")

        try:
            bot.delete_message(
                message.chat.id,
                status_msg.message_id
            )
        except Exception:
            pass

        bot.send_message(
            message.chat.id,
            "❌ An unexpected error occurred. Please try again."
        )


# ---------------------------------------
# 10. Start Application
# ---------------------------------------

if __name__ == "__main__":

    threading.Thread(
        target=run_web_server,
        daemon=True
    ).start()

    logger.info("Diskwala Telegram Bot started.")

    while True:

        try:

            bot.delete_webhook(
                drop_pending_updates=True
            )

            bot.infinity_polling(
                timeout=30,
                long_polling_timeout=30
            )

        except Exception:

            logger.exception(
                "Telegram polling failed. Restarting..."
            )

            time.sleep(5)
