import requests
import os

# Set your Slack bot token
SLACK_TOKEN = 'xoxb-198740603958-7559842082742-0W9nrP54x0GCosA9MVsGa6bV'
channel = "C07GV5H5W5R" # for J_tower_upload channel
general_header = {
    "Authorization": f"Bearer {SLACK_TOKEN}",
    "Content-Type": "application/json"
}

def get_upload_url(channel, filename, file_size):
    url = "https://slack.com/api/files.getUploadURLExternal"
    headers = {
        "Authorization": f"Bearer {SLACK_TOKEN}"
    }
    data = {
        "filename": filename,
        "length": file_size,
        "channels": channel
    }
    response = requests.post(url, headers=headers, data=data)
    response_data = response.json()
    if response_data.get('ok'):
        return response_data['upload_url'], response_data['file_id']
    else:
        raise Exception(f"Error getting upload URL: {response_data.get('error')}")

def upload_video(upload_url, file_path):
    """Step 2: Upload the video file to the pre-signed URL."""
    with open(file_path, 'rb') as f:
        files = {'file': f}
        response = requests.post(upload_url, files=files)
        if response.status_code != 200:
            raise Exception(f"Error uploading video: {response.text}")
    return response

def complete_upload(file_ids, filenames, channel):
    """Step 3: Complete the upload and notify Slack."""
    files_arr = []
    for file_id, filename in zip(file_ids, filenames):
        files_arr.append({
            "id": file_id,
            "title": filename
        })
    data = {
        "files": files_arr,
        "channel_id" : channel
    }
    response = requests.post("https://slack.com/api/files.completeUploadExternal",
                             headers=general_header, json=data)
    return response.json()

def upload_videos_to_slack(channel, files):
    file_ids = []
    filenames = []
    for file_path in files:
        filename = file_path.split("/")[-1]
        file_size = os.path.getsize(file_path)
        # Step 1: Get the upload URL
        upload_url, file_id = get_upload_url(channel, filename, file_size)
        # Step 2: Upload the video
        reponse = upload_video(upload_url, file_path)
        filenames.append(filename)
        file_ids.append(file_id)
    # Step 3: Complete the upload
    complete_response = complete_upload(file_ids, filenames, channel)
    print("File upload completed:", complete_response['ok'])
    # if not complete_response['ok']:
    #     raise Exception(f"Error uploading file: {complete_response}")
    return complete_response

def put_videos_in_thread(main_message_ts, complete_response):
    attachment_list = []
    for file in complete_response['files']:
        file_url = file['url_private']
        vid_attachment = {
            'fallback': 'Video attachment',
            'title': 'Video Upload',
            'title_link': file_url,
            'video_url': file_url
        }
        attachment_list.append(vid_attachment)
    thread_data = {
        'channel': channel,
        'attachments': attachment_list,
        'thread_ts': main_message_ts  # The ts from the original message
    }
    response = requests.post('https://slack.com/api/chat.postMessage', headers=general_header, json=thread_data)


# file_path = "/media/bs001r/watchtower_tmp/RCC00020/cross_clips/2024-09-10_02-48-53/camera1/RCC00020_camera1_startAt2024-09-10_02-48-53_sample823115-824106.mp4"
# complete_response = upload_videos_to_slack(channel, file_path)

# # Data payload for posting the message
# data = {
#     'channel': channel,
#     'attachments': [
#         {
#             'fallback': 'Video attachment',
#             'title': 'Video Upload',
#             'title_link': f'https://files.slack.com/files-pri/T5UMSHRU6-F07LTBJRPT8/rcc00020_camera1_startat2024-09-10_02-48-53_sample823115-824106.mp4',
#             'video_url': f'https://files.slack.com/files-pri/T5UMSHRU6-F07LTBJRPT8/rcc00020_camera1_startat2024-09-10_02-48-53_sample823115-824106.mp4'
#         }
#     ]
# }
# # Send the POST request, using the Slack API URL for posting a message
# response = requests.post('https://slack.com/api/chat.postMessage', headers=general_header, json=data)


