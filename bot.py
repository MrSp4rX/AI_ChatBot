import logging
import json
import os
from datetime import datetime
from telegram import Update
from telegram.constants import ParseMode
from telegram.helpers import escape_markdown
from telegram.ext import (
    ApplicationBuilder, ContextTypes,
    CommandHandler, MessageHandler, filters
)
import telegram.error
import google.generativeai as genai

# --- Gemini Setup ---
genai.configure(api_key="AIzaSyCwdXejnJUBW0tEBPSN56aFGyr6DeDCW7M")
model = genai.GenerativeModel("gemini-2.5-flash")

# --- Bot Configuration ---
TELEGRAM_BOT_TOKEN = "8080294721:AAH6nG8frNMFcTwKkdHkRXGHbwuaobrz8eA"
ADMIN_ID = int(os.getenv("ADMIN_ID", "7879117281"))
CONVERSATION_FILE = "conversations.json"

# --- Logging ---
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

# --- Memory Persistence ---
def load_conversations():
    if os.path.exists(CONVERSATION_FILE):
        with open(CONVERSATION_FILE, "r") as f:
            return json.load(f)
    return {}

def save_conversations(data):
    with open(CONVERSATION_FILE, "w") as f:
        json.dump(data, f, indent=2)

user_conversations = load_conversations()

# --- Command Handlers ---
async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "*Welcome!*\nI'm your AI assistant.\nSend any message to chat with me!\n\nUse /reset to clear memory.",
        parse_mode=ParseMode.MARKDOWN
    )

async def reset_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    user_conversations[user_id] = []
    save_conversations(user_conversations)
    await update.message.reply_text("*Memory cleared!*", parse_mode=ParseMode.MARKDOWN)

async def users_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        logging.warning(f"Unauthorized access to /users by {update.effective_user.id}")
        return await update.message.reply_text("Unauthorized.")
    await update.message.reply_text(
        f"*Total users with history:* {len(user_conversations)}",
        parse_mode=ParseMode.MARKDOWN
    )

async def clearall_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        logging.warning(f"Unauthorized access to /clearall by {update.effective_user.id}")
        return await update.message.reply_text("Unauthorized.")
    user_conversations.clear()
    save_conversations(user_conversations)
    await update.message.reply_text("*All user memory cleared!*", parse_mode=ParseMode.MARKDOWN)

async def broadcast_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        logging.warning(f"Unauthorized broadcast attempt by {update.effective_user.id}")
        return await update.message.reply_text("Unauthorized.")
    message = " ".join(context.args)
    if not message:
        return await update.message.reply_text("Usage: /broadcast <your message>")
    count = 0
    for user_id in user_conversations.keys():
        try:
            await context.bot.send_message(
                chat_id=int(user_id),
                text=f"Broadcast:\n{message}",
                parse_mode=ParseMode.MARKDOWN_V2
            )
            count += 1
        except Exception as e:
            logging.warning(f"Broadcast failed for {user_id}: {e}")
    await update.message.reply_text(f"Broadcast sent to {count} user(s).")

async def history_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    if update.effective_user.id != ADMIN_ID:
        return await update.message.reply_text("Unauthorized.")
    target_id = context.args[0] if context.args else user_id
    history = user_conversations.get(target_id)
    if not history:
        return await update.message.reply_text("No history for that user.")
    formatted = [
        f"*{msg['role'].capitalize()}* ({msg.get('time', 'N/A')}): `{msg['content']}`"
        for msg in history[-10:]
    ]
    await update.message.reply_text(
        f"History for {target_id}:\n" + "\n\n".join(formatted),
        parse_mode=ParseMode.MARKDOWN
    )

# --- Message Handler ---
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    text = update.message.text
    timestamp = datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')

    history = user_conversations.get(user_id, [])
    history.append({"role": "user", "content": text, "time": timestamp})
    history = history[-10:]

    thinking_msg = await update.message.reply_text("*Thinking...*", parse_mode=ParseMode.MARKDOWN)

    try:
        prompt = "\n".join([f"{msg['role'].capitalize()}: {msg['content']}" for msg in history])
        response = model.generate_content(prompt)
        reply = response.text.strip()

        history.append({"role": "assistant", "content": reply, "time": timestamp})
        history = history[-10:]

        await context.bot.delete_message(chat_id=thinking_msg.chat_id, message_id=thinking_msg.message_id)

        try:
            await update.message.reply_text(reply)
        except telegram.error.BadRequest as e:
            logging.warning(f"Markdown format failed: {e}. Fallback to plain text.")
            await update.message.reply_text(reply)

    except Exception as e:
        logging.error(f"Gemini API Error: {e}")
        await context.bot.edit_message_text(
            chat_id=thinking_msg.chat_id,
            message_id=thinking_msg.message_id,
            text="Error processing your request.",
            parse_mode=ParseMode.MARKDOWN
        )

    user_conversations[user_id] = history
    save_conversations(user_conversations)

# --- Bot Main Entry ---
def main():
    app = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("reset", reset_command))
    app.add_handler(CommandHandler("users", users_command))
    app.add_handler(CommandHandler("clearall", clearall_command))
    app.add_handler(CommandHandler("broadcast", broadcast_command))
    app.add_handler(CommandHandler("history", history_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    print("AI bot with Gemini & admin tools is running...")
    app.run_polling()

if __name__ == '__main__':
    main()
