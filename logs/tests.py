from django.test import TestCase
from django.urls import reverse
from .models import Log, LogUpload
from .services import parse_log_content
from django.core.files.uploadedfile import SimpleUploadedFile
from .forms import LogUploadForm


class LogViewTests(TestCase):

    def setUp(self):
        self.log = Log.objects.create(
            level="INFO",
            message="Application started"
        )

    def test_log_list(self):
        response = self.client.get(
            reverse("log_list")
        )

        self.assertEqual(response.status_code, 200)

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

    def test_log_filter_by_level(self):
        Log.objects.create(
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

    def test_log_search_by_keyword(self):
        Log.objects.create(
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

    def test_log_pagination(self):
        Log.objects.all().delete()

        for i in range(25):
            Log.objects.create(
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
        Log.objects.all().delete()

        for i in range(25):
            Log.objects.create(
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
        from django.core.files.uploadedfile import SimpleUploadedFile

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

    def test_log_upload_without_valid_logs(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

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
    
    def test_log_upload_list_search_by_filename(self):
        LogUpload.objects.create(
            file_hash="a" * 64,
            file_name="app.log"
        )

        LogUpload.objects.create(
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
            file_hash="a" * 64,
            file_name="test.log"
        )

        Log.objects.create(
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
            file_hash="b" * 64,
            file_name="count_test.log"
        )

        Log.objects.create(
            level="INFO",
            message="Info log",
            upload=upload
        )

        Log.objects.create(
            level="INFO",
            message="Another info log",
            upload=upload
        )

        Log.objects.create(
            level="WARNING",
            message="Warning log",
            upload=upload
        )

        Log.objects.create(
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
            file_hash="c" * 64,
            file_name="pagination_test.log"
        )

        for i in range(25):
            Log.objects.create(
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
            file_hash="d" * 64,
            file_name="pagination_test.log"
        )

        for i in range(25):
            Log.objects.create(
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
    
    def test_log_upload_detail(self):
        upload = LogUpload.objects.create(
            file_hash="a" * 64,
            file_name="test.log"
        )

        Log.objects.create(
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
            file_hash="b" * 64,
            file_name="count_test.log"
        )

        Log.objects.create(
            level="INFO",
            message="Info log",
            upload=upload
        )

        Log.objects.create(
            level="INFO",
            message="Another info log",
            upload=upload
        )

        Log.objects.create(
            level="WARNING",
            message="Warning log",
            upload=upload
        )

        Log.objects.create(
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
            file_hash="c" * 64,
            file_name="pagination_test.log"
        )

        for i in range(25):
            Log.objects.create(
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
            file_hash="d" * 64,
            file_name="pagination_test.log"
        )

        for i in range(25):
            Log.objects.create(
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
            b"\xff\xfe\xfa",
            content_type="text/plain"
        )

        form = LogUploadForm(
            data={},
            files={"file": uploaded_file}
        )

        self.assertFalse(form.is_valid())
        self.assertIn("file", form.errors)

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
