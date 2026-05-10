"""
初回のみ実行。ブラウザでGoogleログインし、refresh_tokenを取得して表示する。
"""
import json
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/gmail.send",
]

flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
creds = flow.run_local_server(port=0)

print("\n=== 以下の情報をコピーしてください ===")
print(f"REFRESH_TOKEN={creds.refresh_token}")
print(f"CLIENT_ID={creds.client_id}")
print(f"CLIENT_SECRET={creds.client_secret}")
print("======================================\n")
