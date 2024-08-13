import sys
import requests

def send_slack_message(msg_file):
    with open(msg_file, 'r') as file:
        msg = file.read()
    payload = '{"text" : "This is for Jimmy testing (using this dead channel): %s"}' % msg
    response = requests.post("https://hooks.slack.com/services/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",
            data = payload)
    print(response.text)

def main():
    msg_file = sys.argv[1]
    send_slack_message(msg_file)

main()