from pyrogram import Client, filters, types

from config import ADMIN_IDS
from delete_state import (
    start_delete_session,
    close_delete_session
)


# ==========================================
# START DELETE SESSION
# ==========================================

@Client.on_message(
    filters.command("deletefile") & filters.user(ADMIN_IDS)
)
async def delete_file_start(client, message):

    user_id = message.from_user.id

    start_delete_session(user_id)

    await message.reply(
        "🗑️ **DELETE FILE SESSION STARTED**\n\n"
        "डिलीट करने वाली फाइल का पूरा नाम भेजें।\n"
        "एक साथ कई नाम भी भेज सकते हैं। हर नाम अलग लाइन में लिखें।\n\n"
        "**उदाहरण:**\n"
        "`Movie 1.mp4`\n"
        "`Movie 2.mp4`\n\n"
        "⚠️ एक नाम की जितनी exact matching entries मिलेंगी, वे सभी हटेंगी।",
        reply_markup=types.InlineKeyboardMarkup([
            [
                types.InlineKeyboardButton(
                    "❌ Close Delete Session",
                    callback_data="close_delete"
                )
            ]
        ])
    )


# ==========================================
# MANUAL CLOSE DELETE SESSION
# ==========================================

@Client.on_callback_query(
    filters.regex(r"^close_delete$")
)
async def close_delete_callback(client, query):

    if query.from_user.id not in ADMIN_IDS:
        return await query.answer(
            "❌ आप Admin नहीं हैं!",
            show_alert=True
        )

    close_delete_session(query.from_user.id)

    await query.message.edit_text(
        "🔒 **DELETE SESSION CLOSED**\n\n"
        "आपका सामान्य File Search चालू है।"
    )

    await query.answer("Delete Session Closed")
