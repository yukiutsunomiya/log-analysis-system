import re
from datetime import datetime
from zoneinfo import ZoneInfo
from django.utils import timezone

def decode_log_content(file_content):
    """
    ログファイルの文字コードを判定して文字列に変換する
    """

    # 対応する文字コード
    encodings = ["utf-8-sig", "cp932"]

    for encoding in encodings:
        try:
            return file_content.decode(encoding)

        except UnicodeDecodeError:
            continue

    raise ValueError(
        "対応していない文字コードです。UTF-8またはShift_JIS形式でアップロードしてください。"
    )

def parse_log_content(content):
    parsed_logs = []

    for line in content.splitlines():

        if " INFO " in line:
            level = "INFO"

        elif " WARNING " in line:
            level = "WARNING"

        elif " ERROR " in line:
            level = "ERROR"

        else:
            continue

        parsed_logs.append((level, line))

    return parsed_logs

def parse_log_timestamp(line):
    """
    ログ本文から発生日時を取得する
    """

    match = re.match(
        r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})",
        line
    )

    if not match:
        return None

    try:
        log_datetime = datetime.strptime(
            match.group(1),
            "%Y-%m-%d %H:%M:%S"
        )

        return timezone.make_aware(
            log_datetime,
            timezone=ZoneInfo("Asia/Tokyo")
        )

    except ValueError:
        return None

def classify_log_message(message):
    """
    ログメッセージの内容から分類を判定する
    """

    # 小文字に変換して検索しやすくする
    text = message.lower()

    # データベース関連
    database_keywords = [
        "database",
        "mysql",
        "sql",
        "query",
        "deadlock",
    ]

    # 認証関連
    auth_keywords = [
        "login",
        "logout",
        "authentication",
        "password",
        "unauthorized",
    ]

    # ネットワーク関連
    network_keywords = [
        "connection",
        "network",
        "timeout",
        "socket",
        "http",
    ]

    # ファイル関連
    file_keywords = [
        "file",
        "directory",
        "permission denied",
        "no such file",
        "path",
    ]

    if any(keyword in text for keyword in database_keywords):
        return "DATABASE"

    elif any(keyword in text for keyword in auth_keywords):
        return "AUTH"

    elif any(keyword in text for keyword in network_keywords):
        return "NETWORK"

    elif any(keyword in text for keyword in file_keywords):
        return "FILE"

    else:
        return "OTHER"
