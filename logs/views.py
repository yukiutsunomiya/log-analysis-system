import csv
import hashlib
import logging

from datetime import date, timedelta

from django.contrib.auth.decorators import login_required
from django.contrib.auth import logout
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db import transaction, IntegrityError
from django.db.models import Count
from django.db.models.functions import TruncDate, TruncHour
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone

from .forms import LogUploadForm, LogEditForm, AdminSetPasswordForm
from .models import Log, LogUpload
from .services import (
    parse_log_content,
    parse_log_timestamp,
    classify_log_message,
    decode_log_content,
)


logger = logging.getLogger(__name__)

def get_visible_logs(user):
    """
    ユーザーの権限に応じて閲覧可能なログを取得する。

    管理者：全ユーザーのログ
    一般ユーザー：自分のログ
    """

    if user.is_staff:
        return Log.objects.all()

    return Log.objects.filter(user=user)


def get_visible_uploads(user):
    """
    ユーザーの権限に応じて閲覧可能なアップロード履歴を取得する。

    管理者：全ユーザーの履歴
    一般ユーザー：自分の履歴
    """

    if user.is_staff:
        return LogUpload.objects.all()

    return LogUpload.objects.filter(user=user)


@login_required
def log_list(request):
    level = request.GET.get("level")
    keyword = request.GET.get("q", "").strip()
    start_date = request.GET.get("start_date")
    end_date = request.GET.get("end_date")
    category = request.GET.get("category", "")

    all_logs = get_visible_logs(request.user)

    total_count = all_logs.count()
    info_count = all_logs.filter(level="INFO").count()
    warning_count = all_logs.filter(level="WARNING").count()
    error_count = all_logs.filter(level="ERROR").count()

    # 直近1時間のERRORログを取得
    now = timezone.now()
    one_hour_ago = now - timedelta(hours=1)

    recent_error_count = all_logs.filter(
        level="ERROR",
        occurred_at__gte=one_hour_ago,
        occurred_at__lte=now,
        occurred_at__isnull=False
    ).count()

    # ERRORログの急増を検知
    error_threshold = 10

    is_error_detected = recent_error_count >= error_threshold

    # 日付別のログ件数を集計
    daily_logs = (
        all_logs
        .annotate(date=TruncDate("created_at"))
        .values("date")
        .annotate(total=Count("id"))
        .order_by("date")
    )

    # カテゴリー別のログ件数を集計
    category_logs = (
        all_logs
        .values("category")
        .annotate(total=Count("id"))
        .order_by("category")
    )

    logs = all_logs.order_by("-created_at")

    if level:
        logs = logs.filter(level=level)

    if category:
        logs = logs.filter(category=category)

    if keyword:
        logs = logs.filter(message__icontains=keyword)

    if start_date:
        try:
            start_date = date.fromisoformat(start_date)
            logs = logs.filter(created_at__date__gte=start_date)
        except ValueError:
            pass

    if end_date:
        try:
            end_date = date.fromisoformat(end_date)
            logs = logs.filter(created_at__date__lte=end_date)
        except ValueError:
            pass

    paginator = Paginator(logs, 20)

    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    return render(request, "logs/log_list.html", {
        "logs": page_obj,
        "page_obj": page_obj,
        "selected_level": level,
        "selected_category": category,
        "category_choices": Log.CATEGORY_CHOICES,
        "keyword": keyword,
        "start_date": start_date,
        "end_date": end_date,
        "total_count": total_count,
        "info_count": info_count,
        "warning_count": warning_count,
        "error_count": error_count,
        "daily_logs": daily_logs,
        "category_logs": category_logs,
        "recent_error_count": recent_error_count,
        "error_threshold": error_threshold,
        "is_error_detected": is_error_detected,
    })

@login_required
def log_export_csv(request):
    # 検索条件を取得
    level = request.GET.get("level")
    keyword = request.GET.get("q", "").strip()
    start_date = request.GET.get("start_date")
    end_date = request.GET.get("end_date")
    category = request.GET.get("category", "")

    # 閲覧可能なログを取得
    logs = get_visible_logs(request.user).order_by("-created_at")

    # ログレベルで絞り込み
    if level:
        logs = logs.filter(level=level)

    # カテゴリーで絞り込み
    if category:
        logs = logs.filter(category=category)

    # キーワードで絞り込み
    if keyword:
        logs = logs.filter(message__icontains=keyword)

    # 開始日で絞り込み
    if start_date:
        try:
            start_date = date.fromisoformat(start_date)
            logs = logs.filter(created_at__date__gte=start_date)
        except ValueError:
            pass

    # 終了日で絞り込み
    if end_date:
        try:
            end_date = date.fromisoformat(end_date)
            logs = logs.filter(created_at__date__lte=end_date)
        except ValueError:
            pass

    # CSVレスポンスを作成
    response = HttpResponse(
        content_type="text/csv; charset=utf-8"
    )

    response["Content-Disposition"] = (
        'attachment; filename="logs.csv"'
    )

    # Excelで文字化けしにくいようにBOMを追加
    response.write("\ufeff")

    # CSVライターを作成
    writer = csv.writer(response)

    # ヘッダーを出力
    writer.writerow([
        "ID",
        "ログレベル",
        "カテゴリー",
        "メッセージ",
        "登録日時"
    ])

    # ログデータを出力
    for log in logs:
        writer.writerow([
            log.id,
            log.level,
            log.get_category_display(),
            log.message,
            log.created_at.strftime("%Y-%m-%d %H:%M:%S")
        ])

    return response

@login_required
def log_error_list(request):
    # 閲覧可能なERRORログを取得
    logs = get_visible_logs(request.user).filter(level="ERROR").order_by("-created_at")

    # キーワードを取得
    keyword = request.GET.get("q", "").strip()

    # キーワード検索
    if keyword:
        logs = logs.filter(message__icontains=keyword)

    # ERRORログの件数
    total_count = logs.count()

    # ERRORログのメッセージ別集計
    error_message_counts = (
        logs.order_by()
        .values("message")
        .annotate(count=Count("id"))
        .order_by("-count", "message")
    )

    # 日付別ERRORログ件数を集計
    daily_error_counts = (
        logs.order_by()
        .annotate(date=TruncDate("created_at"))
        .values("date")
        .annotate(count=Count("id"))
        .order_by("date")
    )

    # グラフ用データを作成
    daily_error_counts = list(daily_error_counts)

    daily_error_labels = [
        item["date"].strftime("%Y-%m-%d")
        for item in daily_error_counts
    ]

    daily_error_data = [
        item["count"]
        for item in daily_error_counts
    ]

    # グラフ用データを作成
    error_message_counts = list(error_message_counts)

    error_labels = [
        item["message"]
        for item in error_message_counts
    ]

    error_data = [
        item["count"]
        for item in error_message_counts
    ]

    # ページネーション（1ページ20件）
    paginator = Paginator(logs, 20)

    # URLからページ番号を取得
    page_number = request.GET.get("page")

    # 指定されたページのログを取得
    page_obj = paginator.get_page(page_number)

    return render(request, "logs/error_list.html", {
        "logs": page_obj,
        "page_obj": page_obj,
        "keyword": keyword,
        "total_count": total_count,
        "error_message_counts": error_message_counts,
        "error_labels": error_labels,
        "error_data": error_data,
        "daily_error_labels": daily_error_labels,
        "daily_error_data": daily_error_data,
    })

@login_required
def log_detail(request, pk):
    log = get_object_or_404(
        get_visible_logs(request.user),
        pk=pk,
    )

    return render(request, "logs/log_detail.html", {
        "log": log,
    })

@login_required
def log_delete(request, pk):
    log = get_object_or_404(
        get_visible_logs(request.user),
        pk=pk
    )

    if request.method == "POST":
        log.delete()
        return redirect("log_list")

    return render(request, "logs/log_confirm_delete.html", {
        "log": log,
    })

@login_required
def log_edit(request, pk):
    log = get_object_or_404(
        get_visible_logs(request.user),
        pk=pk
    )

    if request.method == "POST":
        form = LogEditForm(request.POST, instance=log)

        if form.is_valid():
            form.save()
            return redirect("log_detail", pk=log.pk)

    else:
        form = LogEditForm(instance=log)

    return render(request, "logs/log_edit.html", {
        "form": form,
        "log": log,
    })

@login_required
def log_upload(request):
    if request.method == "POST":
        form = LogUploadForm(request.POST, request.FILES)

        if form.is_valid():
            uploaded_file = form.cleaned_data["file"]

            try:
                # ファイルを読み込む
                file_content = uploaded_file.read()

                # ファイルのハッシュ値を計算
                file_hash = hashlib.sha256(file_content).hexdigest()

                # 文字コードを判定して文字列に変換
                content = decode_log_content(file_content)

                # ログを解析
                parsed_logs = parse_log_content(content)

            except (UnicodeDecodeError, ValueError):
                logger.exception("ログファイルの文字コード変換に失敗しました")

                form.add_error(
                    "file",
                    "ファイルの文字コードがUTF-8ではありません。"
                )

                return render(request, "logs/upload.html", {
                    "form": form,
                })

            except OSError:
                logger.exception("ログファイルの読み込みに失敗しました")

                form.add_error(
                    "file",
                    "ログファイルの読み込みに失敗しました。"
                )

                return render(request, "logs/upload.html", {
                    "form": form,
                })

            except Exception:
                logger.exception("ログファイルの解析中に予期しないエラーが発生しました")

                form.add_error(
                    "file",
                    "ログファイルの処理中にエラーが発生しました。"
                )

                return render(request, "logs/upload.html", {
                    "form": form,
                })

            if not parsed_logs:
                form.add_error(
                    "file",
                    "有効なログデータが見つかりませんでした。"
                )

                return render(request, "logs/upload.html", {
                    "form": form,
                })

            info_count = 0
            warning_count = 0
            error_count = 0

            try:
                with transaction.atomic():

                    # ファイル名を安全な形式に正規化
                    file_name = uploaded_file.name.replace("\\", "/").rsplit("/", 1)[-1]

                    # アップロード履歴を保存
                    upload = LogUpload.objects.create(
                        user=request.user,
                        file_hash=file_hash,
                        file_name=file_name
                    )

                    # ログデータを作成
                    logs_to_create = []

                    for level, line in parsed_logs:

                        if level == "INFO":
                            info_count += 1

                        elif level == "WARNING":
                            warning_count += 1

                        elif level == "ERROR":
                            error_count += 1

                        # ログメッセージからカテゴリーを自動判定
                        category = classify_log_message(line)

                        # ログ本文から発生日時を取得
                        occurred_at = parse_log_timestamp(line)

                        logs_to_create.append(
                            Log(
                                user=request.user,
                                level=level,
                                category=category,
                                message=line,
                                occurred_at=occurred_at,
                                upload=upload
                            )
                        )

                    # ログデータを一括保存
                    Log.objects.bulk_create(logs_to_create)

            except IntegrityError:
                logger.exception("ログファイルのデータベース保存に失敗しました")

                form.add_error(
                    "file",
                    "このファイルは既にアップロードされています。"
                )

                return render(request, "logs/upload.html", {
                    "form": form,
                })

            # アップロード成功画面
            return render(request, "logs/upload_result.html", {
                "content": content,
                "total_count": len(parsed_logs),
                "info_count": info_count,
                "warning_count": warning_count,
                "error_count": error_count,
            })

    else:
        form = LogUploadForm()

    return render(request, "logs/upload.html", {
        "form": form,
    })

@login_required 
def log_upload_list(request):
    # 検索キーワードを取得
    keyword = request.GET.get("q", "")

    # アップロード履歴を取得
    uploads = get_visible_uploads(request.user).order_by("-uploaded_at")

    # ファイル名で検索
    if keyword:
        uploads = uploads.filter(file_name__icontains=keyword)

    # ページネーション
    paginator = Paginator(uploads, 20)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    return render(request, "logs/upload_list.html", {
        "uploads": page_obj,
        "page_obj": page_obj,
        "keyword": keyword,
    })

@login_required
def log_upload_detail(request, pk):
    # アップロード履歴を取得
    upload = get_object_or_404(
        get_visible_uploads(request.user),
        pk=pk
    )

    # アップロード履歴に紐づくログを取得
    logs = get_visible_logs(request.user).filter(
        upload=upload
    ).order_by("-created_at")

    # ログ件数を集計
    total_count = logs.count()
    info_count = logs.filter(level="INFO").count()
    warning_count = logs.filter(level="WARNING").count()
    error_count = logs.filter(level="ERROR").count()

    # 日付別にログ件数を集計
    daily_counts = list(
        logs.order_by()
        .annotate(date=TruncDate("created_at"))
        .values("date")
        .annotate(count=Count("id"))
        .order_by("date")
    )

    # 時間別にログ件数を集計
    hourly_counts = list(
        logs.order_by()
        .annotate(hour=TruncHour("created_at"))
        .values("hour")
        .annotate(count=Count("id"))
        .order_by("hour")
    )

    # カテゴリー別にログ件数を集計
    category_counts = list(
        logs.order_by()
        .values("category")
        .annotate(count=Count("id"))
        .order_by("category")
    )

    # カテゴリー別グラフ用データ
    category_choices = dict(Log.CATEGORY_CHOICES)

    category_labels = [
        category_choices.get(item["category"], item["category"])
        for item in category_counts
    ]

    category_data = [
        item["count"]
        for item in category_counts
    ]

    # 日付別グラフ用データ
    daily_labels = [
        item["date"].strftime("%Y-%m-%d")
        for item in daily_counts
    ]

    daily_data = [
        item["count"]
        for item in daily_counts
    ]

    # 時間別グラフ用データ
    hourly_labels = [
        item["hour"].strftime("%Y-%m-%d %H:%M")
        for item in hourly_counts
    ]

    hourly_data = [
        item["count"]
        for item in hourly_counts
    ]

    # ページネーション（1ページ20件）
    paginator = Paginator(logs, 20)

    # URLからページ番号を取得
    page_number = request.GET.get("page")

    # 指定されたページのログを取得
    page_obj = paginator.get_page(page_number)

    return render(request, "logs/upload_detail.html", {
        "upload": upload,
        "logs": page_obj,
        "page_obj": page_obj,
        "total_count": total_count,
        "info_count": info_count,
        "warning_count": warning_count,
        "error_count": error_count,
        "daily_counts": daily_counts,
        "hourly_counts": hourly_counts,
        "daily_labels": daily_labels,
        "daily_data": daily_data,
        "hourly_labels": hourly_labels,
        "hourly_data": hourly_data,
        "category_counts": category_counts,
        "category_labels": category_labels,
        "category_data": category_data,
    })

def register(request):
    """
    ユーザー登録
    """

    # ログイン済みの場合はログ一覧へ移動
    if request.user.is_authenticated:
        return redirect("log_list")

    if request.method == "POST":
        form = UserCreationForm(request.POST)

        if form.is_valid():
            form.save()
            return redirect("login")

    else:
        form = UserCreationForm()

    return render(request, "registration/signup.html", {
        "form": form,
    })

@login_required
def admin_user_list(request):
    """
    管理者専用のユーザー一覧
    """

    if not request.user.is_staff:
        return HttpResponseForbidden(
            "管理者権限が必要です。"
        )

    users = User.objects.all().order_by("id")

    return render(
        request,
        "registration/admin_user_list.html",
        {
            "users": users,
        }
    )

@login_required
def admin_user_delete(request, pk):
    """
    管理者専用のユーザー削除
    """

    if not request.user.is_staff:
        return HttpResponseForbidden(
            "管理者権限が必要です。"
        )

    target_user = get_object_or_404(User, pk=pk)

    # 自分自身は削除できない
    if target_user.pk == request.user.pk:
        return HttpResponseForbidden(
            "自分自身のアカウントは削除できません。"
        )

    if request.method == "POST":

        with transaction.atomic():

            # 管理者一覧をロックして取得
            staff_users = list(
                User.objects.select_for_update().filter(is_staff=True)
            )

            # 最後の管理者は削除できない
            if target_user.is_staff and len(staff_users) <= 1:
                return HttpResponseForbidden(
                    "最後の管理者は削除できません。"
                )

            target_user.delete()

        return redirect("admin_user_list")

    return render(
        request,
        "registration/admin_user_confirm_delete.html",
        {
            "target_user": target_user,
        }
    )


@login_required
def admin_user_set_password(request, pk):
    """
    管理者が他のユーザーのパスワードを再設定する
    """

    if not request.user.is_staff:
        return HttpResponseForbidden(
            "管理者権限が必要です。"
        )

    target_user = get_object_or_404(User, pk=pk)

    # 自分自身のパスワードはこの画面から変更できない
    if target_user.pk == request.user.pk:
        return HttpResponseForbidden(
            "自分自身のパスワードはこの画面から変更できません。"
        )

    if request.method == "POST":
        form = AdminSetPasswordForm(
            target_user,
            request.POST,
        )

        if form.is_valid():
            form.save()
            return redirect("admin_user_list")

    else:
        form = AdminSetPasswordForm(target_user)

    return render(
        request,
        "registration/admin_user_set_password.html",
        {
            "form": form,
            "target_user": target_user,
        }
    )


@login_required
def account_delete(request):
    """
    ログイン中のユーザー自身のアカウントを削除する
    """

    if request.method == "POST":
        password = request.POST.get("password", "")

        # 現在のパスワードを確認
        if not request.user.check_password(password):
            return render(
                request,
                "registration/account_delete.html",
                {
                    "error": "パスワードが正しくありません。",
                }
            )

        user = request.user

        with transaction.atomic():

            # 管理者一覧をロックして取得
            staff_users = list(
                User.objects.select_for_update().filter(is_staff=True)
            )

            # 最後の管理者は削除できない
            if user.is_staff and len(staff_users) <= 1:
                return render(
                    request,
                    "registration/account_delete.html",
                    {
                        "error": "最後の管理者は削除できません。別の管理者を作成してから削除してください。",
                    }
                )

            # ログアウト
            logout(request)

            # ユーザー削除
            user.delete()

        return redirect("login")

    return render(
        request,
        "registration/account_delete.html"
    )
