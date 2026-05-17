import os
import json
import logging
import tempfile
import base64
from datetime import datetime

from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ConversationHandler,
    ContextTypes,
    filters,
)
from groq import Groq

from pdf_generator import generate_pdf

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# Estados de la conversación
(
    WAITING_DESCRIPTION,
    CONFIRMING_DESCRIPTION,
    CORRECTING_DESCRIPTION,
    WAITING_CLIENT,
    WAITING_ATTENTION,
    WAITING_MATERIALS,
    WAITING_LABOR,
    WAITING_PROFIT,
    CONFIRMING_BUDGET,
) = range(9)

COUNTER_FILE = "counter.json"

groq_client = Groq(api_key=os.environ.get("GROQ_API_KEY"))


def get_next_number():
    try:
        with open(COUNTER_FILE, "r") as f:
            return json.load(f).get("next", 1)
    except FileNotFoundError:
        return 1


def increment_number():
    current = get_next_number()
    with open(COUNTER_FILE, "w") as f:
        json.dump({"next": current + 1}, f)
    return current


def pesos(amount):
    return f"$ {int(amount):,}".replace(",", ".")


def parse_amount(text):
    cleaned = text.strip().replace("$", "").replace(" ", "").replace(".", "").replace(",", "")
    return float(cleaned)


async def format_with_ai(raw_text: str) -> str:
    response = groq_client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {
                "role": "system",
                "content": (
                    "Sos asistente de un taller metalúrgico argentino llamado Nada Imposible S.A. "
                    "Tu tarea es tomar una descripción oral o informal de un trabajo y redactarla "
                    "de forma clara, concisa y profesional para un presupuesto formal. "
                    "Listá cada tarea en una línea separada, en mayúsculas, sin viñetas ni guiones. "
                    "Sin introducción ni conclusión, solo los ítems del trabajo. "
                    "Máximo 10 ítems. Conservá medidas y materiales si se mencionan. "
                    "Respondé solo con los ítems, nada más."
                ),
            },
            {"role": "user", "content": raw_text},
        ],
        max_tokens=600,
    )
    return response.choices[0].message.content.strip()


async def show_description_for_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE, description: str):
    context.user_data["description"] = description
    keyboard = [["Si, continuar ✅"], ["No, corregir ✏️"]]
    await update.message.reply_text(
        f"*Descripción del trabajo:*\n\n{description}\n\n¿Está bien?",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True),
    )
    return CONFIRMING_DESCRIPTION


# ── Inicio ──────────────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "Hola! Vamos a armar un nuevo presupuesto. 📋\n\n"
        "Describí el trabajo:\n\n"
        "🎤 Mandá un *audio*\n"
        "📷 Foto de tus *anotaciones*\n"
        "✍️ O escribilo directamente",
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardRemove(),
    )
    return WAITING_DESCRIPTION


# ── Entrada de descripción ───────────────────────────────────────────────────

async def handle_audio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Transcribiendo audio... 🎙️")

    audio_file = await update.message.voice.get_file()
    with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as tmp:
        await audio_file.download_to_drive(tmp.name)
        tmp_path = tmp.name

    try:
        with open(tmp_path, "rb") as f:
            transcription = groq_client.audio.transcriptions.create(
                file=("audio.ogg", f),
                model="whisper-large-v3",
                language="es",
            )
        raw_text = transcription.text
    finally:
        os.unlink(tmp_path)

    await update.message.reply_text("Redactando descripción profesional... ✍️")
    formatted = await format_with_ai(raw_text)
    return await show_description_for_confirm(update, context, formatted)


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Analizando la imagen... 📷")

    photo = update.message.photo[-1]
    photo_file = await photo.get_file()

    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
        await photo_file.download_to_drive(tmp.name)
        tmp_path = tmp.name

    try:
        with open(tmp_path, "rb") as f:
            image_data = base64.b64encode(f.read()).decode("utf-8")

        vision_response = groq_client.chat.completions.create(
            model="meta-llama/llama-4-scout-17b-16e-instruct",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{image_data}"},
                        },
                        {
                            "type": "text",
                            "text": (
                                "Leé y transcribí todo el texto de esta imagen. "
                                "Son anotaciones de un taller metalúrgico sobre trabajos a realizar. "
                                "Transcribí todo lo que veas, incluyendo medidas, materiales y tareas."
                            ),
                        },
                    ],
                }
            ],
            max_tokens=800,
        )
        raw_text = vision_response.choices[0].message.content
    finally:
        os.unlink(tmp_path)

    await update.message.reply_text("Redactando descripción profesional... ✍️")
    formatted = await format_with_ai(raw_text)
    return await show_description_for_confirm(update, context, formatted)


async def handle_text_description(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Redactando descripción profesional... ✍️")
    formatted = await format_with_ai(update.message.text)
    return await show_description_for_confirm(update, context, formatted)


# ── Confirmación de descripción ──────────────────────────────────────────────

async def confirm_description(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if "Si" in update.message.text or "si" in update.message.text:
        await update.message.reply_text(
            "Perfecto. ¿A quién va dirigido el presupuesto?\n\n(Nombre del cliente o empresa)",
            reply_markup=ReplyKeyboardRemove(),
        )
        return WAITING_CLIENT
    else:
        await update.message.reply_text(
            "Escribí la descripción corregida tal como querés que quede en el presupuesto:",
            reply_markup=ReplyKeyboardRemove(),
        )
        return CORRECTING_DESCRIPTION


async def handle_correction(update: Update, context: ContextTypes.DEFAULT_TYPE):
    return await show_description_for_confirm(update, context, update.message.text)


# ── Datos del presupuesto ────────────────────────────────────────────────────

async def get_client(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["client"] = update.message.text.upper()
    await update.message.reply_text(
        "¿A la atención de quién?\n\n(Nombre o cargo, o mandá /saltar si no aplica)"
    )
    return WAITING_ATTENTION


async def get_attention(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["attention"] = update.message.text.upper()
    await update.message.reply_text("¿Cuánto en materiales? (ej: 3000000)")
    return WAITING_MATERIALS


async def skip_attention(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["attention"] = ""
    await update.message.reply_text("¿Cuánto en materiales? (ej: 3000000)")
    return WAITING_MATERIALS


async def get_materials(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        context.user_data["materials"] = parse_amount(update.message.text)
        await update.message.reply_text("¿Cuánto en mano de obra? (ej: 2500000)")
        return WAITING_LABOR
    except ValueError:
        await update.message.reply_text("Ingresá solo el número, sin letras. (ej: 3000000)")
        return WAITING_MATERIALS


async def get_labor(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        context.user_data["labor"] = parse_amount(update.message.text)
        await update.message.reply_text("¿Cuánto de ganancia? (ej: 1350000)")
        return WAITING_PROFIT
    except ValueError:
        await update.message.reply_text("Ingresá solo el número. (ej: 2500000)")
        return WAITING_LABOR


async def get_profit(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        context.user_data["profit"] = parse_amount(update.message.text)
    except ValueError:
        await update.message.reply_text("Ingresá solo el número. (ej: 1350000)")
        return WAITING_PROFIT

    d = context.user_data
    total = d["materials"] + d["labor"] + d["profit"]
    d["total"] = total

    summary = (
        f"*Resumen del presupuesto:*\n\n"
        f"*Cliente:* {d['client']}\n"
    )
    if d.get("attention"):
        summary += f"*Atención:* {d['attention']}\n"
    summary += (
        f"\n*Trabajo:*\n{d['description']}\n\n"
        f"*Materiales:* {pesos(d['materials'])}\n"
        f"*Mano de obra:* {pesos(d['labor'])}\n"
        f"*Ganancia:* {pesos(d['profit'])}\n"
        f"━━━━━━━━━━━━━━━━━━\n"
        f"*TOTAL: {pesos(total)}*\n\n"
        f"¿Generamos el PDF?"
    )

    keyboard = [["Generar PDF 📄"], ["Corregir algo 🔙"]]
    await update.message.reply_text(
        summary,
        parse_mode="Markdown",
        reply_markup=ReplyKeyboardMarkup(keyboard, one_time_keyboard=True, resize_keyboard=True),
    )
    return CONFIRMING_BUDGET


# ── Generación del PDF ───────────────────────────────────────────────────────

async def finalize_budget(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if "Generar" in update.message.text:
        await update.message.reply_text("Generando PDF...", reply_markup=ReplyKeyboardRemove())

        budget_number = increment_number()
        d = context.user_data
        d["budget_number"] = budget_number
        d["date"] = datetime.now().strftime("%d/%m/%Y")

        pdf_path = generate_pdf(d)

        client_short = d["client"][:25].strip()
        filename = f"Presupuesto_{budget_number:03d}_{client_short}.pdf"

        with open(pdf_path, "rb") as f:
            await update.message.reply_document(
                document=f,
                filename=filename,
                caption=f"Presupuesto N°{budget_number:03d} — {d['client']}",
            )
        os.unlink(pdf_path)

        await update.message.reply_text(
            "Listo! Cuando quieras hacer otro mandá /nuevo 🚀"
        )
        return ConversationHandler.END
    else:
        await update.message.reply_text(
            "¿Qué querés corregir?\n\n"
            "Mandá /nuevo para empezar de cero.\n"
            "O describí el trabajo de nuevo:",
            reply_markup=ReplyKeyboardRemove(),
        )
        return WAITING_DESCRIPTION


# ── Comandos utilitarios ─────────────────────────────────────────────────────

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "Cancelado. Mandá /nuevo cuando quieras.", reply_markup=ReplyKeyboardRemove()
    )
    return ConversationHandler.END


async def set_number(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        number = int(context.args[0])
        with open(COUNTER_FILE, "w") as f:
            json.dump({"next": number}, f)
        await update.message.reply_text(f"El próximo presupuesto será el N°{number:03d} ✅")
    except (IndexError, ValueError):
        await update.message.reply_text("Uso: /numero 403")


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    token = os.environ.get("TELEGRAM_TOKEN")
    if not token:
        raise ValueError("Falta TELEGRAM_TOKEN en las variables de entorno")

    app = Application.builder().token(token).build()

    conv = ConversationHandler(
        entry_points=[
            CommandHandler("start", start),
            CommandHandler("nuevo", start),
        ],
        states={
            WAITING_DESCRIPTION: [
                MessageHandler(filters.VOICE, handle_audio),
                MessageHandler(filters.PHOTO, handle_photo),
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_description),
            ],
            CONFIRMING_DESCRIPTION: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, confirm_description),
            ],
            CORRECTING_DESCRIPTION: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_correction),
            ],
            WAITING_CLIENT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, get_client),
            ],
            WAITING_ATTENTION: [
                CommandHandler("saltar", skip_attention),
                MessageHandler(filters.TEXT & ~filters.COMMAND, get_attention),
            ],
            WAITING_MATERIALS: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, get_materials),
            ],
            WAITING_LABOR: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, get_labor),
            ],
            WAITING_PROFIT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, get_profit),
            ],
            CONFIRMING_BUDGET: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, finalize_budget),
            ],
        },
        fallbacks=[CommandHandler("cancelar", cancel)],
        allow_reentry=True,
    )

    app.add_handler(conv)
    app.add_handler(CommandHandler("numero", set_number))

    logger.info("Bot iniciado.")
    app.run_polling()


if __name__ == "__main__":
    main()
