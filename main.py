import os
import re

import telebot


API_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
if not API_TOKEN:
    raise RuntimeError("Set the TELEGRAM_BOT_TOKEN environment variable before starting the bot.")

bot = telebot.TeleBot(API_TOKEN)


def extract_diskwala_url(text):
    """Find and extract the first Diskwala URL from a message."""
    if not text:
        return None
    pattern = r"(https?://[^\s]*diskwala[^\s]*)"
    urls = re.findall(pattern, text, re.IGNORECASE)
    return urls[0] if urls else None


@bot.message_handler(commands=["start", "help"])
def send_welcome(message):
    welcome_text = (
        "🤖 **Diskwala Link Bot**\n\n"
        "Send me a Diskwala link and I’ll return the corresponding viewer link."
    )
    bot.reply_to(message, welcome_text, parse_mode="Markdown")


@bot.message_handler(func=lambda message: True)
def handle_message(message):
    url = extract_diskwala_url(message.text)

    if not url:
        bot.reply_to(message, "❌ Please send a valid Diskwala link.")
        return

    status_msg = bot.reply_to(
        message,
        "⏳ Processing link...",
        parse_mode="Markdown",
    )

    try:
        clean_url = url.strip()
        if "diskwala.com" in clean_url.lower():
            direct_viewer = re.sub(
                r"diskwala\.com", "diskwala.net", clean_url, flags=re.IGNORECASE
            )
        else:
            direct_viewer = clean_url

        response_text = (
            "✨ **Link ready** ✨\n\n"
            f"🔗 **Original link:** {clean_url}\n\n"
            f"🚀 **Viewer link:**\n{direct_viewer}"
        )
        bot.delete_message(message.chat.id, status_msg.message_id)
        bot.reply_to(
            message,
            response_text,
            parse_mode="Markdown",
            disable_web_page_preview=False,
        )
    except Exception:
        bot.edit_message_text(
            chat_id=message.chat.id,
            message_id=status_msg.message_id,
            text=f"⚠️ Could not process the link. Original link: {url}",
        )


if __name__ == "__main__":
    print("Bot is starting...")
    bot.infinity_polling()
