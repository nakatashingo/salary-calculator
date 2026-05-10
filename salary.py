"""
バイト給料計算スクリプト
- グレープ色のGoogleカレンダーイベントを取得
- 労働基準法に基づく休憩・深夜割増を計算
- Gmailでレポートを送信
"""
import os
import base64
import datetime
from email.mime.text import MIMEText

import jpholiday
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

# --- Google認証 ---
CLIENT_ID     = os.environ["GOOGLE_CLIENT_ID"]
CLIENT_SECRET = os.environ["GOOGLE_CLIENT_SECRET"]
REFRESH_TOKEN = os.environ["GOOGLE_REFRESH_TOKEN"]

# --- ユーザー設定 (.envで変更可) ---
TO_EMAIL       = os.environ["TO_EMAIL"]
WEEKDAY_RATE   = int(os.environ["WEEKDAY_RATE"])
HOLIDAY_RATE   = int(os.environ["HOLIDAY_RATE"])
GRAPE_COLOR_ID = os.environ["GRAPE_COLOR_ID"]

# --- 労働基準法に基づく定数 ---
BREAK_THRESHOLD_SHORT = 6 * 60  # 6時間超で休憩発生（分）
BREAK_THRESHOLD_LONG  = 8 * 60  # 8時間超（分）
BREAK_DURATION        = 60      # 休憩時間（1時間単位、分）
NIGHT_START           = datetime.time(22, 0)
NIGHT_END             = datetime.time(5, 0)
NIGHT_MULTIPLIER      = 1.25    # 深夜割増率


def is_holiday(d: datetime.date) -> bool:
    return d.weekday() >= 5 or bool(jpholiday.is_holiday(d))


def calc_break_minutes(total_minutes: float) -> int:
    if total_minutes > BREAK_THRESHOLD_LONG:
        return BREAK_DURATION
    elif total_minutes > BREAK_THRESHOLD_SHORT:
        return BREAK_DURATION
    return 0


def calc_shift_pay(start: datetime.datetime, end: datetime.datetime) -> dict:
    total_minutes = (end - start).total_seconds() / 60
    break_minutes = calc_break_minutes(total_minutes)
    work_minutes  = total_minutes - break_minutes

    date      = start.date()
    base_rate = HOLIDAY_RATE if is_holiday(date) else WEEKDAY_RATE

    night_start = datetime.datetime.combine(date, NIGHT_START, tzinfo=start.tzinfo)
    night_end   = datetime.datetime.combine(
        date + datetime.timedelta(days=1), NIGHT_END, tzinfo=start.tzinfo
    )

    overlap_start  = max(start, night_start)
    overlap_end    = min(end, night_end)
    night_minutes  = max(0, (overlap_end - overlap_start).total_seconds() / 60)

    if total_minutes > 0:
        night_ratio        = night_minutes / total_minutes
        night_work_minutes = work_minutes * night_ratio
        day_work_minutes   = work_minutes - night_work_minutes
    else:
        night_work_minutes = 0
        day_work_minutes   = work_minutes

    pay = (day_work_minutes / 60 * base_rate) + (
        night_work_minutes / 60 * base_rate * NIGHT_MULTIPLIER
    )

    return {
        "date":          date.strftime("%Y/%m/%d"),
        "start":         start.strftime("%H:%M"),
        "end":           end.strftime("%H:%M"),
        "work_hours":    work_minutes / 60,
        "break_minutes": break_minutes,
        "night_minutes": night_minutes,
        "base_rate":     base_rate,
        "pay":           round(pay),
    }


def get_credentials():
    creds = Credentials(
        token=None,
        refresh_token=REFRESH_TOKEN,
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        token_uri="https://oauth2.googleapis.com/token",
        scopes=[
            "https://www.googleapis.com/auth/calendar.readonly",
            "https://www.googleapis.com/auth/gmail.send",
        ],
    )
    creds.refresh(Request())
    return creds


def get_events_for_month(service, year: int, month: int) -> list:
    first_day = datetime.datetime(year, month, 1)
    last_day  = datetime.datetime(year + 1, 1, 1) if month == 12 \
                else datetime.datetime(year, month + 1, 1)

    result = service.events().list(
        calendarId="primary",
        timeMin=first_day.isoformat() + "Z",
        timeMax=last_day.isoformat() + "Z",
        singleEvents=True,
        orderBy="startTime",
    ).execute()

    return [e for e in result.get("items", []) if e.get("colorId") == GRAPE_COLOR_ID]


def calc_monthly_pay(events: list) -> dict:
    shifts    = []
    total_pay = 0

    for event in events:
        start_str = event["start"].get("dateTime")
        end_str   = event["end"].get("dateTime")
        if not start_str or not end_str:
            continue

        shift = calc_shift_pay(
            datetime.datetime.fromisoformat(start_str),
            datetime.datetime.fromisoformat(end_str),
        )
        shifts.append(shift)
        total_pay += shift["pay"]

    return {"shifts": shifts, "total_pay": total_pay}


def build_report(this_month: dict, next_month: dict, today: datetime.date) -> str:
    def fmt_shifts(data):
        if not data["shifts"]:
            return "  登録なし\n"
        lines = []
        for s in data["shifts"]:
            night = f" (深夜{s['night_minutes']:.0f}分含む)" if s["night_minutes"] > 0 else ""
            lines.append(
                f"  {s['date']} {s['start']}〜{s['end']} "
                f"({s['work_hours']:.1f}h, 休憩{s['break_minutes']}分{night}) "
                f"→ {s['pay']:,}円"
            )
        return "\n".join(lines) + "\n"

    this_ym = today.strftime("%Y年%-m月")
    next_d  = (today.replace(day=1) + datetime.timedelta(days=32)).replace(day=1)
    next_ym = next_d.strftime("%Y年%-m月")

    night_start_str = NIGHT_START.strftime("%H:%M")
    night_end_str   = NIGHT_END.strftime("%H:%M")
    night_pct       = int((NIGHT_MULTIPLIER - 1) * 100)
    break_short_h   = BREAK_THRESHOLD_SHORT // 60

    report = f"""【バイト給料予測レポート】{today.strftime("%Y/%m/%d")} 時点

━━━━━━━━━━━━━━━━━━━━━━━━
■ {this_ym}（今月）予測: {this_month['total_pay']:,}円
━━━━━━━━━━━━━━━━━━━━━━━━
{fmt_shifts(this_month)}
━━━━━━━━━━━━━━━━━━━━━━━━
■ {next_ym}（来月）予測: {next_month['total_pay']:,}円
━━━━━━━━━━━━━━━━━━━━━━━━
{fmt_shifts(next_month)}
【計算条件】
- 平日: {WEEKDAY_RATE}円/h、土日祝: {HOLIDAY_RATE}円/h
- 深夜割増 ({night_start_str}〜{night_end_str}): {night_pct}%増し
- 休憩: {break_short_h}時間超→{BREAK_DURATION}分控除
"""
    return report


def send_email(service, subject: str, body: str):
    message           = MIMEText(body, "plain", "utf-8")
    message["to"]     = TO_EMAIL
    message["from"]   = TO_EMAIL
    message["subject"] = subject
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
    service.users().messages().send(userId="me", body={"raw": raw}).execute()


def main():
    creds        = get_credentials()
    cal_service  = build("calendar", "v3", credentials=creds)
    gmail_service = build("gmail", "v1", credentials=creds)

    today      = datetime.date.today()
    next_month = (today.replace(day=1) + datetime.timedelta(days=32)).replace(day=1)

    this_events = get_events_for_month(cal_service, today.year, today.month)
    next_events = get_events_for_month(cal_service, next_month.year, next_month.month)

    this_data = calc_monthly_pay(this_events)
    next_data = calc_monthly_pay(next_events)

    report = build_report(this_data, next_data, today)
    print(report)

    send_email(gmail_service, f"バイト給料予測 {today.strftime('%Y/%m/%d')}", report)
    print("メール送信完了")


if __name__ == "__main__":
    main()
