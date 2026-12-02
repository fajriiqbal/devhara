from django import forms

from bendahara.models import Siswa

from .models import Guru


class GuruAdminForm(forms.ModelForm):
    kelas_wali = forms.ChoiceField(label='Kelas Wali')

    class Meta:
        model = Guru
        fields = ['username', 'nip', 'nama', 'kelas_wali', 'aktif']

    def __init__(self, *args, **kwargs):
        instance = kwargs.get('instance')
        super().__init__(*args, **kwargs)
        kelas_list = list(
            Siswa.objects.exclude(kelas='')
            .order_by('kelas')
            .values_list('kelas', flat=True)
            .distinct()
        )
        if instance and instance.kelas_wali not in kelas_list:
            kelas_list.append(instance.kelas_wali)
        self.fields['kelas_wali'].choices = [
            ('', 'Pilih kelas wali'),
            *((kelas, kelas) for kelas in kelas_list),
        ]
        self.fields['username'].help_text = 'Username yang akan digunakan guru untuk login.'
        self.fields['nip'].help_text = 'NIP juga menjadi kata sandi sementara saat login pertama.'


class GuruLoginForm(forms.Form):
    identifier = forms.CharField(
        label='Username atau NIP',
        max_length=150,
        widget=forms.TextInput(attrs={
            'autocomplete': 'username',
            'placeholder': 'Masukkan username atau NIP',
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
