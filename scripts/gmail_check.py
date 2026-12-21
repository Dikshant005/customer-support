import sys
sys.path.append("..")

from app.gmail import Gmail, get_body, get_headers

gmail = Gmail()
print("Connected as", gmail.address)

message_ids = gmail.list_new_message_ids()
if not message_ids:
    print("No new messages.")
    sys.exit(0)

message = gmail.get_message(message_ids[0])
headers = get_headers(message)
print(headers["from"], "|", headers.get("subject"))
print(get_body(message)[:500])

gmail.send_reply(message, "Thanks, we received your email.")
print("Reply sent")