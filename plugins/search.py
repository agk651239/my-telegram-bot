
from pyrogram import Client, filters, types
import asyncio
import logging
import re

from humanfriendly import format_size
from natsort import natsorted

from config import *
from database import *
from helpers import *
from delete_state import delete_sessions, reset_delete_timer


processed_albums = set()


# ==========================================
# 5. FILE INDEXING
# ==========================================

@Client.on_message(
    filters.chat(DATABASE_CHANNEL)
    & (
        filters.document
        | filters.video
        | filters.photo
    )
)
async def index_files(client, message):

    if message.media_group_id:

        if message.media_group_id in processed_albums:
            return

        processed_albums.add(message.media_group_id)

        await asyncio.sleep(2)

        try:

            media_group = await client.get_media_group(
                message.chat.id,
                message.id
            )

            caption = None

            for m in media_group:
                if m.caption:
                    caption = m.caption
                    break

            for m in media_group:

                if caption:
                    m.caption = caption

                file_info = await get_file_info(m)

                if file_info:
                    file_info["media_group_id"] = message.media_group_id
                    await add_file(file_info)

            try:
                await client.send_message(
                    LOG_CHANNEL,
                    f"🎞️ **Album Upload Successfully** "
                    f"(Group ID: `{message.media_group_id}`)"
                )

            except Exception as e:
                logging.error(f"Log Error (Album Upload): {e}")

        except Exception as e:
            logging.error(e)

        finally:
            processed_albums.discard(message.media_group_id)

        return

    file_info = await get_file_info(message)

    if file_info:

        await add_file(file_info)

        try:
            file_name = file_info.get("name", "Unknown")

            await client.send_message(
                LOG_CHANNEL,
                f"📤 **File Upload Successfully:** `{file_name}`"
            )

        except Exception as e:
            logging.error(f"Log Error (File Upload): {e}")


# ==========================================
# 6. AUTO SEARCH + DELETE SESSION + LIVE CHAT
# ==========================================

@Client.on_message(
    filters.text
    & ~filters.command([
        "start",
        "broadcast",
        "stats",
        "help",
        "setprice",
        "updateprice",
        "nobypass",
        "set_qr",
        "connect",
        "problemsolve",
        "myplan",
        "pricing",
        "plans",
        "users",
        "addadmin",
        "removeadmin",
        "deletefile"
    ])
)
async def auto_search(client, message):

    if not message.from_user:
        return

    user_id = message.from_user.id

    # ======================================
    # DELETE SESSION INPUT
    # ======================================

    if user_id in ADMIN_IDS and user_id in delete_sessions:

        names = [
            x.strip()
            for x in message.text.splitlines()
            if x.strip()
        ]

        if not names:
            return await message.reply(
                "❌ कृपया फाइल का नाम भेजें।"
            )

        matched = []
        not_found = []

        for name in dict.fromkeys(names):

            docs = await db.files.find({
                "name": {
                    "$regex": "^" + re.escape(name) + "$",
                    "$options": "i"
                }
            }).to_list(length=None)

            if docs:
                matched.extend(docs)
            else:
                not_found.append(name)

        # Duplicate indexed records हटाएँ
        unique = {
            d.get("file_id"): d
            for d in matched
            if d.get("file_id")
        }

        deleted_ids = []
        failed = []

        # ==================================
        # DELETE TELEGRAM MESSAGES
        # ==================================

        for file_id, doc in unique.items():

            msg_id = doc.get("message_id")

            if not msg_id:
                failed.append(doc.get("name", "Unknown"))
                continue

            try:

                await client.delete_messages(
                    DATABASE_CHANNEL,
                    msg_id
                )

                deleted_ids.append(file_id)

            except Exception as e:

                logging.error(
                    f"Delete Telegram message {msg_id} failed: {e}"
                )

                failed.append(doc.get("name", "Unknown"))

        # ==================================
        # DELETE MONGODB RECORDS
        # ==================================

        db_deleted = 0

        if deleted_ids:

            result = await db.files.delete_many({
                "file_id": {
                    "$in": deleted_ids
                }
            })

            db_deleted = result.deleted_count

            reset_delete_timer(
                client,
                user_id,
                message.chat.id,
                120
            )

        # ==================================
        # DELETE REPORT
        # ==================================

        report = (
            "🗑️ **DELETE REPORT**\n\n"
            f"📥 Requested Names: `{len(names)}`\n"
            f"✅ Telegram Messages Deleted: `{len(deleted_ids)}`\n"
            f"💾 MongoDB Records Deleted: `{db_deleted}`"
        )

        if not_found:

            report += (
                "\n\n❓ **Not Found:**\n"
                + "\n".join(
                    f"• `{n}`"
                    for n in not_found[:30]
                )
            )

        if failed:

            report += (
                "\n\n⚠️ **Could Not Delete:**\n"
                + "\n".join(
                    f"• `{n}`"
                    for n in failed[:30]
                )
            )

        if deleted_ids:

            report += (
                "\n\n⏰ सफल deletion के 2 मिनट बाद "
                "(अगर और deletion नहीं हुआ) Session बंद होगा।"
            )

        elif not_found or failed:

            report += (
                "\n\nSession चालू है; दूसरा नाम भेज सकते हैं।"
            )

        return await message.reply(
            report,
            reply_markup=types.InlineKeyboardMarkup([
                [
                    types.InlineKeyboardButton(
                        "❌ Close Delete Session",
                        callback_data="close_delete"
                    )
                ]
            ])
        )

    # ======================================
    # ADMIN LIVE CHAT
    # ======================================

    if user_id in ADMIN_IDS:

        live_data = await db.settings.find_one({
            "type": "live_chat"
        })

        if live_data and live_data.get("active_admin") == user_id:

            u_id = live_data.get("active_user")

            if u_id:

                try:
                    await message.copy(u_id)
                    return

                except Exception as e:

                    await message.reply(
                        f"❌ यूजर को भेजने में एरर: {e}"
                    )

                    return

    # ======================================
    # USER LIVE CHAT
    # ======================================

    live_data = await db.settings.find_one({
        "type": "live_chat"
    })

    if live_data and live_data.get("active_user") == user_id:

        adm = live_data.get("active_admin")

        if adm:

            try:
                await message.forward(adm)
                return

            except:
                pass

    # ======================================
    # NORMAL FILE SEARCH
    # ======================================

    if user_id not in ADMIN_IDS:
        return

    query = message.text

    files = await db.files.find({
        "name": {
            "$regex": query,
            "$options": "i"
        }
    }).to_list(length=30000)

    if not files:
        return await message.reply(
            "❌ कोई फाइल नहीं मिली। / No file found."
        )

    # Natural sorting: 1, 2, 10, 11
    files = natsorted(
        files,
        key=lambda x: x.get("name", "")
    )

    buttons = []
    processed_groups = set()

    for f in files:

        if f.get("media_group_id"):

            if f["media_group_id"] not in processed_groups:

                album_link = (
                    f"https://t.me/{BOT_USERNAME}"
                    f"?start=getalbum_{f['media_group_id']}"
                )

                btn = [
                    types.InlineKeyboardButton(
                        f"📥 Album: {f['name']}",
                        url=album_link
                    )
                ]

                buttons.append(btn)

                processed_groups.add(f["media_group_id"])

        else:

            unique_link = (
                f"https://t.me/{BOT_USERNAME}"
                f"?start=getfile_{f['_id']}"
            )

            file_size = format_size(
                f.get("file_size", 0)
            )

            btn = [
                types.InlineKeyboardButton(
                    f"📥 File: {f['name']} ({file_size})",
                    url=unique_link
                )
            ]

            buttons.append(btn)

    await message.reply(
        f"📂 **'{query}' के लिए रिजल्ट्स:**",
        reply_markup=types.InlineKeyboardMarkup(buttons)
    )
