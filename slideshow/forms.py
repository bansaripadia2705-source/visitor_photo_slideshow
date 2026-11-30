import unicodedata

from django import forms


def _clean_name(value: str) -> str:
    value = " ".join((value or "").split())
    if not value:
        raise forms.ValidationError("Please enter your name.")
    if any(unicodedata.category(ch).startswith("C") for ch in value):
        raise forms.ValidationError("Names can't contain control characters.")
    return value


class RegisterForm(forms.Form):
    name = forms.CharField(max_length=50, label="Your name")
    consent = forms.BooleanField(
        required=True,
        error_messages={"required": "Please tick the box to agree before continuing."},
    )

    def clean_name(self):
        return _clean_name(self.cleaned_data["name"])


class ReturningForm(forms.Form):
    name = forms.CharField(max_length=50, label="Your name")
    code = forms.CharField(max_length=20, label="Recovery code")

    def clean_name(self):
        return _clean_name(self.cleaned_data["name"])
