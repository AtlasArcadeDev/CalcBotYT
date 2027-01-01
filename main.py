import json
import os
import re
import sqlite3
import time

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from calculator import calculate


SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]
VIDEO_URL_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "video_url.txt"
)
BOT_HANDLE = "@CalcBotYT"
CREDENTIALS_FILE = "credentials.json"
TOKEN_FILE = "token.json"
DATABASE_FILE = "comments.db"
POLL_INTERVAL_SECONDS = 60
MAX_RETRY_SECONDS = 900


def is_quota_exceeded(error):
    try:
        payload = json.loads(error.content.decode("utf-8"))
    except (AttributeError, UnicodeDecodeError, json.JSONDecodeError):
        return False

    details = payload.get("error", {})
    return any(
        item.get("reason") == "quotaExceeded"
        for item in details.get("errors", [])
    )


def extract_video_id(url):
    match = re.search(r"(?:v=|youtu\.be/|shorts/)([A-Za-z0-9_-]{11})", url)

    if not match:
        raise ValueError("Invalid YouTube video URL.")

    return match.group(1)


def load_video_url(path=VIDEO_URL_FILE):
    try:
        with open(path, encoding="utf-8") as video_url_file:
            urls = [line.strip() for line in video_url_file if line.strip()]
    except FileNotFoundError as error:
        raise FileNotFoundError(
            "Create video_url.txt in the project directory and put the target YouTube video URL in it."
        ) from error

    if len(urls) != 1:
        raise ValueError("video_url.txt must contain exactly one YouTube video URL.")

    return urls[0]


def authenticate():
    credentials = None

    if os.path.exists(TOKEN_FILE):
        credentials = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)

    if credentials and credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())

    if not credentials or not credentials.valid:
        flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
        credentials = flow.run_local_server(port=0)

    with open(TOKEN_FILE, "w") as token:
        token.write(credentials.to_json())

    return build("youtube", "v3", credentials=credentials, cache_discovery=False)


def verify_authenticated_channel(youtube):
    response = youtube.channels().list(part="snippet", mine=True).execute()
    channels = response.get("items", [])

    if not channels:
        raise RuntimeError("Could not identify the authenticated channel.")

    channel = channels[0]

    print("\n========== CHANNEL IDENTITY ==========")
    print("Channel name:", channel["snippet"]["title"])
    print("Channel ID:", channel["id"])
    print("======================================")

    return channel["id"]


def get_comments(youtube, video_id):
    comments = []
    request = youtube.commentThreads().list(
        part="snippet",
        videoId=video_id,
        maxResults=100,
        order="time",
        textFormat="plainText"
    )

    while request:
        response = request.execute()

        for item in response.get("items", []):
            snippet = item["snippet"]["topLevelComment"]["snippet"]
            comments.append({
                "comment_id": item["snippet"]["topLevelComment"]["id"],
                "author": snippet.get("authorDisplayName"),
                "author_channel_id": snippet.get("authorChannelId", {}).get("value"),
                "text": snippet.get("textOriginal", "")
            })

        request = youtube.commentThreads().list_next(request, response)

    return comments


def extract_expression(comment_text):
    match = re.search(
        rf"{re.escape(BOT_HANDLE)}\b\s*[:,\-]?\s*(.+)",
        comment_text,
        re.IGNORECASE | re.DOTALL
    )

    if not match:
        return ""

    return match.group(1).strip()


def reply_to_comment(youtube, comment_id, answer):
    response = youtube.comments().insert(
        part="snippet",
        body={
            "snippet": {
                "parentId": comment_id,
                "textOriginal": answer
            }
        }
    ).execute()

    snippet = response.get("snippet", {})

    print("\nSuccessfully submitted reply!")
    print("Reply ID:", response["id"])
    print("Reply text:", snippet.get("textOriginal"))
    print("Author channel ID:", snippet.get("authorChannelId", {}).get("value"))
    print("Parent comment ID:", snippet.get("parentId"))

    return response["id"]


def initialize_database():
    with sqlite3.connect(DATABASE_FILE) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS processed_comments (
                comment_id TEXT PRIMARY KEY,
                reply_id TEXT NOT NULL,
                processed_text TEXT
            )
        """)

        columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(processed_comments)"
            ).fetchall()
        }

        if "processed_text" not in columns:
            connection.execute("""
                ALTER TABLE processed_comments
                ADD COLUMN processed_text TEXT
            """)


def get_processed_comment(comment_id):
    with sqlite3.connect(DATABASE_FILE) as connection:
        result = connection.execute(
            """
            SELECT reply_id, processed_text
            FROM processed_comments
            WHERE comment_id = ?
            """,
            (comment_id,)
        ).fetchone()

    if result is None:
        return None

    return {
        "reply_id": result[0],
        "processed_text": result[1]
    }


def mark_comment_processed(comment_id, reply_id, processed_text):
    with sqlite3.connect(DATABASE_FILE) as connection:
        connection.execute(
            """
            INSERT INTO processed_comments
                (comment_id, reply_id, processed_text)
            VALUES (?, ?, ?)
            ON CONFLICT(comment_id) DO UPDATE SET
                reply_id = excluded.reply_id,
                processed_text = excluded.processed_text
            """,
            (comment_id, reply_id, processed_text)
        )


def get_bot_reply(youtube, comment_id, bot_channel_id):
    request = youtube.comments().list(
        part="snippet",
        parentId=comment_id,
        maxResults=100,
        textFormat="plainText"
    )

    while request:
        response = request.execute()

        for reply in response.get("items", []):
            author_channel_id = (
                reply["snippet"]
                .get("authorChannelId", {})
                .get("value")
            )

            if author_channel_id == bot_channel_id:
                return {
                    "reply_id": reply["id"],
                    "text": reply["snippet"].get("textOriginal", "")
                }

        request = youtube.comments().list_next(request, response)

    return None


def update_bot_reply(youtube, reply_id, answer):
    response = youtube.comments().update(
        part="snippet",
        body={
            "id": reply_id,
            "snippet": {
                "textOriginal": answer
            }
        }
    ).execute()

    print("Successfully updated existing reply!")
    return response["id"]


def process_comment(youtube, comment, bot_channel_id):
    comment_id = comment["comment_id"]
    comment_text = comment["text"]
    record = get_processed_comment(comment_id)

    if record and comment_text == record["processed_text"]:
        return

    has_mention = BOT_HANDLE.lower() in comment_text.lower()

    if record and not has_mention:
        mark_comment_processed(comment_id, record["reply_id"], comment_text)
        print("Bot mention removed. No reply needed.")
        return

    if not has_mention:
        return

    expression = extract_expression(comment_text)
    print("Expression:", expression or "(empty expression)")

    try:
        answer = calculate(expression)
    except ValueError as error:
        answer = str(error)

    print("Answer:", answer)

    existing_reply = get_bot_reply(youtube, comment_id, bot_channel_id)

    if existing_reply:
        reply_id = existing_reply["reply_id"]
        print("Existing reply ID:", reply_id)

        try:
            update_bot_reply(youtube, reply_id, answer)
            print("Updated existing reply.")
        except HttpError as error:
            if error.resp.status != 404:
                raise

            print("Existing reply could not be found.")
            print("Creating a replacement reply...")
            reply_id = reply_to_comment(youtube, comment_id, answer)
    else:
        print("No existing bot reply found.")
        reply_id = reply_to_comment(youtube, comment_id, answer)

    mark_comment_processed(comment_id, reply_id, comment_text)


def monitor_comments(youtube, video_id, bot_channel_id, seen_comment_ids):
    comments = get_comments(youtube, video_id)
    print(f"Retrieved {len(comments)} top-level comments.")

    for comment in comments:
        if comment["author_channel_id"] == bot_channel_id:
            continue

        comment_id = comment["comment_id"]
        record = get_processed_comment(comment_id)

        if record:
            should_process = True
        elif comment_id not in seen_comment_ids:
            seen_comment_ids.add(comment_id)
            should_process = BOT_HANDLE.lower() in comment["text"].lower()
        else:
            should_process = False

        if not should_process:
            continue

        print("\n------------------------------")
        print("Author:", comment["author"])
        print("Comment:", comment["text"])

        try:
            process_comment(youtube, comment, bot_channel_id)
        except Exception as error:
            print("Unable to process comment:", error)


def main():
    video_id = extract_video_id(load_video_url())

    print("Connecting to YouTube...")
    youtube = authenticate()
    print("Successfully authenticated!")

    try:
        bot_channel_id = verify_authenticated_channel(youtube)
        initialize_database()

        print("Loading existing comments...")
        existing_comments = get_comments(youtube, video_id)
    except HttpError as error:
        if not is_quota_exceeded(error):
            raise

        print("YouTube API quota is exhausted. Check the project's quota in Google Cloud Console.")
        print("The bot will not retry until you restart it after quota becomes available.")
        return

    seen_comment_ids = {comment["comment_id"] for comment in existing_comments}

    print("\n===================================")
    print("          CalcBotYT ONLINE")
    print("===================================")
    print("Video ID:", video_id)
    print("Monitoring interval:", POLL_INTERVAL_SECONDS, "seconds")
    print("Press CTRL+C to stop the bot.")
    print("===================================")

    consecutive_failures = 0

    try:
        while True:
            print("\nChecking for new comments...")

            try:
                monitor_comments(youtube, video_id, bot_channel_id, seen_comment_ids)
                consecutive_failures = 0
                wait_seconds = POLL_INTERVAL_SECONDS

            except HttpError as error:
                if is_quota_exceeded(error):
                    print("YouTube API quota is exhausted. Check the project's quota in Google Cloud Console.")
                    print("Stopping CalcBotYT; restarting immediately will not restore quota.")
                    break

                consecutive_failures += 1
                wait_seconds = min(POLL_INTERVAL_SECONDS * (2 ** consecutive_failures), MAX_RETRY_SECONDS)
                print(f"YouTube API error ({error.resp.status}): {error}")
                print("Retrying after", wait_seconds, "seconds.")

            except Exception as error:
                consecutive_failures += 1
                wait_seconds = min(POLL_INTERVAL_SECONDS * (2 ** consecutive_failures), MAX_RETRY_SECONDS)
                print("Monitoring error:", error)
                print("Retrying after", wait_seconds, "seconds.")

            if consecutive_failures == 0:
                print(f"\nNext check in {wait_seconds} seconds.")

            time.sleep(wait_seconds)

    except KeyboardInterrupt:
        print("\nStopping CalcBotYT...")

    print("CalcBotYT has shut down.")


if __name__ == "__main__":
    main()
