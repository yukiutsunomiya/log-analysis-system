import csv
import io
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .forms import LogUploadForm, LogEditForm
from .models import Log, LogUpload
from .services import (
    parse_log_content,
    parse_log_timestamp,
    classify_log_message,
    decode_log_content,
)


class LogViewTests(TestCase):

    def setUp(self):
        # テスト用ユーザーを作成
        self.user = User.objects.create_user(
            username="testuser",
            password="testpassword123"
        )

        # テストユーザーでログイン
        self.client.force_login(self.user)

        # テスト用ログを作成
        self.log = Log.objects.create(
            user=self.user,
            level="INFO",
            message="Application started"
        )

    def test_log_list(self):
        response = self.client.get(
            reverse("log_list")
        )

        self.assertEqual(response.status_code, 200)

    def test_log_list_does_not_include_other_users_logs(self):
        # ユーザーBを作成
        other_user = User.objects.create_user(
            username="otheruser",
            password="otherpassword123"
        )

        # ユーザーBのログを作成
        Log.objects.create(
            user=other_user,
            level="INFO",
            message="Other user's private log"
        )

        # ユーザーAでログ一覧にアクセス
        response = self.client.get(
            reverse("log_list")
        )

        # 正常に表示されること
        self.assertEqual(response.status_code, 200)

        # ユーザーAのログは表示されること
        self.assertContains(response, "Application started")

        # ユーザーBのログは表示されないこと
        self.assertNotContains(
            response,
            "Other user's private log"
        )


    def test_error_detection_normal(self):
        """
        ERRORログが10件未満の場合は異常検知しない
        """

        # 現在時刻を発生日時として設定
        occurred_at = timezone.now()

        # ERRORログを5件作成
        for i in range(5):
            Log.objects.create(
                user=self.user,
                level="ERROR",
                message=f"Error message {i}",
                occurred_at=occurred_at
            )

        response = self.client.get(reverse("log_list"))

        # 異常検知されないこと
        self.assertFalse(response.context["is_error_detected"])

    def test_error_detection_boundary(self):
        """
        ERRORログが9件の場合は異常検知しない
        """

        # 現在時刻を発生日時として設定
        occurred_at = timezone.now()

        # ERRORログを9件作成
        for i in range(9):
            Log.objects.create(
                user=self.user,
                level="ERROR",
                message=f"Error message {i}",
                occurred_at=occurred_at
            )

        response = self.client.get(reverse("log_list"))

        # 10件未満なので異常検知されないこと
        self.assertFalse(response.context["is_error_detected"])

    def test_error_detection_abnormal(self):
        """
        ERRORログが10件以上の場合は異常検知する
        """

        # 現在時刻を発生日時として設定
        occurred_at = timezone.now()

        # ERRORログを10件作成
        for i in range(10):
            Log.objects.create(
                user=self.user,
                level="ERROR",
                message=f"Error message {i}",
                occurred_at=occurred_at
            )

        response = self.client.get(reverse("log_list"))

        # 異常検知されること
        self.assertTrue(response.context["is_error_detected"])

    def test_error_detection_old_logs(self):
        """
        1時間より古いERRORログは異常検知の対象にしない
        """

        # 2時間前の日時を発生日時として設定
        occurred_at = timezone.now() - timedelta(hours=2)

        # 2時間前のERRORログを10件作成
        for i in range(10):
            Log.objects.create(
                user=self.user,
                level="ERROR",
                message=f"Old Error message {i}",
                occurred_at=occurred_at
            )

        response = self.client.get(reverse("log_list"))

        # 古いERRORログは異常検知されないこと
        self.assertFalse(response.context["is_error_detected"])
    
    def test_error_detection_future_logs(self):
        """
        未来日時のERRORログは異常検知の対象にしない
        """

        occurred_at = timezone.now() + timedelta(hours=1)

        for i in range(10):
            Log.objects.create(
                user=self.user,
                level="ERROR",
                message=f"Future Error message {i}",
                occurred_at=occurred_at
            )

        response = self.client.get(reverse("log_list"))

        self.assertFalse(response.context["is_error_detected"])

    def test_log_detail(self):
        response = self.client.get(
            reverse("log_detail", kwargs={"pk": self.log.pk})
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Application started")

    def test_log_edit(self):
        response = self.client.post(
            reverse("log_edit", kwargs={"pk": self.log.pk}),
            {
                "level": "ERROR",
                "message": "Database connection failed",
            }
        )

        self.log.refresh_from_db()

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.log.level, "ERROR")
        self.assertEqual(
            self.log.message,
            "Database connection failed"
        )

    def test_log_delete(self):
        response = self.client.post(
            reverse("log_delete", kwargs={"pk": self.log.pk})
        )

        self.assertEqual(response.status_code, 302)
        self.assertFalse(
            Log.objects.filter(pk=self.log.pk).exists()
        )

    def test_cannot_view_other_users_log(self):
        # ユーザーBを作成
        other_user = User.objects.create_user(
            username="otheruser",
            password="otherpassword123"
        )

        # ユーザーBのログを作成
        other_log = Log.objects.create(
            user=other_user,
            level="INFO",
            message="Other user's private log"
        )

        # ユーザーAからユーザーBのログ詳細にアクセス
        response = self.client.get(
            reverse("log_detail", kwargs={"pk": other_log.pk})
        )

        self.assertEqual(response.status_code, 404)

    def test_cannot_edit_other_users_log(self):
        other_user = User.objects.create_user(
            username="otheruser",
            password="otherpassword123"
        )

        other_log = Log.objects.create(
            user=other_user,
            level="INFO",
            message="Other user's private log"
        )

        response = self.client.post(
            reverse("log_edit", kwargs={"pk": other_log.pk}),
            {
                "level": "ERROR",
                "message": "Changed by another user",
            }
        )

        other_log.refresh_from_db()

        self.assertEqual(response.status_code, 404)
        self.assertEqual(other_log.level, "INFO")
        self.assertEqual(
            other_log.message,
            "Other user's private log"
        )

    def test_cannot_delete_other_users_log(self):
        other_user = User.objects.create_user(
            username="otheruser",
            password="otherpassword123"
        )

        other_log = Log.objects.create(
            user=other_user,
            level="INFO",
            message="Other user's private log"
        )

        response = self.client.post(
            reverse("log_delete", kwargs={"pk": other_log.pk})
        )

        self.assertEqual(response.status_code, 404)
        self.assertTrue(
            Log.objects.filter(pk=other_log.pk).exists()
        )

    def test_cannot_view_other_users_upload_detail(self):
        other_user = User.objects.create_user(
            username="otheruser",
            password="otherpassword123"
        )

        other_upload = LogUpload.objects.create(
            user=other_user,
            file_hash="c" * 64,
            file_name="other_private.log"
        )

        response = self.client.get(
            reverse(
                "log_upload_detail",
                kwargs={"pk": other_upload.pk}
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_other_users_upload_is_not_displayed(self):
        other_user = User.objects.create_user(
            username="otheruser",
            password="otherpassword123"
        )

        LogUpload.objects.create(
            user=other_user,
            file_hash="d" * 64,
            file_name="other_private.log"
        )

        response = self.client.get(
            reverse("log_upload_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "other_private.log")

    def test_csv_does_not_include_other_users_logs(self):
        other_user = User.objects.create_user(
            username="otheruser",
            password="otherpassword123"
        )

        Log.objects.create(
            user=other_user,
            level="ERROR",
            message="Other user's private CSV log"
        )

        response = self.client.get(
            reverse("log_export_csv")
        )

        content = response.content.decode("utf-8-sig")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(
            "Other user's private CSV log",
            content
        )

    def test_error_list_does_not_include_other_users_logs(self):
        other_user = User.objects.create_user(
            username="otheruser",
            password="otherpassword123"
        )

        Log.objects.create(
            user=other_user,
            level="ERROR",
            message="Other user's private error"
        )

        response = self.client.get(
            reverse("log_error_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(
            response,
            "Other user's private error"
        )


    def test_log_filter_by_level(self):
        Log.objects.create(
            user=self.user,
            level="ERROR",
            message="Database connection failed"
        )

        response = self.client.get(
            reverse("log_list"),
            {"level": "ERROR"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Database connection failed")
        self.assertNotContains(response, "Application started")

    def test_log_filter_by_invalid_level(self):
        response = self.client.get(
            reverse("log_list"),
            {"level": "INVALID"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["logs"]), 0)

    def test_log_filter_by_invalid_category(self):
        response = self.client.get(
            reverse("log_list"),
            {"category": "INVALID"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["logs"]), 0)

    def test_log_search_by_nonexistent_keyword(self):
        response = self.client.get(
            reverse("log_list"),
            {"q": "NoSuchKeyword"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["logs"]), 0)

    def test_log_search_with_empty_keyword(self):
        response = self.client.get(
            reverse("log_list"),
            {"q": ""}
        )

        self.assertEqual(response.status_code, 200)

        # 空のキーワードでは絞り込みされない
        self.assertContains(response, "Application started")

    def test_log_search_by_keyword(self):
        Log.objects.create(
            user=self.user,
            level="ERROR",
            message="Database connection failed"
        )

        response = self.client.get(
            reverse("log_list"),
            {"q": "Database"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Database connection failed")
        self.assertNotContains(response, "Application started")
    
    def test_log_filter_by_start_date(self):
        response = self.client.get(
            reverse("log_list"),
            {"start_date": "2099-01-01"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Application started")

    def test_log_filter_by_end_date(self):
        response = self.client.get(
            reverse("log_list"),
            {"end_date": "2000-01-01"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Application started")

    def test_log_filter_by_invalid_start_date(self):
        response = self.client.get(
            reverse("log_list"),
            {"start_date": "2026-02-30"}
        )

        self.assertEqual(response.status_code, 200)

    def test_log_filter_by_invalid_end_date(self):
        response = self.client.get(
            reverse("log_list"),
            {"end_date": "2026-02-30"}
        )

        self.assertEqual(response.status_code, 200)

    def test_log_filter_by_invalid_date_format(self):
        response = self.client.get(
            reverse("log_list"),
            {"start_date": "2026/01/01"}
        )

        self.assertEqual(response.status_code, 200)

    def test_log_filter_start_date_after_end_date(self):
        response = self.client.get(
            reverse("log_list"),
            {
                "start_date": "2099-01-01",
                "end_date": "2000-01-01"
            }
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["logs"]), 0)

    def test_log_pagination(self):
        Log.objects.filter(user=self.user).delete()

        for i in range(25):
            Log.objects.create(
                user=self.user,
                level="INFO",
                message=f"Test log {i}"
            )

        response = self.client.get(
            reverse("log_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["logs"]), 20)
        self.assertEqual(response.context["page_obj"].paginator.num_pages, 2)

    def test_log_pagination_second_page(self):
        Log.objects.filter(user=self.user).delete()

        for i in range(25):
            Log.objects.create(
                user=self.user,
                level="INFO",
                message=f"Test log {i}"
            )

        response = self.client.get(
            reverse("log_list"),
            {"page": 2}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["logs"]), 5)

    def test_log_upload(self):
        file_content = (
            b"2026-12-09 10:00:00 INFO Application started\n"
            b"2026-12-09 10:01:00 WARNING High memory usage\n"
            b"2026-12-09 10:02:00 ERROR Database connection failed\n"
        )

        uploaded_file = SimpleUploadedFile(
            "test.log",
            file_content,
            content_type="text/plain"
        )

        response = self.client.post(
            reverse("log_upload"),
            {"file": uploaded_file}
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(Log.objects.count(), 4)

        self.assertEqual(
            Log.objects.filter(level="INFO").count(),
            2
        )

        self.assertEqual(
            Log.objects.filter(level="WARNING").count(),
            1
        )

        self.assertEqual(
            Log.objects.filter(level="ERROR").count(),
            1
        )

        # ログ本文の発生日時が保存されていることを確認
        uploaded_log = Log.objects.get(
            message__contains="Database connection failed"
        )

        self.assertIsNotNone(uploaded_log.occurred_at)

        self.assertEqual(
            uploaded_log.occurred_at,
            timezone.make_aware(
                datetime(2026, 12, 9, 10, 2, 0),
                timezone=ZoneInfo("Asia/Tokyo")
            )
        )

    def test_log_upload_cp932(self):
        file_content = (
            "2026-12-24 10:00:00 INFO アプリケーションが起動しました\n"
        ).encode("cp932")

        uploaded_file = SimpleUploadedFile(
            "cp932.log",
            file_content,
            content_type="text/plain"
        )

        response = self.client.post(
            reverse("log_upload"),
            {"file": uploaded_file}
        )

        self.assertEqual(response.status_code, 200)

        self.assertTrue(
            Log.objects.filter(
                message__contains="アプリケーションが起動しました"
            ).exists()
        )

    def test_log_upload_utf8_bom(self):
        file_content = (
            "2026-12-24 10:00:00 INFO アプリケーションが起動しました\n"
        ).encode("utf-8-sig")

        uploaded_file = SimpleUploadedFile(
            "bom.log",
            file_content,
            content_type="text/plain"
        )

        response = self.client.post(
            reverse("log_upload"),
            {"file": uploaded_file}
        )

        self.assertEqual(response.status_code, 200)

        self.assertTrue(
            Log.objects.filter(
                message__contains="アプリケーションが起動しました"
            ).exists()
        )        

    def test_log_upload_without_valid_logs(self):
        uploaded_file = SimpleUploadedFile(
            "invalid.log",
            b"This is an invalid log format",
            content_type="text/plain"
        )

        response = self.client.post(
            reverse("log_upload"),
            {"file": uploaded_file}
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "logs/upload.html")
        self.assertEqual(Log.objects.count(), 1)
        self.assertContains(
            response,
            "有効なログデータが見つかりませんでした。"
        )

    def test_log_upload_saves_multiple_logs(self):
        uploaded_file = SimpleUploadedFile(
            "multiple.log",
            (
                b"2026-12-09 10:00:00 INFO Application started\n"
                b"2026-12-09 10:01:00 WARNING High memory usage\n"
                b"2026-12-09 10:02:00 ERROR Database connection failed\n"
            ),
            content_type="text/plain"
        )

        response = self.client.post(
            reverse("log_upload"),
            {"file": uploaded_file}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(Log.objects.count(), 4)
        self.assertEqual(
            Log.objects.filter(level="INFO").count(),
            2
        )
        self.assertEqual(
            Log.objects.filter(level="WARNING").count(),
            1
        )
        self.assertEqual(
            Log.objects.filter(level="ERROR").count(),
            1
        )

    def test_log_upload_saves_categories(self):
        # setUp()で作成されたログを削除
        self.log.delete()

        uploaded_file = SimpleUploadedFile(
            "category_test.log",
            (
                b"2026-12-18 10:00:00 INFO MySQL connection established\n"
                b"2026-12-18 10:01:00 ERROR Authentication failed\n"
                b"2026-12-18 10:02:00 WARNING Network timeout\n"
                b"2026-12-18 10:03:00 ERROR File not found\n"
                b"2026-12-18 10:04:00 INFO Application started\n"
            ),
            content_type="text/plain"
        )

        response = self.client.post(
            reverse("log_upload"),
            {"file": uploaded_file}
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            Log.objects.filter(category="DATABASE").count(),
            1
        )

        self.assertEqual(
            Log.objects.filter(category="AUTH").count(),
            1
        )

        self.assertEqual(
            Log.objects.filter(category="NETWORK").count(),
            1
        )

        self.assertEqual(
            Log.objects.filter(category="FILE").count(),
            1
        )

        self.assertEqual(
            Log.objects.filter(category="OTHER").count(),
            1
        )

    def test_duplicate_file_upload_is_rejected(self):
        content = (
            "2026-12-09 10:00:00 INFO Application started\n"
        )

        first_response = self.client.post(
            reverse("log_upload"),
            {
                "file": SimpleUploadedFile(
                    "test.log",
                    content.encode("utf-8"),
                    content_type="text/plain"
                )
            }
        )

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(Log.objects.count(), 2)
        self.assertEqual(LogUpload.objects.count(), 1)

        second_response = self.client.post(
            reverse("log_upload"),
            {
                "file": SimpleUploadedFile(
                    "test.log",
                    content.encode("utf-8"),
                    content_type="text/plain"
                )
            }
        )

        self.assertEqual(second_response.status_code, 200)
        self.assertContains(
            second_response,
            "このファイルは既にアップロードされています。"
        )

        self.assertEqual(Log.objects.count(), 2)
        self.assertEqual(LogUpload.objects.count(), 1)

    def test_same_file_can_be_uploaded_by_different_users(self):
        content = (
            "2026-12-09 10:00:00 INFO Application started\n"
        )

        # ユーザーAがアップロード
        first_response = self.client.post(
            reverse("log_upload"),
            {
                "file": SimpleUploadedFile(
                    "test.log",
                    content.encode("utf-8"),
                    content_type="text/plain"
                )
            }
        )

        self.assertEqual(first_response.status_code, 200)

        # ユーザーBを作成
        other_user = User.objects.create_user(
            username="otheruser",
            password="otherpassword123"
        )

        # ユーザーBでログイン
        self.client.force_login(other_user)

        # 同じファイルをアップロード
        second_response = self.client.post(
            reverse("log_upload"),
            {
                "file": SimpleUploadedFile(
                    "test.log",
                    content.encode("utf-8"),
                    content_type="text/plain"
                )
            }
        )

        self.assertEqual(second_response.status_code, 200)

        # 2人分のアップロード履歴が保存されていること
        self.assertEqual(LogUpload.objects.count(), 2)

        # 2人分のログが保存されていること
        self.assertEqual(Log.objects.count(), 3)

        # ユーザーAとユーザーBの履歴が存在すること
        self.assertEqual(
            LogUpload.objects.filter(user=self.user).count(),
            1
        )

        self.assertEqual(
            LogUpload.objects.filter(user=other_user).count(),
            1
        )


    def test_duplicate_content_with_different_filename_is_rejected(self):
        content = (
            "2026-12-09 10:00:00 INFO Application started\n"
        )

        first_response = self.client.post(
            reverse("log_upload"),
            {
                "file": SimpleUploadedFile(
                    "test1.log",
                    content.encode("utf-8"),
                    content_type="text/plain"
                )
            }
        )

        self.assertEqual(first_response.status_code, 200)

        second_response = self.client.post(
            reverse("log_upload"),
            {
                "file": SimpleUploadedFile(
                    "test2.log",
                    content.encode("utf-8"),
                    content_type="text/plain"
                )
            }
        )

        self.assertEqual(second_response.status_code, 200)

        self.assertContains(
            second_response,
            "このファイルは既にアップロードされています。"
        )

        self.assertEqual(LogUpload.objects.count(), 1)
        self.assertEqual(Log.objects.count(), 2)
        
    def test_same_filename_with_different_content_is_allowed(self):
        first_content = (
            "2026-12-09 10:00:00 INFO Application started\n"
        )

        second_content = (
            "2026-12-09 11:00:00 ERROR Database connection failed\n"
        )

        first_response = self.client.post(
            reverse("log_upload"),
            {
                "file": SimpleUploadedFile(
                    "test.log",
                    first_content.encode("utf-8"),
                    content_type="text/plain"
                )
            }
        )

        self.assertEqual(first_response.status_code, 200)

        second_response = self.client.post(
            reverse("log_upload"),
            {
                "file": SimpleUploadedFile(
                    "test.log",
                    second_content.encode("utf-8"),
                    content_type="text/plain"
                )
            }
        )

        self.assertEqual(second_response.status_code, 200)

        self.assertNotContains(
            second_response,
            "このファイルは既にアップロードされています。"
        )

        self.assertEqual(LogUpload.objects.count(), 2)
        self.assertEqual(Log.objects.count(), 3)
    
    def test_log_upload_list(self):
        LogUpload.objects.create(
            user=self.user,
            file_hash="a" * 64,
            file_name="history.log"
        )

        response = self.client.get(
            reverse("log_upload_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "logs/upload_list.html")
        self.assertContains(response, "history.log")
        self.assertContains(response, "アップロード日時")

    def test_log_upload_list_empty(self):
        response = self.client.get(
            reverse("log_upload_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "アップロード履歴はありません。"
        )

    def test_log_upload_list_pagination(self):
        for i in range(25):
            LogUpload.objects.create(
                user=self.user,
                file_hash=f"{i:064d}",
                file_name=f"history_{i}.log"
            )

        # 1ページ目を確認
        response = self.client.get(
            reverse("log_upload_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["uploads"]), 20)
        self.assertEqual(
            response.context["page_obj"].paginator.num_pages,
            2
        )

        # 2ページ目を確認
        response = self.client.get(
            reverse("log_upload_list"),
            {"page": 2}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["uploads"]), 5)
        self.assertEqual(response.context["page_obj"].number, 2)

    def test_log_error_list(self):
        # ERRORログを作成
        Log.objects.create(
            user=self.user,
            level="ERROR",
            message="Database connection failed"
        )

        # WARNINGログを作成
        Log.objects.create(
            user=self.user,
            level="WARNING",
            message="High memory usage"
        )

        response = self.client.get(
            reverse("log_error_list")
        )

        # 正常に表示されること
        self.assertEqual(response.status_code, 200)

        # ERRORログだけが表示されること
        self.assertContains(
            response,
            "Database connection failed"
        )

        self.assertNotContains(
            response,
            "High memory usage"
        )

        # ERRORログの件数が正しいこと
        self.assertEqual(
            response.context["total_count"],
            1
        )

    def test_log_error_list_search(self):
        Log.objects.create(
            user=self.user,
            level="ERROR",
            message="Database connection failed"
        )

        Log.objects.create(
            user=self.user,
            level="ERROR",
            message="File not found"
        )

        response = self.client.get(
            reverse("log_error_list"),
            {"q": "Database"}
        )

        self.assertEqual(response.status_code, 200)

        self.assertContains(
            response,
            "Database connection failed"
        )

        self.assertNotContains(
            response,
            "File not found"
        )

        self.assertEqual(
            response.context["total_count"],
            1
        )

    def test_log_error_message_counts(self):
        Log.objects.create(
            user=self.user,
            level="ERROR",
            message="Database connection failed"
        )

        Log.objects.create(
            user=self.user,
            level="ERROR",
            message="Database connection failed"
        )

        Log.objects.create(
            user=self.user,
            level="ERROR",
            message="File not found"
        )

        response = self.client.get(
            reverse("log_error_list")
        )

        self.assertEqual(response.status_code, 200)

        counts = {
            item["message"]: item["count"]
            for item in response.context["error_message_counts"]
        }

        self.assertEqual(
            counts["Database connection failed"],
            2
        )

        self.assertEqual(
            counts["File not found"],
            1
        )

    def test_log_error_daily_counts(self):
        # 現在の日付を取得
        today = timezone.now()

        # 昨日の日付を取得
        yesterday = today - timedelta(days=1)

        # ERRORログを3件作成
        for i in range(2):
            log = Log.objects.create(
                user=self.user,
                level="ERROR",
                message="Database connection failed"
            )

            Log.objects.filter(pk=log.pk).update(
                created_at=today
            )

        log = Log.objects.create(
            user=self.user,
            level="ERROR",
            message="File not found"
        )

        Log.objects.filter(pk=log.pk).update(
            created_at=yesterday
        )

        response = self.client.get(
            reverse("log_error_list")
        )

        self.assertEqual(response.status_code, 200)

        # 日付別の集計結果を取得
        daily_labels = response.context["daily_error_labels"]
        daily_data = response.context["daily_error_data"]

        # 2日分のデータがあること
        self.assertEqual(len(daily_labels), 2)
        self.assertEqual(len(daily_data), 2)

        # ERRORログの合計が3件であること
        self.assertEqual(sum(daily_data), 3)

        # 昨日の件数が1件であること
        self.assertEqual(daily_data[0], 1)

        # 今日の件数が2件であること
        self.assertEqual(daily_data[1], 2)
    
    def test_log_upload_list_search_by_filename(self):
        LogUpload.objects.create(
            user=self.user,
            file_hash="a" * 64,
            file_name="app.log"
        )

        LogUpload.objects.create(
            user=self.user,
            file_hash="b" * 64,
            file_name="error.log"
        )

        response = self.client.get(
            reverse("log_upload_list"),
            {"q": "error"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "error.log")
        self.assertNotContains(response, "app.log")

    def test_log_upload_list_search_no_results(self):
        LogUpload.objects.create(
            user=self.user,
            file_hash="a" * 64,
            file_name="app.log"
        )

        response = self.client.get(
            reverse("log_upload_list"),
            {"q": "error"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "アップロード履歴はありません。"
        )

    def test_log_upload_list_search_preserves_keyword(self):
        response = self.client.get(
            reverse("log_upload_list"),
            {"q": "error"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["keyword"],
            "error"
        )
        self.assertContains(
            response,
            'value="error"'
        )

    def test_log_upload_detail(self):
        upload = LogUpload.objects.create(
            user=self.user,
            file_hash="a" * 64,
            file_name="test.log"
        )

        Log.objects.create(
            user=self.user,
            level="INFO",
            message="Application started",
            upload=upload
        )

        response = self.client.get(
            reverse("log_upload_detail", kwargs={"pk": upload.pk})
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "logs/upload_detail.html")
        self.assertContains(response, "test.log")
        self.assertContains(response, "Application started")

    def test_log_upload_detail_counts(self):
        upload = LogUpload.objects.create(
            user=self.user,
            file_hash="b" * 64,
            file_name="count_test.log"
        )

        Log.objects.create(
            user=self.user,
            level="INFO",
            message="Info log",
            upload=upload
        )

        Log.objects.create(
            user=self.user,
            level="INFO",
            message="Another info log",
            upload=upload
        )

        Log.objects.create(
            user=self.user,
            level="WARNING",
            message="Warning log",
            upload=upload
        )

        Log.objects.create(
            user=self.user,
            level="ERROR",
            message="Error log",
            upload=upload
        )

        response = self.client.get(
            reverse("log_upload_detail", kwargs={"pk": upload.pk})
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_count"], 4)
        self.assertEqual(response.context["info_count"], 2)
        self.assertEqual(response.context["warning_count"], 1)
        self.assertEqual(response.context["error_count"], 1)

    def test_log_upload_detail_pagination(self):
        upload = LogUpload.objects.create(
            user=self.user,
            file_hash="c" * 64,
            file_name="pagination_test.log"
        )

        for i in range(25):
            Log.objects.create(
                user=self.user,
                level="INFO",
                message=f"Test log {i}",
                upload=upload
            )

        response = self.client.get(
            reverse("log_upload_detail", kwargs={"pk": upload.pk})
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["logs"]), 20)
        self.assertEqual(
            response.context["page_obj"].paginator.num_pages,
            2
        )

    def test_log_upload_detail_pagination_second_page(self):
        upload = LogUpload.objects.create(
            user=self.user,
            file_hash="d" * 64,
            file_name="pagination_test.log"
        )

        for i in range(25):
            Log.objects.create(
                user=self.user,
                level="INFO",
                message=f"Test log {i}",
                upload=upload
            )

        response = self.client.get(
            reverse("log_upload_detail", kwargs={"pk": upload.pk}),
            {"page": 2}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["logs"]), 5)
        self.assertEqual(response.context["page_obj"].number, 2)
    

    def test_log_export_csv(self):
        # setUp()で作成されたログを削除
        self.log.delete()

        # テスト用ログを作成
        Log.objects.create(
            user=self.user,
            level="INFO",
            message="Application started"
        )

        Log.objects.create(
            user=self.user,
            level="ERROR",
            message="Database connection failed"
        )

        # CSV出力URLにアクセス
        response = self.client.get(
            reverse("log_export_csv")
        )

        # HTTPステータスを確認
        self.assertEqual(response.status_code, 200)

        # CSV形式で返されているか確認
        self.assertEqual(
            response["Content-Type"],
            "text/csv; charset=utf-8"
        )

        # CSVの内容を取得
        content = response.content.decode("utf-8-sig")

        reader = csv.reader(io.StringIO(content))
        rows = list(reader)

        # ヘッダーを確認
        self.assertEqual(
            rows[0],
            ["ID", "ログレベル", "カテゴリー", "メッセージ", "登録日時"]
        )

        # ログが2件出力されているか確認
        self.assertEqual(len(rows), 3)

        # ログの内容を確認
        self.assertIn("Application started", content)
        self.assertIn("Database connection failed", content)

    def test_log_export_csv_with_level_filter(self):
        # setUp()で作成されたログを削除
        self.log.delete()

        # テスト用ログを作成
        Log.objects.create(
            user=self.user,
            level="INFO",
            message="Application started"
        )

        Log.objects.create(
            user=self.user,
            level="ERROR",
            message="Database connection failed"
        )

        # ERRORだけを指定してCSV出力
        response = self.client.get(
            reverse("log_export_csv"),
            {"level": "ERROR"}
        )

        content = response.content.decode("utf-8-sig")

        # ERRORログだけが含まれることを確認
        self.assertIn("Database connection failed", content)
        self.assertNotIn("Application started", content)

    def test_log_export_csv_exports_all_matching_logs(self):
        # setUp()で作成されたログを削除
        self.log.delete()

        # 25件のINFOログを作成
        for i in range(25):
            Log.objects.create(
                user=self.user,
                level="INFO",
                message=f"Test log {i}"
            )

        # CSV出力
        response = self.client.get(
            reverse("log_export_csv")
        )

        content = response.content.decode("utf-8-sig")

        reader = csv.reader(io.StringIO(content))
        rows = list(reader)

        # ヘッダー1行 + ログ25件
        self.assertEqual(len(rows), 26)

class LogParserTests(TestCase):

    def test_parse_log_content(self):
        content = (
            "2026-12-09 10:00:00 INFO Application started\n"
            "2026-12-09 10:01:00 WARNING High memory usage\n"
            "2026-12-09 10:02:00 ERROR Database connection failed\n"
        )

        result = parse_log_content(content)

        self.assertEqual(len(result), 3)

        self.assertEqual(result[0][0], "INFO")
        self.assertEqual(result[1][0], "WARNING")
        self.assertEqual(result[2][0], "ERROR")

    def test_parse_log_content_ignores_invalid_lines(self):
        content = (
            "2026-12-09 10:00:00 INFO Application started\n"
            "This is an invalid log line\n"
            "2026-12-09 10:02:00 ERROR Database connection failed\n"
        )

        result = parse_log_content(content)

        self.assertEqual(len(result), 2)

    def test_parse_log_content_django_format(self):
        content = (
            "2026-12-19 11:34:29,084 ERROR logs.views Database connection failed\n"
            "2026-12-20 04:50:00,485 INFO django Application started\n"
        )

        result = parse_log_content(content)

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0][0], "ERROR")
        self.assertEqual(result[1][0], "INFO")

    def test_parse_log_content_ignores_log_level_in_message(self):
        content = (
            "2026-12-19 11:34:29 INFO Application ERROR occurred\n"
        )

        result = parse_log_content(content)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0][0], "INFO")

    def test_parse_log_timestamp(self):
        line = "2026-12-19 09:02:00 ERROR Database connection failed"

        result = parse_log_timestamp(line)

        self.assertIsNotNone(result)
        self.assertEqual(
            result,
            timezone.make_aware(
                datetime(2026, 12, 19, 9, 2, 0),
                timezone=ZoneInfo("Asia/Tokyo")
            )
        )

    def test_parse_log_timestamp_django_format(self):
        line = "2026-12-19 11:34:29,084 ERROR logs.views Database connection failed"

        result = parse_log_timestamp(line)

        self.assertIsNotNone(result)
        self.assertEqual(
            result,
            timezone.make_aware(
                datetime(2026, 12, 19, 11, 34, 29, 84000),
                timezone=ZoneInfo("Asia/Tokyo")
            )
        )

    def test_parse_log_timestamp_invalid_date(self):
        line = "2026-13-40 25:70:90 ERROR Database connection failed"

        result = parse_log_timestamp(line)

        self.assertIsNone(result)

    def test_parse_log_timestamp_without_date(self):
        line = "ERROR Database connection failed"

        result = parse_log_timestamp(line)

        self.assertIsNone(result)


class LogUploadFormTests(TestCase):

    def test_empty_file_is_invalid(self):
        uploaded_file = SimpleUploadedFile(
            "empty.log",
            b"",
            content_type="text/plain"
        )

        form = LogUploadForm(
            data={},
            files={"file": uploaded_file}
        )

        self.assertFalse(form.is_valid())
        self.assertIn("file", form.errors)

    def test_normal_file_is_valid(self):
        uploaded_file = SimpleUploadedFile(
            "test.log",
            b"2026-12-09 10:00:00 INFO Application started",
            content_type="text/plain"
        )

        form = LogUploadForm(
            data={},
            files={"file": uploaded_file}
        )

        self.assertTrue(form.is_valid())


    def test_invalid_encoding_file_is_invalid(self):
        uploaded_file = SimpleUploadedFile(
            "invalid.log",
            b"\x81",
            content_type="text/plain"
        )

        form = LogUploadForm(
            data={},
            files={"file": uploaded_file}
        )

        self.assertFalse(form.is_valid())
        self.assertIn("file", form.errors)

    def test_utf8_bom_file_is_valid(self):
        uploaded_file = SimpleUploadedFile(
            "bom.log",
            "アプリケーションが起動しました".encode("utf-8-sig"),
            content_type="text/plain"
        )

        form = LogUploadForm(
            data={},
            files={"file": uploaded_file}
        )

        self.assertTrue(form.is_valid())

    def test_cp932_file_is_valid(self):
        uploaded_file = SimpleUploadedFile(
            "cp932.log",
            "アプリケーションが起動しました".encode("cp932"),
            content_type="text/plain"
        )

        form = LogUploadForm(
            data={},
            files={"file": uploaded_file}
        )

        self.assertTrue(form.is_valid())

    def test_large_file_is_invalid(self):
        uploaded_file = SimpleUploadedFile(
            "large.log",
            b"A" * (5 * 1024 * 1024 + 1),
            content_type="text/plain"
        )

        form = LogUploadForm(
            data={},
            files={"file": uploaded_file}
        )

        self.assertFalse(form.is_valid())
        self.assertIn("file", form.errors)
    def test_txt_file_is_valid(self):
        uploaded_file = SimpleUploadedFile(
            "test.txt",
            b"2026-12-20 10:00:00 INFO Application started",
            content_type="text/plain"
        )

        form = LogUploadForm(
            data={},
            files={"file": uploaded_file}
        )

        self.assertTrue(form.is_valid())

    def test_csv_file_is_invalid(self):
        uploaded_file = SimpleUploadedFile(
            "test.csv",
            b"2026-12-20 10:00:00 INFO Application started",
            content_type="text/csv"
        )

        form = LogUploadForm(
            data={},
            files={"file": uploaded_file}
        )

        self.assertFalse(form.is_valid())
        self.assertIn("file", form.errors)


class DecodeLogContentTests(TestCase):

    def test_utf8_encoding(self):
        content = "Application started".encode("utf-8")

        result = decode_log_content(content)

        self.assertEqual(result, "Application started")

    def test_utf8_bom_encoding(self):
        content = "Application started".encode("utf-8-sig")

        result = decode_log_content(content)

        self.assertEqual(result, "Application started")

    def test_cp932_encoding(self):
        original_text = "アプリケーションが起動しました"
        content = original_text.encode("cp932")

        result = decode_log_content(content)

        self.assertEqual(result, original_text)

    def test_invalid_encoding(self):
        content = b"\x81"

        with self.assertRaises(ValueError):
            decode_log_content(content)


class LogCategoryTests(TestCase):

    def test_database_category(self):
        result = classify_log_message(
            "MySQL connection failed"
        )
        self.assertEqual(result, "DATABASE")

    def test_auth_category(self):
        result = classify_log_message(
            "Authentication failed"
        )
        self.assertEqual(result, "AUTH")

    def test_network_category(self):
        result = classify_log_message(
            "Network timeout"
        )
        self.assertEqual(result, "NETWORK")

    def test_file_category(self):
        result = classify_log_message(
            "File not found"
        )
        self.assertEqual(result, "FILE")

    def test_other_category(self):
        result = classify_log_message(
            "Something happened"
        )
        self.assertEqual(result, "OTHER")

class LogEditFormTests(TestCase):

    def test_normal_message_is_valid(self):
        form = LogEditForm(
            data={
                "level": "INFO",
                "message": "Application started"
            }
        )

        self.assertTrue(form.is_valid())

    def test_empty_message_is_invalid(self):
        form = LogEditForm(
            data={
                "level": "INFO",
                "message": "     "
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn("message", form.errors)

    def test_too_long_message_is_invalid(self):
        form = LogEditForm(
            data={
                "level": "INFO",
                "message": "A" * 10001
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn("message", form.errors)

    def test_invalid_level_is_invalid(self):
        form = LogEditForm(
            data={
                "level": "INVALID",
                "message": "Application started"
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn("level", form.errors)


class LogCategoryFilterTests(TestCase):

    def setUp(self):
        # テスト用ユーザーを作成
        self.user = User.objects.create_user(
            username="testuser",
            password="testpassword123"
        )

        # テストクライアントをログイン状態にする
        self.client.force_login(self.user)

        # データベースカテゴリー
        self.database_log = Log.objects.create(
            user=self.user,
            level="ERROR",
            category="DATABASE",
            message="Database connection failed"
        )

        # 認証カテゴリー
        self.auth_log = Log.objects.create(
            user=self.user,
            level="ERROR",
            category="AUTH",
            message="Authentication failed"
        )

        # ネットワークカテゴリー
        self.network_log = Log.objects.create(
            user=self.user,
            level="WARNING",
            category="NETWORK",
            message="Network timeout"
        )

    def test_filter_by_category(self):
        response = self.client.get(
            reverse("log_list"),
            {"category": "DATABASE"}
        )

        self.assertEqual(response.status_code, 200)

        logs = response.context["logs"]

        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0].category, "DATABASE")

    def test_filter_by_category_and_level(self):
        response = self.client.get(
            reverse("log_list"),
            {
                "category": "DATABASE",
                "level": "ERROR"
            }
        )

        self.assertEqual(response.status_code, 200)

        logs = response.context["logs"]

        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0].category, "DATABASE")
        self.assertEqual(logs[0].level, "ERROR")

    def test_filter_by_category_level_and_keyword(self):
        response = self.client.get(
            reverse("log_list"),
            {
                "category": "DATABASE",
                "level": "ERROR",
                "q": "Database"
            }
        )

        self.assertEqual(response.status_code, 200)

        logs = response.context["logs"]

        # 条件に一致するログが1件だけであること
        self.assertEqual(len(logs), 1)

        # 取得したログがすべての検索条件に一致すること
        self.assertEqual(logs[0].category, "DATABASE")
        self.assertEqual(logs[0].level, "ERROR")
        self.assertIn("Database", logs[0].message)

    def test_without_category_shows_all_logs(self):
        response = self.client.get(
            reverse("log_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["logs"]), 3)

    def test_csv_export_includes_category(self):
        response = self.client.get(
            reverse("log_export_csv"),
            {"category": "DATABASE"}
        )

        self.assertEqual(response.status_code, 200)

        csv_content = response.content.decode("utf-8-sig")

        self.assertIn("カテゴリー", csv_content)
        self.assertIn("データベース", csv_content)
        self.assertIn("Database connection failed", csv_content)
        self.assertNotIn("Authentication failed", csv_content)
        self.assertNotIn("Network timeout", csv_content)

    def test_csv_export_with_multiple_filters(self):
        # 検索条件に一致しないログを追加

        # ログレベルが異なるログ
        Log.objects.create(
            user=self.user,
            level="WARNING",
            category="DATABASE",
            message="Database maintenance warning"
        )

        # キーワードが一致しないログ
        Log.objects.create(
            user=self.user,
            level="ERROR",
            category="DATABASE",
            message="Query failed"
        )

        # カテゴリーが異なるログ
        Log.objects.create(
            user=self.user,
            level="ERROR",
            category="AUTH",
            message="Database authentication failed"
        )

        # 3つの検索条件を指定してCSV出力
        response = self.client.get(
            reverse("log_export_csv"),
            {
                "category": "DATABASE",
                "level": "ERROR",
                "q": "Database"
            }
        )

        self.assertEqual(response.status_code, 200)

        csv_content = response.content.decode("utf-8-sig")

        # すべての条件に一致するログだけが出力されること
        self.assertIn("Database connection failed", csv_content)

        # 条件に一致しないログが出力されないこと
        self.assertNotIn("Database maintenance warning", csv_content)
        self.assertNotIn("Query failed", csv_content)
        self.assertNotIn("Database authentication failed", csv_content)

    def test_csv_export_with_invalid_start_date(self):
        response = self.client.get(
            reverse("log_export_csv"),
            {"start_date": "2026-02-30"}
        )

        self.assertEqual(response.status_code, 200)

        csv_content = response.content.decode("utf-8-sig")

        self.assertIn("Database connection failed", csv_content)

    def test_csv_export_with_invalid_end_date(self):
        response = self.client.get(
            reverse("log_export_csv"),
            {"end_date": "2026-02-30"}
        )

        self.assertEqual(response.status_code, 200)

        csv_content = response.content.decode("utf-8-sig")

        self.assertIn("Database connection failed", csv_content)


class LogPaginationTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser",
            password="testpassword123"
        )
        self.client.force_login(self.user)
 
        # DATABASE・ERRORのログを25件作成
        for i in range(25):
            Log.objects.create(
                user=self.user,
                level="ERROR",
                category="DATABASE",
                message=f"Database error {i}"
            )

        # AUTH・INFOのログを5件作成
        for i in range(5):
            Log.objects.create(
                user=self.user,
                level="INFO",
                category="AUTH",
                message=f"Authentication info {i}"
            )

    def test_first_page_shows_20_logs(self):
        response = self.client.get(
            reverse("log_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["logs"]), 20)
        self.assertEqual(response.context["page_obj"].number, 1)

    def test_second_page_shows_remaining_logs(self):
        response = self.client.get(
            reverse("log_list"),
            {"page": 2}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["logs"]), 10)
        self.assertEqual(response.context["page_obj"].number, 2)

    def test_category_filter_is_preserved_on_second_page(self):
        # DATABASEで検索した1ページ目を取得
        response = self.client.get(
            reverse("log_list"),
            {"category": "DATABASE"}
        )

        self.assertEqual(response.status_code, 200)

        # 2ページ目へのリンクにカテゴリー条件があるか確認
        self.assertContains(response, "category=DATABASE")

        # DATABASEの2ページ目を取得
        response = self.client.get(
            reverse("log_list"),
            {
                "category": "DATABASE",
                "page": 2
            }
        )

        logs = response.context["logs"]

        self.assertEqual(len(logs), 5)

        for log in logs:
            self.assertEqual(log.category, "DATABASE")

    def test_level_filter_is_preserved_on_second_page(self):
        # ERRORで検索した1ページ目を取得
        response = self.client.get(
            reverse("log_list"),
            {"level": "ERROR"}
        )

        self.assertEqual(response.status_code, 200)

        # 2ページ目へのリンクにログレベル条件があるか確認
        self.assertContains(response, "level=ERROR")

        # ERRORの2ページ目を取得
        response = self.client.get(
            reverse("log_list"),
            {
                "level": "ERROR",
                "page": 2
            }
        )

        logs = response.context["logs"]

        self.assertEqual(len(logs), 5)

        for log in logs:
            self.assertEqual(log.level, "ERROR")

    def test_keyword_filter_is_preserved_on_second_page(self):
        # Databaseで検索した1ページ目を取得
        response = self.client.get(
            reverse("log_list"),
            {"q": "Database"}
        )

        self.assertEqual(response.status_code, 200)

        # 2ページ目へのリンクにキーワード条件があるか確認
        self.assertContains(response, "q=Database")

        # Databaseの2ページ目を取得
        response = self.client.get(
            reverse("log_list"),
            {
                "q": "Database",
                "page": 2
            }
        )

        logs = response.context["logs"]

        self.assertEqual(len(logs), 5)

        for log in logs:
            self.assertIn("Database", log.message)

    def test_start_date_filter_is_preserved_on_second_page(self):
        start_date = (
            timezone.localdate() - timedelta(days=1)
        ).isoformat()

        # 開始日で検索した1ページ目を取得
        response = self.client.get(
            reverse("log_list"),
            {"start_date": start_date}
        )

        self.assertEqual(response.status_code, 200)

        # 2ページ目へのリンクに開始日条件があるか確認
        self.assertContains(response, f"start_date={start_date}")

        # 開始日の2ページ目を取得
        response = self.client.get(
            reverse("log_list"),
            {
                "start_date": start_date,
                "page": 2
            }
        )

        logs = response.context["logs"]

        self.assertEqual(len(logs), 10)

    def test_end_date_filter_is_preserved_on_second_page(self):
        end_date = (
            timezone.localdate() + timedelta(days=1)
        ).isoformat()

        # 終了日で検索した1ページ目を取得
        response = self.client.get(
            reverse("log_list"),
            {"end_date": end_date}
        )

        self.assertEqual(response.status_code, 200)

        # 2ページ目へのリンクに終了日条件があるか確認
        self.assertContains(response, f"end_date={end_date}")

        # 終了日の2ページ目を取得
        response = self.client.get(
            reverse("log_list"),
            {
                "end_date": end_date,
                "page": 2
            }
        )

        logs = response.context["logs"]

        self.assertEqual(len(logs), 10)

    def test_multiple_filters_are_preserved_on_second_page(self):
        start_date = (
            timezone.localdate() - timedelta(days=1)
        ).isoformat()

        end_date = (
            timezone.localdate() + timedelta(days=1)
        ).isoformat()

        filters = {
            "q": "Database",
            "level": "ERROR",
            "category": "DATABASE",
            "start_date": start_date,
            "end_date": end_date,
        }

        # 複数条件で検索した1ページ目を取得
        response = self.client.get(
            reverse("log_list"),
            filters
        )

        self.assertEqual(response.status_code, 200)

        # 2ページ目へのリンクにすべての条件があるか確認
        self.assertContains(response, "q=Database")
        self.assertContains(response, "level=ERROR")
        self.assertContains(response, "category=DATABASE")
        self.assertContains(response, f"start_date={start_date}")
        self.assertContains(response, f"end_date={end_date}")

        # 複数条件で検索した2ページ目を取得
        response = self.client.get(
            reverse("log_list"),
            {
                **filters,
                "page": 2
            }
        )

        logs = response.context["logs"]

        self.assertEqual(len(logs), 5)

        for log in logs:
            self.assertIn("Database", log.message)
            self.assertEqual(log.level, "ERROR")
            self.assertEqual(log.category, "DATABASE")


class AuthenticationTests(TestCase):

    def test_anonymous_user_is_redirected_from_log_list(self):
        # 未ログイン状態でログ一覧にアクセス
        response = self.client.get(reverse("log_list"))

        # ログイン画面にリダイレクトされることを確認
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

    def test_logged_in_user_can_access_log_list(self):
        # テスト用ユーザーを作成
        user = User.objects.create_user(
            username="auth_test_user",
            password="testpassword123"
        )

        # ログイン
        self.client.force_login(user)

        # ログ一覧にアクセス
        response = self.client.get(reverse("log_list"))

        # 正常に表示されることを確認
        self.assertEqual(response.status_code, 200)

    def test_user_is_redirected_after_logout(self):
        # テスト用ユーザーを作成
        user = User.objects.create_user(
            username="auth_test_user",
            password="testpassword123"
        )

        # ログイン
        self.client.force_login(user)

        # ログアウト
        response = self.client.post(reverse("logout"))

        # ログイン画面にリダイレクトされることを確認
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "/accounts/login/")

        # ログアウト後にログ一覧へアクセス
        response = self.client.get(reverse("log_list"))

        # 再びログイン画面にリダイレクトされることを確認
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)
    

    def test_register_get(self):
        # ユーザー登録画面にアクセス
        response = self.client.get(reverse("register"))

        # 正常に表示されることを確認
        self.assertEqual(response.status_code, 200)

        # signup.html が使用されていることを確認
        self.assertTemplateUsed(response, "registration/signup.html")

    def test_register_success(self):
        # ユーザー登録
        response = self.client.post(
            reverse("register"),
            {
                "username": "new_test_user",
                "password1": "TestPassword123!",
                "password2": "TestPassword123!",
            }
        )

        # ログイン画面にリダイレクトされることを確認
        self.assertRedirects(response, reverse("login"))

        # ユーザーがDBに保存されていることを確認
        self.assertTrue(
            User.objects.filter(username="new_test_user").exists()
        )

    def test_register_does_not_login(self):
        # ユーザー登録
        response = self.client.post(
            reverse("register"),
            {
                "username": "not_login_user",
                "password1": "TestPassword123!",
                "password2": "TestPassword123!",
            }
        )

        # ログイン画面へ移動することを確認
        self.assertRedirects(response, reverse("login"))

        # 登録後に自動ログインしていないことを確認
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_register_duplicate_username(self):
        # 既存ユーザーを作成
        User.objects.create_user(
            username="duplicate_user",
            password="TestPassword123!"
        )

        # 同じユーザー名で登録
        response = self.client.post(
            reverse("register"),
            {
                "username": "duplicate_user",
                "password1": "TestPassword123!",
                "password2": "TestPassword123!",
            }
        )

        # 登録画面に戻ることを確認
        self.assertEqual(response.status_code, 200)

        # フォームにエラーがあることを確認
        self.assertFalse(response.context["form"].is_valid())

        # 重複ユーザーが増えていないことを確認
        self.assertEqual(
            User.objects.filter(username="duplicate_user").count(),
            1
        )

    def test_register_password_mismatch(self):
        # 異なるパスワードで登録
        response = self.client.post(
            reverse("register"),
            {
                "username": "mismatch_user",
                "password1": "TestPassword123!",
                "password2": "DifferentPassword123!",
            }
        )

        # 登録画面に戻ることを確認
        self.assertEqual(response.status_code, 200)

        # フォームにエラーがあることを確認
        self.assertFalse(response.context["form"].is_valid())

        # ユーザーが登録されていないことを確認
        self.assertFalse(
            User.objects.filter(username="mismatch_user").exists()
        )
    
    def test_logged_in_user_cannot_access_register(self):
        # テスト用ユーザーを作成
        user = User.objects.create_user(
            username="register_auth_user",
            password="testpassword123"
        )

        # ログイン
        self.client.force_login(user)

        # ユーザー登録画面にアクセス
        response = self.client.get(reverse("register"))

        # ログ一覧画面へリダイレクトされることを確認
        self.assertRedirects(response, reverse("log_list"))

    def test_password_change_get(self):
        # テスト用ユーザーを作成
        user = User.objects.create_user(
            username="password_change_user",
            password="TestPassword123!"
        )

        # ログイン
        self.client.force_login(user)

        # パスワード変更画面にアクセス
        response = self.client.get(reverse("password_change"))

        # 正常に表示されることを確認
        self.assertEqual(response.status_code, 200)

        # パスワード変更画面が使用されていることを確認
        self.assertTemplateUsed(
            response,
            "registration/password_change.html"
        )

    def test_password_change_success(self):
        # テスト用ユーザーを作成
        user = User.objects.create_user(
            username="password_success_user",
            password="TestPassword123!"
        )

        # ログイン
        self.client.force_login(user)

        # パスワード変更
        response = self.client.post(
            reverse("password_change"),
            {
                "old_password": "TestPassword123!",
                "new_password1": "NewPassword456!",
                "new_password2": "NewPassword456!",
            }
        )

        # 変更完了画面へ移動することを確認
        self.assertRedirects(
            response,
            reverse("password_change_done")
        )

        # 新しいパスワードで認証できることを確認
        user.refresh_from_db()
        self.assertTrue(
            user.check_password("NewPassword456!")
        )

        # 古いパスワードでは認証できないことを確認
        self.assertFalse(
            user.check_password("TestPassword123!")
        )

        # ログイン状態が維持されていることを確認
        self.assertIn("_auth_user_id", self.client.session)

    def test_password_change_wrong_old_password(self):
        # テスト用ユーザーを作成
        user = User.objects.create_user(
            username="password_wrong_old_user",
            password="TestPassword123!"
        )

        # ログイン
        self.client.force_login(user)

        # 間違った現在のパスワードで変更
        response = self.client.post(
            reverse("password_change"),
            {
                "old_password": "WrongPassword123!",
                "new_password1": "NewPassword456!",
                "new_password2": "NewPassword456!",
            }
        )

        # 変更画面に戻ることを確認
        self.assertEqual(response.status_code, 200)

        # 現在のパスワードが変更されていないことを確認
        user.refresh_from_db()
        self.assertTrue(
            user.check_password("TestPassword123!")
        )

    def test_password_change_password_mismatch(self):
        # テスト用ユーザーを作成
        user = User.objects.create_user(
            username="password_mismatch_user",
            password="TestPassword123!"
        )

        # ログイン
        self.client.force_login(user)

        # 異なる新しいパスワードを入力
        response = self.client.post(
            reverse("password_change"),
            {
                "old_password": "TestPassword123!",
                "new_password1": "NewPassword456!",
                "new_password2": "DifferentPassword789!",
            }
        )

        # 変更画面に戻ることを確認
        self.assertEqual(response.status_code, 200)

        # パスワードが変更されていないことを確認
        user.refresh_from_db()
        self.assertTrue(
            user.check_password("TestPassword123!")
        )

    def test_anonymous_user_cannot_access_password_change(self):
        # 未ログイン状態でパスワード変更画面にアクセス
        response = self.client.get(reverse("password_change"))

        # ログイン画面へリダイレクトされることを確認
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

    def test_password_change_done_uses_custom_template(self):
        # テスト用ユーザーを作成
        user = User.objects.create_user(
            username="password_done_user",
            password="TestPassword123!"
        )

        # ログイン
        self.client.force_login(user)

        # パスワード変更完了画面にアクセス
        response = self.client.get(reverse("password_change_done"))

        # 正常に表示されることを確認
        self.assertEqual(response.status_code, 200)

        # 独自の完了画面が使用されていることを確認
        self.assertTemplateUsed(
            response,
            "registration/password_change_done.html"
        )

    def test_account_delete_get(self):
        # テスト用ユーザーを作成
        user = User.objects.create_user(
            username="delete_get_user",
            password="TestPassword123!"
        )

        # ログイン
        self.client.force_login(user)

        # アカウント削除画面にアクセス
        response = self.client.get(reverse("account_delete"))

        # 正常に表示されることを確認
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(
            response,
            "registration/account_delete.html"
        )

    def test_account_delete_success(self):
        # テスト用ユーザーを作成
        user = User.objects.create_user(
            username="delete_success_user",
            password="TestPassword123!"
        )

        # ログイン
        self.client.force_login(user)

        # 正しいパスワードで削除
        response = self.client.post(
            reverse("account_delete"),
            {
                "password": "TestPassword123!",
            }
        )

        # ログイン画面へ移動することを確認
        self.assertRedirects(response, reverse("login"))

        # ユーザーが削除されていることを確認
        self.assertFalse(
            User.objects.filter(pk=user.pk).exists()
        )

        # ログアウト状態になっていることを確認
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_last_admin_cannot_delete_own_account(self):
        # 管理者を1人だけ作成
        admin = User.objects.create_user(
            username="last_admin",
            password="TestPassword123!",
            is_staff=True
        )

        # 管理者でログイン
        self.client.force_login(admin)

        # 自分自身のアカウント削除を試みる
        response = self.client.post(
            reverse("account_delete"),
            {
                "password": "TestPassword123!",
            }
        )

        # 削除画面にとどまることを確認
        self.assertEqual(response.status_code, 200)

        # エラーメッセージを確認
        self.assertContains(
            response,
            "最後の管理者は削除できません。"
        )

        # 管理者が削除されていないことを確認
        self.assertTrue(
            User.objects.filter(pk=admin.pk).exists()
        )

        # ログイン状態が維持されていることを確認
        self.assertIn("_auth_user_id", self.client.session)

    def test_admin_can_delete_own_account_when_another_admin_exists(self):
        # 管理者Aを作成
        admin_a = User.objects.create_user(
            username="admin_a",
            password="TestPassword123!",
            is_staff=True
        )

        # 管理者Bを作成
        admin_b = User.objects.create_user(
            username="admin_b",
            password="TestPassword123!",
            is_staff=True
        )

        # 管理者Aでログイン
        self.client.force_login(admin_a)

        # 自分自身のアカウントを削除
        response = self.client.post(
            reverse("account_delete"),
            {
                "password": "TestPassword123!",
            }
        )

        # ログイン画面へ移動することを確認
        self.assertRedirects(response, reverse("login"))

        # 管理者Aが削除されていることを確認
        self.assertFalse(
            User.objects.filter(pk=admin_a.pk).exists()
        )

        # 管理者Bが残っていることを確認
        self.assertTrue(
            User.objects.filter(pk=admin_b.pk).exists()
        )

        # ログアウト状態になっていることを確認
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_account_delete_wrong_password(self):
        # テスト用ユーザーを作成
        user = User.objects.create_user(
            username="delete_wrong_password_user",
            password="TestPassword123!"
        )

        # ログイン
        self.client.force_login(user)

        # 間違ったパスワードで削除
        response = self.client.post(
            reverse("account_delete"),
            {
                "password": "WrongPassword123!",
            }
        )

        # 削除画面に戻ることを確認
        self.assertEqual(response.status_code, 200)

        # エラーメッセージを確認
        self.assertContains(
            response,
            "パスワードが正しくありません。"
        )

        # ユーザーが削除されていないことを確認
        self.assertTrue(
            User.objects.filter(pk=user.pk).exists()
        )

    def test_anonymous_user_cannot_access_account_delete(self):
        # 未ログイン状態で削除画面にアクセス
        response = self.client.get(reverse("account_delete"))

        # ログイン画面へリダイレクトされることを確認
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

    def test_account_delete_preserves_own_data(self):
        # 削除対象ユーザーを作成
        user = User.objects.create_user(
            username="delete_cascade_user",
            password="TestPassword123!"
        )

        # 別ユーザーを作成
        other_user = User.objects.create_user(
            username="delete_other_user",
            password="TestPassword123!"
        )

        # 削除対象ユーザーのアップロード履歴
        upload = LogUpload.objects.create(
            user=user,
            file_hash="a" * 64,
            file_name="delete_test.log"
        )

        # 削除対象ユーザーのログ
        log = Log.objects.create(
            user=user,
            upload=upload,
            level="INFO",
            category="OTHER",
            message="削除対象のログ"
        )

        # 別ユーザーのアップロード履歴
        other_upload = LogUpload.objects.create(
            user=other_user,
            file_hash="b" * 64,
            file_name="other_test.log"
        )

        # 別ユーザーのログ
        other_log = Log.objects.create(
            user=other_user,
            upload=other_upload,
            level="INFO",
            category="OTHER",
            message="別ユーザーのログ"
        )

        # 削除対象ユーザーでログイン
        self.client.force_login(user)

        # アカウント削除
        response = self.client.post(
            reverse("account_delete"),
            {
                "password": "TestPassword123!",
            }
        )

        # ログイン画面へ移動することを確認
        self.assertRedirects(response, reverse("login"))

        # 削除対象ユーザーのデータが消えていることを確認
        self.assertTrue(
            Log.objects.filter(pk=log.pk).exists()
        )

        # ログのユーザーIDがNULLになっていることを確認
        log.refresh_from_db()
        self.assertIsNone(log.user_id)

        # 削除対象ユーザーのアップロード履歴が残っていることを確認
        self.assertTrue(
            LogUpload.objects.filter(pk=upload.pk).exists()
        )

        # アップロード履歴のユーザーIDがNULLになっていることを確認
        upload.refresh_from_db()
        self.assertIsNone(upload.user_id)

        # 別ユーザーのデータが残っていることを確認
        self.assertTrue(
            Log.objects.filter(pk=other_log.pk).exists()
        )
        self.assertTrue(
            LogUpload.objects.filter(pk=other_upload.pk).exists()
        )


class AdminUserManagementTests(TestCase):

    def setUp(self):
        # 管理者ユーザーを作成
        self.admin = User.objects.create_user(
            username="admin",
            password="TestPassword123!",
            is_staff=True
        )

        # 一般ユーザーを作成
        self.user = User.objects.create_user(
            username="normaluser",
            password="TestPassword123!"
        )

    def test_anonymous_user_is_redirected_from_admin_user_list(self):
        # 未ログイン状態でユーザー一覧にアクセス
        response = self.client.get(
            reverse("admin_user_list")
        )

        # ログイン画面へリダイレクトされることを確認
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

    def test_normal_user_cannot_access_admin_user_list(self):
        # 一般ユーザーでログイン
        self.client.force_login(self.user)

        # 管理者専用一覧にアクセス
        response = self.client.get(
            reverse("admin_user_list")
        )

        # アクセス拒否されることを確認
        self.assertEqual(response.status_code, 403)

    def test_admin_user_can_access_admin_user_list(self):
        # 管理者でログイン
        self.client.force_login(self.admin)

        # 管理者専用一覧にアクセス
        response = self.client.get(
            reverse("admin_user_list")
        )

        # 正常に表示されることを確認
        self.assertEqual(response.status_code, 200)

    def test_normal_user_cannot_delete_other_user(self):
        # 一般ユーザーでログイン
        self.client.force_login(self.user)

        # 別ユーザーの削除を試みる
        response = self.client.post(
            reverse(
                "admin_user_delete",
                args=[self.admin.pk]
            )
        )

        # アクセス拒否されることを確認
        self.assertEqual(response.status_code, 403)

        # 管理者が削除されていないことを確認
        self.assertTrue(
            User.objects.filter(pk=self.admin.pk).exists()
        )

    def test_admin_can_delete_other_user(self):
        # 管理者でログイン
        self.client.force_login(self.admin)

        # 一般ユーザーを削除
        response = self.client.post(
            reverse(
                "admin_user_delete",
                args=[self.user.pk]
            )
        )

        # ユーザー一覧へリダイレクトされることを確認
        self.assertRedirects(
            response,
            reverse("admin_user_list")
        )

        # 一般ユーザーが削除されたことを確認
        self.assertFalse(
            User.objects.filter(pk=self.user.pk).exists()
        )

    def test_admin_can_delete_another_admin(self):
        # もう1人の管理者を作成
        another_admin = User.objects.create_user(
            username="another_admin",
            password="TestPassword123!",
            is_staff=True
        )

        # 管理者Aでログイン
        self.client.force_login(self.admin)

        # 管理者Bを削除
        response = self.client.post(
            reverse(
                "admin_user_delete",
                args=[another_admin.pk]
            )
        )

        # ユーザー一覧へリダイレクトされることを確認
        self.assertRedirects(
            response,
            reverse("admin_user_list")
        )

        # 管理者Bが削除されたことを確認
        self.assertFalse(
            User.objects.filter(pk=another_admin.pk).exists()
        )

        # ログイン中の管理者Aが残っていることを確認
        self.assertTrue(
            User.objects.filter(pk=self.admin.pk).exists()
        )

    def test_admin_delete_preserves_user_data(self):
        # 一般ユーザーのアップロード履歴を作成
        upload = LogUpload.objects.create(
            user=self.user,
            file_hash="f" * 64,
            file_name="admin_delete_test.log"
        )

        # 一般ユーザーのログを作成
        log = Log.objects.create(
            user=self.user,
            upload=upload,
            level="ERROR",
            category="DATABASE",
            message="Database connection failed"
        )

        # 管理者でログイン
        self.client.force_login(self.admin)

        # 一般ユーザーを削除
        response = self.client.post(
            reverse(
                "admin_user_delete",
                args=[self.user.pk]
            )
        )

        # ユーザー一覧へリダイレクトされることを確認
        self.assertRedirects(
            response,
            reverse("admin_user_list")
        )

        # 一般ユーザーが削除されたことを確認
        self.assertFalse(
            User.objects.filter(pk=self.user.pk).exists()
        )

        # ログが残っていることを確認
        self.assertTrue(
            Log.objects.filter(pk=log.pk).exists()
        )

        log.refresh_from_db()
        self.assertIsNone(log.user_id)

        # アップロード履歴が残っていることを確認
        self.assertTrue(
            LogUpload.objects.filter(pk=upload.pk).exists()
        )

        upload.refresh_from_db()
        self.assertIsNone(upload.user_id)

        # ログとアップロード履歴の関連も維持されていることを確認
        self.assertEqual(log.upload_id, upload.pk)

    def test_admin_cannot_delete_self(self):
        # 管理者でログイン
        self.client.force_login(self.admin)

        # 自分自身の削除を試みる
        response = self.client.post(
            reverse(
                "admin_user_delete",
                args=[self.admin.pk]
            )
        )

        # 403 Forbiddenになることを確認
        self.assertEqual(response.status_code, 403)

        # 管理者が残っていることを確認
        self.assertTrue(
            User.objects.filter(pk=self.admin.pk).exists()
        )

    def test_get_request_does_not_delete_user(self):
        # 管理者でログイン
        self.client.force_login(self.admin)

        # GETで削除URLにアクセス
        response = self.client.get(
            reverse(
                "admin_user_delete",
                args=[self.user.pk]
            )
        )

        # 確認画面が表示されることを確認
        self.assertEqual(response.status_code, 200)

        # ユーザーが削除されていないことを確認
        self.assertTrue(
            User.objects.filter(pk=self.user.pk).exists()
        )

    def test_anonymous_user_is_redirected_from_password_reset(self):
        # 未ログイン状態でパスワード再設定画面にアクセス
        response = self.client.get(
            reverse(
                "admin_user_set_password",
                args=[self.user.pk]
            )
        )

        # ログイン画面へリダイレクトされることを確認
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

    def test_normal_user_cannot_reset_other_user_password(self):
        # 一般ユーザーでログイン
        self.client.force_login(self.user)

        # 管理者のパスワード再設定を試みる
        response = self.client.post(
            reverse(
                "admin_user_set_password",
                args=[self.admin.pk]
            ),
            {
                "new_password1": "NewSecurePassword456!",
                "new_password2": "NewSecurePassword456!",
            }
        )

        # アクセス拒否されることを確認
        self.assertEqual(response.status_code, 403)

        # 管理者のパスワードが変更されていないことを確認
        self.admin.refresh_from_db()
        self.assertTrue(
            self.admin.check_password("TestPassword123!")
        )

    def test_admin_can_access_password_reset_page(self):
        # 管理者でログイン
        self.client.force_login(self.admin)

        # 一般ユーザーのパスワード再設定画面にアクセス
        response = self.client.get(
            reverse(
                "admin_user_set_password",
                args=[self.user.pk]
            )
        )

        # 正常に表示されることを確認
        self.assertEqual(response.status_code, 200)

        # 対象ユーザーが表示されることを確認
        self.assertContains(response, "normaluser")

    def test_admin_can_reset_other_user_password(self):
        # 管理者でログイン
        self.client.force_login(self.admin)

        # 一般ユーザーのパスワードを再設定
        response = self.client.post(
            reverse(
                "admin_user_set_password",
                args=[self.user.pk]
            ),
            {
                "new_password1": "NewSecurePassword456!",
                "new_password2": "NewSecurePassword456!",
            }
        )

        # ユーザー一覧へリダイレクトされることを確認
        self.assertRedirects(
            response,
            reverse("admin_user_list")
        )

        # パスワードが変更されたことを確認
        self.user.refresh_from_db()
        self.assertTrue(
            self.user.check_password("NewSecurePassword456!")
        )

    def test_user_can_login_with_admin_reset_password(self):
        # 管理者でログイン
        self.client.force_login(self.admin)

        # 一般ユーザーのパスワードを再設定
        self.client.post(
            reverse(
                "admin_user_set_password",
                args=[self.user.pk]
            ),
            {
                "new_password1": "NewSecurePassword456!",
                "new_password2": "NewSecurePassword456!",
            }
        )

        # 管理者のログイン状態を解除
        self.client.logout()

        # 新しいパスワードでログイン
        login_success = self.client.login(
            username="normaluser",
            password="NewSecurePassword456!"
        )

        # ログイン成功を確認
        self.assertTrue(login_success)

    def test_admin_password_reset_fails_when_passwords_do_not_match(self):
        # 管理者でログイン
        self.client.force_login(self.admin)

        # 異なるパスワードを入力
        response = self.client.post(
            reverse(
                "admin_user_set_password",
                args=[self.user.pk]
            ),
            {
                "new_password1": "NewSecurePassword456!",
                "new_password2": "DifferentPassword789!",
            }
        )

        # 再設定画面にとどまることを確認
        self.assertEqual(response.status_code, 200)

        # パスワードが変更されていないことを確認
        self.user.refresh_from_db()
        self.assertTrue(
            self.user.check_password("TestPassword123!")
        )

    def test_admin_can_view_all_users_logs(self):
        # 他の一般ユーザーのログを作成
        Log.objects.create(
            user=self.user,
            level="INFO",
            message="Normal user's log"
        )

        # 管理者でログイン
        self.client.force_login(self.admin)

        # ログ一覧にアクセス
        response = self.client.get(reverse("log_list"))

        self.assertEqual(response.status_code, 200)

        # 他のユーザーのログも表示されること
        self.assertContains(
            response,
            "Normal user's log",
            html=True
        )

    def test_admin_can_view_all_users_uploads(self):
        # 一般ユーザーのアップロード履歴を作成
        LogUpload.objects.create(
            user=self.user,
            file_hash="e" * 64,
            file_name="normal_user_upload.log"
        )

        # 管理者でログイン
        self.client.force_login(self.admin)

        # アップロード履歴一覧にアクセス
        response = self.client.get(
            reverse("log_upload_list")
        )

        self.assertEqual(response.status_code, 200)

        # 一般ユーザーの履歴も表示されること
        self.assertContains(
            response,
            "normal_user_upload.log"
        )

    def test_admin_cannot_reset_own_password(self):
        # 管理者でログイン
        self.client.force_login(self.admin)

        # 自分自身のパスワード再設定を試みる
        response = self.client.post(
            reverse(
                "admin_user_set_password",
                args=[self.admin.pk]
            ),
            {
                "new_password1": "NewSecurePassword456!",
                "new_password2": "NewSecurePassword456!",
            }
        )

        # アクセス拒否されることを確認
        self.assertEqual(response.status_code, 403)

        # パスワードが変更されていないことを確認
        self.admin.refresh_from_db()
        self.assertTrue(
            self.admin.check_password("TestPassword123!")
        )
