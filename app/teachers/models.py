from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import models, transaction


class Guru(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='guru_profile',
        blank=True,
        null=True,
    )
    username = models.CharField(max_length=150, unique=True)
    nip = models.CharField(max_length=30, unique=True)
    nama = models.CharField(max_length=120)
    kelas_wali = models.CharField(max_length=30, unique=True)
    aktif = models.BooleanField(default=True)
    must_change_password = models.BooleanField(default=True)

    def save(self, *args, **kwargs):
        User = get_user_model()
        with transaction.atomic():
            if self.user_id:
                user = self.user
                if user.is_active != self.aktif:
                    user.is_active = self.aktif
                    user.save(update_fields=['is_active'])
                return super().save(*args, **kwargs)

            self.full_clean()
            if User.objects.filter(username=self.username).exists():
                raise ValidationError({
                    'username': 'Username ini sudah digunakan akun lain.',
                })

            result = super().save(*args, **kwargs)
            user = User.objects.create_user(
                username=self.username,
                password=self.nip,
                is_active=self.aktif,
            )
            self.user = user
            super().save(update_fields=['user'])
            return result

    def __str__(self):
        return f'{self.nama} - Wali Kelas {self.kelas_wali}'
