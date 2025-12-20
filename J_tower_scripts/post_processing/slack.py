# slack.py
import os
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

# reads from your .bashrc
SLACK_BOT_TOKEN = os.environ["SLACK_BOT_TOKEN"]
SLACK_CHANNEL_ID = os.environ["SLACK_CHANNEL_ID"]

client = WebClient(token=SLACK_BOT_TOKEN)

def post(text):
    """Post a plain text message to the channel."""
    try:
        return client.chat_postMessage(
            channel=SLACK_CHANNEL_ID,
            text=text
        )
    except SlackApiError as e:
        raise RuntimeError(f"Slack post failed: {e.response['error']}")

def upload(path, title=None, comment=None):
    """
    Upload a file to Slack (mp4 or png).
    Uses files_upload_v2 (the supported replacement for deprecated files.upload).
    """
    try:
        resp = client.files_upload_v2(
            channel=SLACK_CHANNEL_ID,   # must be channel ID
            file=path,
            title=title or os.path.basename(path),
            initial_comment=comment
        )
        return resp["file"]["permalink"]
    except SlackApiError as e:
        raise RuntimeError(f"Slack upload failed: {e.response['error']}")
