from django.conf import settings
from django.db import models


# Create your models here.
class Log(models.Model):
    LEVEL_CHOICES = [
        ("INFO", "INFO"),
        ("WARNING", "WARNING"),
        ("ERROR", "ERROR"),
    ]

    CATEGORY_CHOICES = [
        ("DATABASE", "データベース"),
        ("AUTH", "認証"),
        ("NETWORK", "ネットワーク"),
        ("FILE", "ファイル"),
        ("OTHER", "その他"),
    ]

    # ログの所有ユーザー
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    level = models.CharField(
        max_length=10,
        choices=LEVEL_CHOICES
    )

    # ログの分類
    category = models.CharField(
        max_length=20,
        choices=CATEGORY_CHOICES,
        default="OTHER"
    )

    message = models.TextField()

    upload = models.ForeignKey(
        "LogUpload",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="logs"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    # ログ自体の発生日時
    occurred_at = models.DateTimeField(
        null=True,
        blank=True
    )

    def __str__(self):
        return f"{self.level}: {self.message}"


class LogUpload(models.Model):
    # アップロードしたユーザー
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    file_hash = models.CharField(
        max_length=64
    )

    file_name = models.CharField(
        max_length=255,
        default=""
    )

    uploaded_at = models.DateTimeField(
        auto_now_add=True
    )

    def __str__(self):
        return self.file_name

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "file_hash"],
                name="unique_user_file_hash"
            )
        ]