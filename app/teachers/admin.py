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

    def get_readonly_fields(self, request, obj=None):
        if obj:
            return self.readonly_fields + ('username', 'nip')
        return self.readonly_fields
