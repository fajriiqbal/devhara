from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError


class StudentLoginForm(forms.Form):
    username = forms.CharField(
        label='NIS',
        max_length=30,
        widget=forms.TextInput(attrs={
            'autocomplete': 'username',
            'placeholder': 'Masukkan NIS',
        }),
    )
    password = forms.CharField(
        label='Kata sandi',
        strip=False,
        widget=forms.PasswordInput(attrs={
            'autocomplete': 'current-password',
            'placeholder': 'Masukkan kata sandi',
        }),
    )


class StudentProfileForm(forms.Form):
    change_password = forms.BooleanField(
        label='Saya ingin mengganti kata sandi',
        required=False,
    )
    current_password = forms.CharField(
        label='Kata sandi saat ini',
        required=False,
        strip=False,
        widget=forms.PasswordInput(attrs={'autocomplete': 'current-password'}),
    )
    new_password1 = forms.CharField(
        label='Kata sandi baru',
        required=False,
        strip=False,
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
    )
    new_password2 = forms.CharField(
        label='Ulangi kata sandi baru',
        required=False,
        strip=False,
        widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
    )

    def __init__(self, *args, user, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        if not cleaned_data.get('change_password'):
            return cleaned_data

        current_password = cleaned_data.get('current_password')
        new_password1 = cleaned_data.get('new_password1')
        new_password2 = cleaned_data.get('new_password2')

        if current_password and not self.user.check_password(current_password):
            self.add_error('current_password', 'Kata sandi saat ini tidak sesuai.')
        elif not current_password:
            self.add_error('current_password', 'Masukkan kata sandi saat ini.')

        if not new_password1:
            self.add_error('new_password1', 'Masukkan kata sandi baru.')
        if not new_password2:
            self.add_error('new_password2', 'Ulangi kata sandi baru.')

        if new_password1 and new_password2 and new_password1 != new_password2:
            self.add_error('new_password2', 'Ulangi kata sandi baru dengan benar.')

        if new_password1:
            try:
                validate_password(new_password1, self.user)
            except ValidationError as error:
                self.add_error('new_password1', error)

        return cleaned_data
