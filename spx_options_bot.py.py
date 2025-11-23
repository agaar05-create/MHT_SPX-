@"
# روبوت تيليجرام لتتبع خيارات S&P 500

import logging
from datetime import datetime
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
import yfinance as yf

# الإعدادات
TELEGRAM_BOT_TOKEN = "8423401100:AAEEMccd2bHiFySE6NyBLLH9UHicD65Dsek"
CHANNEL_ID = "@MHTSPX"

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

current_signal = {'type': None, 'strike': None, 'entry_price': None, 'current_price': None, 'last_update': None}

def get_spx_price():
    try:
        spx = yf.Ticker("^GSPC")
        data = spx.history(period="1d", interval="1m")
        if not data.empty:
            return round(data['Close'].iloc[-1], 2)
        return None
    except Exception as e:
        logger.error(f"خطأ في جلب سعر SPX: {e}")
        return None

def calculate_strike(current_price, signal_type, increment=10):
    if signal_type.lower() == 'call':
        strike = ((current_price // increment) + 1) * increment
    else:
        strike = (current_price // increment) * increment
    return int(strike)

def should_update_strike(current_strike, new_price, signal_type, threshold=10):
    if signal_type.lower() == 'call':
        return new_price >= (current_strike + threshold)
    else:
        return new_price <= (current_strike - threshold)

def format_signal_message(signal_type, strike, current_price, entry_price=None, is_update=False):
    emoji = "📈" if signal_type.lower() == 'call' else "📉"
    title = "🔄 تحديث Strike!" if is_update else f"{emoji} إشارة جديدة"
    message = f"\n{title}\n{'═' * 30}\n\n📊 النوع: {signal_type.upper()}\n🎯 Strike: ${strike:,.0f}\n💰 السعر الحالي: ${current_price:,.2f}\n"
    if entry_price and entry_price != current_price:
        change = current_price - entry_price
        change_percent = (change / entry_price) * 100
        change_emoji = "🟢" if change > 0 else "🔴"
        message += f"📍 سعر الدخول: ${entry_price:,.2f}\n{change_emoji} التغير: ${change:,.2f} ({change_percent:+.2f}%)\n"
    message += f"\n🕐 الوقت: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n{'═' * 30}"
    return message

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    welcome = "🤖 مرحباً بك في روبوت S&P 500 Options Tracker\n\n📋 الأوامر:\n/start - الترحيب\n/status - حالة الإشارة\n/price - السعر الحالي\n/stop - إيقاف المراقبة\n\n💡 أرسل 'call' أو 'put' للبدء"
    await update.message.reply_text(welcome)

async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if current_signal['type'] is None:
        await update.message.reply_text("❌ لا توجد إشارة نشطة")
        return
    message = format_signal_message(current_signal['type'], current_signal['strike'], current_signal['current_price'], current_signal['entry_price'])
    await update.message.reply_text(message)

async def price_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    price = get_spx_price()
    if price:
        await update.message.reply_text(f"📈 سعر S&P 500: ${price:,.2f}")
    else:
        await update.message.reply_text("❌ فشل الحصول على السعر")

async def stop_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    current_signal['type'] = None
    jobs = context.job_queue.get_jobs_by_name('price_monitor')
    for job in jobs:
        job.schedule_removal()
    context.bot_data['monitoring'] = False
    await update.message.reply_text("⏹️ تم إيقاف المراقبة")

async def handle_signal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message_text = update.message.text.lower().strip()
    if 'call' in message_text:
        signal_type = 'call'
    elif 'put' in message_text:
        signal_type = 'put'
    else:
        return
    current_price = get_spx_price()
    if not current_price:
        await update.message.reply_text("❌ فشل الحصول على السعر")
        return
    strike = calculate_strike(current_price, signal_type)
    current_signal['type'] = signal_type
    current_signal['strike'] = strike
    current_signal['entry_price'] = current_price
    current_signal['current_price'] = current_price
    current_signal['last_update'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    message = format_signal_message(signal_type, strike, current_price, current_price)
    await update.message.reply_text(message)
    if 'monitoring' not in context.bot_data or not context.bot_data['monitoring']:
        context.bot_data['monitoring'] = True
        context.job_queue.run_repeating(monitor_price, interval=60, first=10, name='price_monitor')
        await update.message.reply_text("✅ بدأت المراقبة")

async def monitor_price(context: ContextTypes.DEFAULT_TYPE):
    if current_signal['type'] is None:
        return
    new_price = get_spx_price()
    if not new_price:
        return
    current_signal['current_price'] = new_price
    if should_update_strike(current_signal['strike'], new_price, current_signal['type']):
        new_strike = calculate_strike(new_price, current_signal['type'])
        current_signal['strike'] = new_strike
        current_signal['last_update'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        message = format_signal_message(current_signal['type'], new_strike, new_price, current_signal['entry_price'], is_update=True)
        try:
            await context.bot.send_message(chat_id=CHANNEL_ID, text=message)
        except Exception as e:
            logger.error(f"خطأ: {e}")

def main():
    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("status", status_command))
    application.add_handler(CommandHandler("price", price_command))
    application.add_handler(CommandHandler("stop", stop_command))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_signal))
    logger.info("🚀 الروبوت يعمل الآن...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == '__main__':
    main()
"@ | Out-File -FilePath spx_options_bot.py -Encoding UTF8