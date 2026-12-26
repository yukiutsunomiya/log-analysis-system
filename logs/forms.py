
from django import forms
from django.contrib.auth.forms import SetPasswordForm
from .models import Log
from .services import decode_log_content
import os


class LogUploadForm(forms.Form):
    file = forms.FileField(
        label="ログファイル",
        help_text=".log または .txt 形式のファイルを選択してください"
    )

    def clean_file(self):
        uploaded_file = self.cleaned_data["file"]

        # 空ファイルのチェック
        if uploaded_file.size == 0:
            raise forms.ValidationError(
                "空のファイルはアップロードできません。"
            )

        # ファイルサイズのチェック（5MB）
        max_size = 5 * 1024 * 1024

        if uploaded_file.size > max_size:
            raise forms.ValidationError(
                "ファイルサイズは5MB以下にしてください。"
            )

        # ファイル名のチェック
        file_name = os.path.basename(
            uploaded_file.name.replace("\\", "/")
        )

        if len(file_name) > 255:
            raise forms.ValidationError(
                "ファイル名は255文字以内にしてください。"
            )

        # ファイル形式のチェック
        extension = os.path.splitext(file_name)[1].lower()

        if extension not in [".log", ".txt"]:
            raise forms.ValidationError(
                ".log または .txt 形式のファイルを選択してください。"
            )

        # 文字コードのチェック
        try:
            decode_log_content(uploaded_file.read())
        except (UnicodeDecodeError, ValueError):
            raise forms.ValidationError(
                "対応していない文字コードです。UTF-8またはShift_JIS形式のファイルをアップロードしてください。"
            )

        # 読み込み位置を先頭に戻す
        uploaded_file.seek(0)

        return uploaded_file


class LogEditForm(forms.ModelForm):
    class Meta:
        model = Log
        fields = ["level", "message"]

        labels = {
            "level": "ログレベル",
            "message": "メッセージ",
        }

        widgets = {
            "level": forms.Select(attrs={
                "class": "form-select",
            }),
            "message": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 6,
                "placeholder": "ログメッセージを入力してください",
            }),
        }

    def clean_message(self):
        message = self.cleaned_data["message"]

        # 空白だけの入力を禁止
        if not message.strip():
            raise forms.ValidationError(
                "ログメッセージを入力してください。"
            )

        # 文字数制限
        if len(message) > 10000:
            raise forms.ValidationError(
                "ログメッセージは10,000文字以内にしてください。"
            )

        return message

class AdminSetPasswordForm(SetPasswordForm):
    """
    管理者によるユーザーのパスワード再設定フォーム
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["new_password1"].label = "新しいパスワード"
        self.fields["new_password2"].label = "新しいパスワード（確認）"

        self.fields["new_password1"].widget.attrs.update({
            "class": "form-control",
        })

        self.fields["new_password2"].widget.attrs.update({
            "class": "form-control",
        })
