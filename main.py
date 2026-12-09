import os
import re
import uuid
import threading
import tempfile
import telebot
import yt_dlp

from flask import Flask

# ==================================
# CONFIGURATION
# ==================================

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

if not TOKEN:
    raise ValueError("TELEGRAM_BOT_TOKEN is missing!")

bot = telebot.TeleBot(TOKEN)
app = Flask(__name__)

MAX_FILE_SIZE = 49 * 1024 * 1024  # 49 MB


# ==================================
# FLASK SERVER FOR RENDER
# ==================================

@app.route("/")
def home():
    return "Video Downloader Bot is Running!"


@app.route("/health")
def health():
    return "OK", 200


# ==================================
# URL EXTRACTION
# ==================================

def extract_url(message):

    urls = re.findall(
        r'https?://[^\s<>]+',
        message
    )

    if urls:
        return urls[0].rstrip(".,);]")

    return None


# ==================================
# VIDEO DOWNLOADER
# ==================================

def download_video(url, folder):

    filename = os.path.join(folder, "video.%(ext)s")

    options = {
        "format": "best[filesize<=49000000]/best",
        "outtmpl": filename,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "max_filesize": MAX_FILE_SIZE,
        "socket_timeout": 30,
        "retries": 2,
        "fragment_retries": 2,
    }

    with yt_dlp.YoutubeDL(options) as ydl:

        info = ydl.extract_info(
            url,
            download=True
        )

        downloaded_file = ydl.prepare_filename(info)

        if not os.path.exists(downloaded_file):
            files = [
                os.path.join(folder, f)
                for f in os.listdir(folder)
            ]

            if not files:
                raise Exception("Downloaded file not found")

            downloaded_file = files[0]

        return downloaded_file


# ==================================
# TELEGRAM START
# ==================================

@bot.message_handler(commands=["start"])
def start(message):

    bot.reply_to(
        message,
        "👋 Welcome to Video Downloader Bot!\n\n"
        "🔗 Send me a supported video link.\n\n"
        "I will try to download the video "
        "and send it directly here."
    )


# ==================================
# VIDEO PROCESSING
# ==================================

@bot.message_handler(
    func=lambda message: bool(
        message.text and "http" in message.text
    )
)
def process_video(message):

    url = extract_url(message.text)

    if not url:
        bot.reply_to(message, "❌ Invalid URL.")
        return

    status = bot.reply_to(
        message,
        "⏳ Processing your video...\n"
        "Please wait."
    )

    try:

        with tempfile.TemporaryDirectory() as folder:

            # Download video
            bot.edit_message_text(
                "⬇️ Downloading video...",
                message.chat.id,
                status.message_id
            )

            video_path = download_video(
                url,
                folder
            )

            # Check file size
            file_size = os.path.getsize(video_path)

            if file_size > MAX_FILE_SIZE:
                raise Exception(
                    "Video exceeds Telegram upload limit."
                )

            # Send video to Telegram
            bot.edit_message_text(
                "📤 Uploading video to Telegram...",
                message.chat.id,
                status.message_id
            )

            with open(video_path, "rb") as video:

                try:
                    bot.send_video(
                        message.chat.id,
                        video,
                        caption="✅ Video downloaded successfully!",
                        timeout=180
                    )

                except Exception:
                    video.seek(0)

                    bot.send_document(
                        message.chat.id,
                        video,
                        caption="✅ Video downloaded successfully!",
                        timeout=180
                    )

        bot.delete_message(
            message.chat.id,
            status.message_id
        )

    except Exception as e:

        print("DOWNLOAD ERROR:", str(e))

        bot.edit_message_text(
            "⚠️ Unable to download this video.\n\n"
            "Possible reasons:\n"
            "• Website not supported.\n"
            "• Video requires login.\n"
            "• Video is too large.\n"
            "• Download is restricted by the website.\n\n"
            "🔗 Original link:\n" + url,
            message.chat.id,
            status.message_id,
            disable_web_page_preview=True
        )


# ==================================
# UNKNOWN MESSAGES
# ==================================

@bot.message_handler(func=lambda message: True)
def unknown(message):

    bot.reply_to(
        message,
        "🔗 Please send a valid video URL."
    )


# ==================================
# RUN BOT
# ==================================

def run_bot():

    bot.infinity_polling(
        skip_pending=True,
        timeout=30,
        long_polling_timeout=30
    )


if __name__ == "__main__":

    threading.Thread(
        target=run_bot,
        daemon=True
    ).start()

    port = int(os.environ.get("PORT", 10000))

    app.run(
        host="0.0.0.0",
        port=port
    )
