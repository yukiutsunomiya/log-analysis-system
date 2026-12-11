from django import forms
from .models import Log


class LogUploadForm(forms.Form):
    file = forms.FileField(
        label="ログファイル",
        help_text="ログファイルを選択してください"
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

        # UTF-8形式のチェック
        try:
            uploaded_file.read().decode("utf-8")
        except UnicodeDecodeError:
            raise forms.ValidationError(
                "UTF-8形式のファイルをアップロードしてください。"
            )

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
