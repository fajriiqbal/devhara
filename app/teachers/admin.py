from django.contrib import admin

from .forms import GuruAdminForm
from .models import Guru


@admin.register(Guru)
class GuruAdmin(admin.ModelAdmin):
    form = GuruAdminForm
    list_display = ('username', 'nip', 'nama', 'kelas_wali', 'aktif', 'must_change_password')
    list_filter = ('aktif', 'must_change_password')
    search_fields = ('username', 'nip', 'nama', 'kelas_wali')
    fields = ('username', 'nip', 'nama', 'kelas_wali', 'aktif', 'user', 'must_change_password')
    readonly_fields = ('user', 'must_change_password')
    actions = ('reset_temporary_password',)

    def get_readonly_fields(self, request, obj=None):
        if obj:
            return self.readonly_fields + ('username', 'nip')
        return self.readonly_fields

    @admin.action(description='Reset kata sandi terpilih ke NIP')
    def reset_temporary_password(self, request, queryset):
        reset_count = 0
        for guru in queryset.select_related('user'):
            if not guru.user_id:
                continue
            guru.user.set_password(guru.nip)
            guru.user.save(update_fields=['password'])
            guru.must_change_password = True
            guru.save(update_fields=['must_change_password'])
            reset_count += 1

        self.message_user(
            request,
            f'{reset_count} akun guru direset. Kata sandi sementara sama dengan NIP dan harus diganti saat login.',
        )
