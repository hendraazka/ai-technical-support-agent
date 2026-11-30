import os
import asyncio
import logging
import re


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpx2").setLevel(logging.WARNING)

from html import escape
from app.security.masking import mask_sensitive_data
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
    TypeHandler,
    ApplicationHandlerStop,
    CallbackQueryHandler,
)

from app.agent import ask_agent
from app.tools import format_system_status, get_docker_status

from app.memory import (
    initialize_database,
    get_history,
    save_turn,
    clear_history,
    create_approval,
    get_approval,
    decide_approval,
    get_approval_history,
    get_approval_events,
)

load_dotenv()

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

if not TOKEN:
    raise RuntimeError("TELEGRAM_BOT_TOKEN belum dikonfigurasi")

async def authorize_update(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    user = update.effective_user
    message = update.effective_message

    if not user or not message:
        return

    # Izinkan command /id untuk mengambil Telegram User ID
    if message.text and message.text.split()[0].split("@")[0] == "/id":
        return

    allowed_ids = {
        int(value.strip())
        for value in os.getenv("TELEGRAM_ALLOWED_USER_IDS", "").split(",")
        if value.strip().isdigit()
    }

    if user.id not in allowed_ids:
        await message.reply_text("Akses ditolak. User ID Anda belum diizinkan.")
        raise ApplicationHandlerStop

async def id_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    user_id = update.effective_user.id
    await update.message.reply_text(
        f"Telegram User ID: {user_id}"
    )

# Memory sementara per chat
# chat_histories: dict[int, list[dict[str, str]]] = {}


async def post_init(application: Application):
    commands = [
        ("start", "Mulai AI Agent"),
        ("help", "Bantuan penggunaan"),
        ("clear", "Hapus riwayat percakapan"),
        ("status", "Lihat kondisi server WSL2"),
        ("docker", "Lihat status Docker containers"),
        ("request_approval", "Ajukan permintaan approval"),
        ("approval_history", "Lihat riwayat approval"),
        ("approval_audit", "Lihat detail audit approval"),
    ]

    await application.bot.set_my_commands(commands)

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "AI Technical Support Agent\n\n"
        "/start - Mulai bot\n"
        "/help - Bantuan\n"
        "/clear - Hapus riwayat percakapan\n"
        "/approval_history - Lihat riwayat approval\n"
        "/approval_audit <id> - Lihat detail audit approval\n"
    )


async def clear_command(update, context):
    clear_history(update.effective_chat.id)
    await update.message.reply_text(
        "Riwayat percakapan berhasil dibersihkan."
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Halo! Saya AI Technical Support Agent.\n"
        "Silakan kirim pertanyaan teknis kamu."
    )


async def handle_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    chat_id = update.effective_chat.id
    user_message = update.message.text or ""

    # 1. Masking pesan sebelum diproses atau dicatat
    safe_message = mask_sensitive_data(user_message)

    logger.info("Pesan diterima. Memulai analisis incident.")

    try:
        await update.message.chat.send_action("typing")

        # 2. Ambil conversation history dari SQLite
        history = await asyncio.to_thread(
            get_history,
            chat_id,
            10,
        )

        # 3. Pastikan history lama juga sudah dimasking
        safe_history = [
            {
                "role": item["role"],
                "content": mask_sensitive_data(item["content"]),
            }
            for item in history
        ]

        logger.info("Memanggil LangGraph Agent + RAG...")

        # 4. Kirim hanya data yang sudah dimasking ke agent
        answer = await asyncio.to_thread(
            ask_agent,
            safe_message,
            safe_history,
        )

        # 5. Masking kembali jawaban untuk mencegah secret tersimpan
        safe_answer = mask_sensitive_data(answer)

        logger.info(
            "Analisis selesai. Panjang jawaban: %d karakter",
            len(safe_answer),
        )

        # 6. Simpan percakapan yang sudah dimasking ke SQLite
        await asyncio.to_thread(
            save_turn,
            chat_id,
            safe_message,
            safe_answer,
        )

        # 7. Kirim hasil ke Telegram
        logger.info("Mengirim jawaban ke Telegram...")

        await update.message.reply_text(
            clean_response(safe_answer)
        )

        logger.info("Jawaban berhasil dikirim ke Telegram.")

    except Exception:
        logger.error(
            "Gagal memproses pesan Telegram.",
            exc_info=False,
    )

        await update.message.reply_text(
            "Agent gagal memproses permintaan. "
            "Silakan periksa konfigurasi aplikasi."
    )


async def request_approval(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    if not context.args:
        await update.message.reply_text(
            "Gunakan format:\n"
            "/request_approval <deskripsi tindakan>"
        )
        return

    action = mask_sensitive_data(" ".join(context.args))

    approval_id = await asyncio.to_thread(
        create_approval,
        update.effective_chat.id,
        update.effective_user.id,
        action,
    )

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✅ Approve",
                callback_data=f"approval:approve:{approval_id}",
            ),
            InlineKeyboardButton(
                "❌ Reject",
                callback_data=f"approval:reject:{approval_id}",
            ),
        ]
    ])

    message = (
        f"<b>🔐 PERMINTAAN APPROVAL #{approval_id}</b>\n\n"
        f"<b>Tindakan:</b>\n"
        f"<code>{escape(action)}</code>\n\n"
        f"<b>Status:</b> ⏳ PENDING\n\n"
        f"<i>Persetujuan hanya mencatat keputusan. "
        f"Tidak ada perintah server yang dijalankan.</i>"
    )

    await update.message.reply_text(
        message,
        parse_mode="HTML",
        reply_markup=keyboard,
    )


async def approval_history_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    chat_id = update.effective_chat.id

    history = await asyncio.to_thread(
        get_approval_history,
        chat_id,
        5,
    )

    if not history:
        await update.message.reply_text(
            "📋 Belum ada riwayat approval."
        )
        return

    status_icons = {
        "pending": "⏳",
        "approved": "✅",
        "rejected": "❌",
    }

    lines = ["<b>📋 APPROVAL HISTORY</b>\n"]

    for item in history:
        action = escape(item["action"][:200])
        status = item["status"]
        icon = status_icons.get(status, "❔")

        lines.append(
            f"<b>#{item['id']} — {icon} {status.upper()}</b>\n"
            f"<b>Action:</b> <code>{action}</code>\n"
            f"<i>Detail: /approval_audit {item['id']}</i>\n"
        )

    await update.message.reply_text(
        "\n".join(lines),
        parse_mode="HTML",
    )


async def approval_audit_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    if not context.args:
        await update.message.reply_text(
            "Gunakan format:\n"
            "/approval_audit <approval_id>\n\n"
            "Contoh: /approval_audit 6"
        )
        return

    try:
        approval_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text(
            "Approval ID harus berupa angka."
        )
        return

    chat_id = update.effective_chat.id

    events = await asyncio.to_thread(
        get_approval_events,
        chat_id,
        approval_id,
    )

    if not events:
        await update.message.reply_text(
            f"Audit approval #{approval_id} tidak ditemukan."
        )
        return

    event_icons = {
        "requested": "📝",
        "approved": "✅",
        "rejected": "❌",
    }

    lines = [
        f"<b>📋 APPROVAL AUDIT #{approval_id}</b>\n"
    ]

    for index, event in enumerate(events, start=1):
        event_type = event["event_type"]
        icon = event_icons.get(event_type, "❔")
        actor = escape(str(event["actor_id"]))
        timestamp = escape(str(event["created_at"]))

        lines.append(
            f"{index}. {icon} <b>{event_type.upper()}</b>\n"
            f"   Actor: <code>{actor}</code>\n"
            f"   Time: {timestamp}\n"
        )

    await update.message.reply_text(
        "\n".join(lines),
        parse_mode="HTML",
    )

async def approval_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    query = update.callback_query
    user = update.effective_user

    if not query or not user:
        return

    # 1. Validasi allowlist
    allowed_ids = {
        int(value.strip())
        for value in os.getenv(
            "TELEGRAM_ALLOWED_USER_IDS", ""
        ).split(",")
        if value.strip().isdigit()
    }

    if user.id not in allowed_ids:
        await query.answer(
            "Akses ditolak.",
            show_alert=True,
        )
        return

    # 2. Validasi callback data
    try:
        _, decision, approval_id_text = query.data.split(":")
        approval_id = int(approval_id_text)
    except (ValueError, AttributeError):
        await query.answer(
            "Permintaan approval tidak valid.",
            show_alert=True,
        )
        return

    if decision not in ("approve", "reject"):
        await query.answer(
            "Keputusan tidak valid.",
            show_alert=True,
        )
        return

    # 3. Ambil data approval
    approval = await asyncio.to_thread(
        get_approval,
        approval_id,
    )

    if not approval:
        await query.answer(
            "Approval tidak ditemukan.",
            show_alert=True,
        )
        return

    if approval["chat_id"] != query.message.chat_id:
        await query.answer(
            "Approval bukan milik chat ini.",
            show_alert=True,
        )
        return

    # 4. Pemohon tidak boleh menyetujui permintaannya sendiri
    if decision == "approve" and user.id == approval["requested_by"]:
        await query.answer(
            "Anda tidak dapat menyetujui permintaan sendiri.",
            show_alert=True,
        )
        return

    # 5. Jawab callback satu kali
    await query.answer()

    status = "approved" if decision == "approve" else "rejected"

    # 6. Simpan keputusan secara atomik
    success = await asyncio.to_thread(
        decide_approval,
        approval_id,
        user.id,
        status,
    )

    if not success:
        current = await asyncio.to_thread(
            get_approval,
            approval_id,
        )

        current_status = (
            current["status"].upper()
            if current else "UNKNOWN"
        )

        await query.message.edit_text(
            f"<b>🔐 PERMINTAAN APPROVAL #{approval_id}</b>\n\n"
            f"<b>Status:</b> {current_status}\n\n"
            "Permintaan sudah diputuskan atau tidak tersedia.",
            parse_mode="HTML",
        )
        return

    # 7. Tampilkan hasil keputusan
    from html import escape

    action = escape(approval["action"])

    icon = "✅" if status == "approved" else "❌"

    await query.message.edit_text(
        f"<b>🔐 PERMINTAAN APPROVAL #{approval_id}</b>\n\n"
        f"<b>Tindakan:</b>\n"
        f"<code>{action}</code>\n\n"
        f"<b>Status:</b> {icon} {status.upper()}\n\n"
        f"<b>Diputuskan oleh:</b> "
        f"<code>{user.id}</code>\n\n"
        "<i>Keputusan berhasil dicatat. "
        "Tidak ada perintah server yang dieksekusi.</i>",
        parse_mode="HTML",
    )

async def status_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    status = format_system_status()
    await update.message.reply_text(status)

def run_bot():
    initialize_database()

    application = (
        Application.builder()
        .token(TOKEN)
        .post_init(post_init)
        .build()
    )

    # Semua handler yang sudah ada tetap di sini
    application.add_handler(
        TypeHandler(Update, authorize_update),
        group=-1,
    )

    application.add_handler(CommandHandler("id", id_command))
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("clear", clear_command))
    application.add_handler(CommandHandler("status", status_command))
    application.add_handler(CommandHandler("docker", docker_command))
    application.add_handler(
        CommandHandler("request_approval", request_approval)
    )
    application.add_handler(
        CallbackQueryHandler(approval_callback, pattern=r"^approval:")
    )

    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message)
    )

    application.add_handler(
        CommandHandler(
            "approval_history",
            approval_history_command,
        )
    )

    application.add_handler(
        CommandHandler(
            "approval_audit",
            approval_audit_command,
        )
    )

    print("Telegram AI Agent started...")
    application.run_polling()

async def docker_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    result = await asyncio.to_thread(get_docker_status)
    await update.message.reply_text(result)

def clean_response(text: str) -> str:
    text = re.sub(r"\*\*(.*?)\*\*", r"\1", text)
    text = re.sub(r"\*(.*?)\*", r"\1", text)
    text = text.replace("```", "")
    text = text.replace("`", "")
    return text.strip()

if __name__ == "__main__":
    run_bot()