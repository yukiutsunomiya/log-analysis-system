from django.db import models

# Create your models here.
class Log(models.Model):
    LEVEL_CHOICES = [
        ("INFO", "INFO"),
        ("WARNING", "WARNING"),
        ("ERROR", "ERROR"),
    ]

    level = models.CharField(
        max_length=10,
        choices=LEVEL_CHOICES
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

    def __str__(self):
        return f"{self.level}: {self.message}"


class LogUpload(models.Model):
    file_hash = models.CharField(
        max_length=64,
#        unique=True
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
