import os
import re
import time
import threading
import telebot
import requests
from bs4 import BeautifulSoup
from flask import Flask

# 1. Setup a dummy web server to keep Render happy
app = Flask('')

@app.route('/')
def home():
    return "Stream Engine Online"

def run_web_server():
    port = int(os.environ.get("PORT", 10000))
    app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)

# 2. Setup your In-App Telegram Video Streamer
API_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
bot = telebot.TeleBot(API_TOKEN)

def extract_diskwala_id(text):
    """Extracts the unique video file ID from the sharing URL link."""
    match = re.search(r'diskwala\.com/(?:app/|video/)?([a-zA-Z0-9]+)', text, re.IGNORECASE)
    return match.group(1) if match else None

@bot.message_handler(commands=['start', 'help'])
def send_welcome(message):
    welcome_text = (
        "🎬 **Diskwala In-App Instant Player Active!**\n\n"
        "Send me any standard link (e.g., `https://diskwala.com...`). "
        "I will fetch the hidden stream source and play it right here inside Telegram!"
    )
    bot.reply_to(message, welcome_text, parse_mode='Markdown')

@bot.message_handler(func=lambda message: True)
def handle_message(message):
    file_id = extract_diskwala_id(message.text)
    
    if not file_id:
        bot.reply_to(message, "❌ Please send a valid Diskwala webpage link.")
        return

    status_msg = bot.reply_to(message, "⏳ **Extracting direct video source for in-app play...**", parse_mode='Markdown')
    
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 10; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
        }
        
        # Request the video page to look for the video source hidden inside the script tags
        target_url = f"https://diskwala.com{file_id}"
        response = requests.get(target_url, headers=headers, timeout=12)
        soup = BeautifulSoup(response.text, 'html.parser')
        
        video_url = None
        scripts = soup.find_all('script')
        for script in scripts:
            if script.string and any(k in script.string for k in ["file", "source", "video", "stream"]):
                matches = re.findall(r'(https?://[^\s"\']+\.(?:mp4|mkv|m3u8)[^\s"\']*)', script.string)
                if matches:
                    video_url = matches[0]
                    break

        if not video_url:
            source_tag = soup.find('source') or soup.find('video')
            if source_tag and source_tag.get('src'):
                video_url = source_tag.get('src')

        if video_url:
            bot.delete_message(message.chat.id, status_msg.message_id)
            
            # Send the video asset directly to Telegram's player using its stream URL
            bot.send_video(
                chat_id=message.chat.id, 
                video=video_url, 
                caption="🎬 **Your video is ready to watch!**",
                supports_streaming=True
            )
        else:
            # Fallback to direct download viewer alternative link if scraping fails
            direct_viewer = f"https://diskwala.net{file_id}"
            bot.delete_message(message.chat.id, status_msg.message_id)
            bot.reply_to(
                message,
                "⚠️ **Direct player endpoint is obfuscated by host.**\n\n"
                f"🔗 **Alternative Direct link:**\n{direct_viewer}"
            )

    except Exception as e:
        bot.delete_message(message.chat.id, status_msg.message_id)
        bot.reply_to(message, "❌ **Connection timed out.** Failed to contact the file server.")

if __name__ == '__main__':
    # Start the web app server first so Render catches the tracking port immediately
    threading.Thread(target=run_web_server, daemon=True).start()
    
    # Run polling inside an infinite recovery block to bypass temporary connection resets
    while True:
        try:
            bot.delete_webhook(drop_pending_updates=True)
            # FIXED: Removed the unsupported skip_pending_updates parameter
            bot.infinity_polling()
        except Exception:
            time.sleep(5)
            
