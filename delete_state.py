import asyncio

# Admin ID -> Active delete session
delete_sessions = set()

# Admin ID -> Auto-close timer task
delete_session_tasks = {}


def start_delete_session(user_id):
    delete_sessions.add(user_id)
    cancel_delete_timer(user_id)


def cancel_delete_timer(user_id):
    task = delete_session_tasks.pop(user_id, None)

    if task and not task.done():
        task.cancel()


def reset_delete_timer(client, user_id, chat_id, seconds=120):
    cancel_delete_timer(user_id)

    async def auto_close():
        try:
            await asyncio.sleep(seconds)

            if user_id in delete_sessions:
                delete_sessions.discard(user_id)
                delete_session_tasks.pop(user_id, None)

                await client.send_message(
                    chat_id,
                    "⏰ **Delete Session Automatically Closed!**\n\n"
                    "2 मिनट तक कोई सफल Delete Activity नहीं हुई।\n"
                    "आपका सामान्य File Search चालू रहेगा।"
                )

        except asyncio.CancelledError:
            pass

    delete_session_tasks[user_id] = asyncio.create_task(auto_close())


def close_delete_session(user_id):
    delete_sessions.discard(user_id)
    cancel_delete_timer(user_id)
