import hashlib

from django.shortcuts import render, redirect, get_object_or_404
from django.core.paginator import Paginator
from django.db import transaction, IntegrityError
from .models import Log, LogUpload
from .forms import LogUploadForm, LogEditForm
from .services import parse_log_content


def log_list(request):
    level = request.GET.get("level")
    keyword = request.GET.get("q", "").strip()
    start_date = request.GET.get("start_date")
    end_date = request.GET.get("end_date")

    all_logs = Log.objects.all()

    total_count = all_logs.count()
    info_count = all_logs.filter(level="INFO").count()
    warning_count = all_logs.filter(level="WARNING").count()
    error_count = all_logs.filter(level="ERROR").count()

    logs = all_logs.order_by("-created_at")

    if level:
        logs = logs.filter(level=level)

    if keyword:
        logs = logs.filter(message__icontains=keyword)

    if start_date:
        logs = logs.filter(created_at__date__gte=start_date)

    if end_date:
        logs = logs.filter(created_at__date__lte=end_date)

    paginator = Paginator(logs, 20)

    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    return render(request, "logs/log_list.html", {
        "logs": page_obj,
        "page_obj": page_obj,
        "selected_level": level,
        "keyword": keyword,
        "start_date": start_date,
        "end_date": end_date,
        "total_count": total_count,
        "info_count": info_count,
        "warning_count": warning_count,
        "error_count": error_count,
    })

def log_detail(request, pk):
    log = get_object_or_404(Log, pk=pk)

    return render(request, "logs/log_detail.html", {
        "log": log,
    })

def log_delete(request, pk):
    log = get_object_or_404(Log, pk=pk)

    if request.method == "POST":
        log.delete()
        return redirect("log_list")

    return render(request, "logs/log_confirm_delete.html", {
        "log": log,
    })

def log_edit(request, pk):
    log = get_object_or_404(Log, pk=pk)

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

def log_upload(request):
    if request.method == "POST":
        form = LogUploadForm(request.POST, request.FILES)

        if form.is_valid():
            uploaded_file = form.cleaned_data["file"]

            file_content = uploaded_file.read()

            file_hash = hashlib.sha256(file_content).hexdigest()

            content = file_content.decode("utf-8")

            parsed_logs = parse_log_content(content)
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

            logs_to_create = []

            for level, line in parsed_logs:

                if level == "INFO":
                    info_count += 1

                elif level == "WARNING":
                    warning_count += 1

                elif level == "ERROR":
                    error_count += 1

                logs_to_create.append(
                    Log(
                        level=level,
                        message=line
                    )
                )

            try:
                with transaction.atomic():
                    LogUpload.objects.create(
                        file_hash=file_hash
                    )

                    Log.objects.bulk_create(logs_to_create)

            except IntegrityError:
                form.add_error(
                    "file",
                    "このファイルは既にアップロードされています。"
                )

            return render(request, "logs/upload.html", {
                "form": form,
            })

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

def log_upload_list(request):
    # 検索キーワードを取得
    keyword = request.GET.get("q", "")

    # アップロード履歴を取得
    uploads = LogUpload.objects.all().order_by("-uploaded_at")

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
