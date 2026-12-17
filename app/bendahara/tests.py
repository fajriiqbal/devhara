import json
from io import BytesIO
from datetime import date
import re
from unittest.mock import MagicMock, patch
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from openpyxl import Workbook, load_workbook

from teachers.models import Guru
from .forms import DanaBOSForm, PemasukanNonSiswaForm, SiswaForm
from .models import (
    KasKeluar,
    KasKeluarAlokasi,
    JenisPembayaran,
    Pembayaran,
    PemasukanNonSiswa,
    Semester,
    Siswa,
    Tagihan,
)
from .views import get_cash_position_summary, get_kas_summary, get_siswa_tunggakan_summary


class GuruWaliManagementTests(TestCase):
    def setUp(self):
        self.siswa = Siswa.objects.create(
            nis='GURU-MGMT-001',
            nama='Siswa Kelas 7A',
            kelas='7A',
        )
        Siswa.objects.create(
            nis='GURU-MGMT-002',
            nama='Siswa Kelas 8A',
            kelas='8A',
        )
        self.admin_user = get_user_model().objects.create_superuser(
            username='bendahara-admin',
            email='bendahara-admin@example.test',
            password='Admin!Secure2026',
        )
        self.client.force_login(self.admin_user)

    def make_import_file(self, rows):
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.append(['username', 'nip', 'nama', 'kelas_wali', 'aktif'])
        for row in rows:
            worksheet.append(row)
        output = BytesIO()
        workbook.save(output)
        return SimpleUploadedFile(
            'guru_wali.xlsx',
            output.getvalue(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )

    def test_list_and_template_download_are_available_to_staff(self):
        response = self.client.get(reverse('bendahara:guru_wali_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Guru Wali Kelas')
        self.assertContains(response, reverse('bendahara:guru_wali_list'))

        response = self.client.get(reverse('bendahara:guru_wali_download_template'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response['Content-Type'],
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )
        workbook = load_workbook(BytesIO(response.content), read_only=True)
        self.assertEqual(
            list(workbook.active.values)[0],
            ('username', 'nip', 'nama', 'kelas_wali', 'aktif'),
        )

    def test_staff_can_create_and_reset_teacher_account(self):
        create_response = self.client.post(
            reverse('bendahara:guru_wali_create'),
            {
                'username': 'wali-7a',
                'nip': '1977001',
                'nama': 'Guru Wali 7A',
                'kelas_wali': '7A',
                'aktif': 'on',
            },
        )
        self.assertRedirects(create_response, reverse('bendahara:guru_wali_list'))
        guru = Guru.objects.get(username='wali-7a')
        self.assertTrue(guru.user.check_password(guru.nip))

        guru.user.set_password('Custom!Password2026')
        guru.user.save(update_fields=['password'])
        guru.must_change_password = False
        guru.save(update_fields=['must_change_password'])
        reset_response = self.client.post(
            reverse('bendahara:guru_wali_reset_password', args=[guru.pk])
        )

        self.assertRedirects(reset_response, reverse('bendahara:guru_wali_list'))
        guru.refresh_from_db()
        guru.user.refresh_from_db()
        self.assertTrue(guru.user.check_password(guru.nip))
        self.assertTrue(guru.must_change_password)

    def test_import_creates_accounts_and_updates_existing_teacher_without_password_reset(self):
        existing = Guru.objects.create(
            username='wali-7a',
            nip='1977001',
            nama='Nama Lama',
            kelas_wali='7A',
        )
        existing.user.set_password('Custom!Password2026')
        existing.user.save(update_fields=['password'])

        response = self.client.post(
            reverse('bendahara:guru_wali_import'),
            {'file': self.make_import_file([
                ['wali-7a', '1977001', 'Nama Diperbarui', '7A', 'ya'],
                ['wali-8a', '1977002', 'Guru Wali 8A', '8A', 'tidak'],
            ])},
        )

        self.assertRedirects(response, reverse('bendahara:guru_wali_list'))
        existing.refresh_from_db()
        self.assertEqual(existing.nama, 'Nama Diperbarui')
        self.assertTrue(existing.user.check_password('Custom!Password2026'))
        imported = Guru.objects.get(username='wali-8a')
        self.assertEqual(imported.kelas_wali, '8A')
        self.assertFalse(imported.aktif)
        self.assertTrue(imported.user.check_password(imported.nip))

    def test_invalid_import_rolls_back_without_creating_accounts(self):
        response = self.client.post(
            reverse('bendahara:guru_wali_import'),
            {'file': self.make_import_file([
                ['wali-invalid', '1977009', 'Guru Invalid', '9Z', 'ya'],
            ])},
        )

        self.assertRedirects(response, reverse('bendahara:guru_wali_list'))
        self.assertFalse(Guru.objects.filter(username='wali-invalid').exists())

    def test_import_rolls_back_all_rows_when_class_assignment_conflicts(self):
        Guru.objects.create(
            username='wali-7a',
            nip='1977001',
            nama='Guru Wali 7A',
            kelas_wali='7A',
        )

        response = self.client.post(
            reverse('bendahara:guru_wali_import'),
            {'file': self.make_import_file([
                ['wali-8a', '1977002', 'Guru Wali 8A', '8A', 'ya'],
                ['wali-7a-duplikat', '1977003', 'Guru Wali Duplikat', '7A', 'ya'],
            ])},
        )

        self.assertRedirects(response, reverse('bendahara:guru_wali_list'))
        self.assertFalse(Guru.objects.filter(username='wali-8a').exists())
        self.assertFalse(Guru.objects.filter(username='wali-7a-duplikat').exists())

    def test_non_staff_users_cannot_manage_teacher_accounts(self):
        user = get_user_model().objects.create_user(
            username='regular-user',
            password='Regular!Password2026',
        )
        self.client.force_login(user)

        response = self.client.get(reverse('bendahara:guru_wali_list'))

        self.assertEqual(response.status_code, 403)


class StudentApiSyncTests(TestCase):
    def setUp(self):
        admin_user = get_user_model().objects.create_superuser(
            username='sync-admin',
            email='sync-admin@example.test',
            password='Admin!Secure2026',
        )
        self.client.force_login(admin_user)

    @staticmethod
    def make_api_response(payload):
        response = MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps(payload).encode('utf-8')
        return response

    def test_student_list_has_themed_sync_confirmation(self):
        response = self.client.get(reverse('bendahara:siswa_list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'studentSyncConfirmPopup')
        self.assertContains(response, 'Ya, Mulai Sinkronisasi')
        self.assertContains(response, 'data-loading-title="Memulai sinkronisasi siswa"')
        self.assertContains(response, 'Hanya siswa aktif yang disinkronkan')
        self.assertNotContains(response, "return confirm('Sinkronkan data siswa")

    def test_student_list_filters_by_class_and_paginates(self):
        Siswa.objects.bulk_create([
            Siswa(nis=f'PAGE-7A-{index:02d}', nama=f'Siswa 7A {index:02d}', kelas='7A')
            for index in range(31)
        ] + [
            Siswa(nis=f'PAGE-8A-{index:02d}', nama=f'Siswa 8A {index:02d}', kelas='8A')
            for index in range(3)
        ])

        first_page = self.client.get(
            reverse('bendahara:siswa_list'),
            {'kelas': '7A'},
        )
        self.assertEqual(first_page.status_code, 200)
        self.assertEqual(first_page.context['total_siswa'], 31)
        self.assertEqual(first_page.context['page_obj'].paginator.num_pages, 2)
        self.assertEqual(len(first_page.context['siswa_list']), 25)
        self.assertTrue(all(siswa.kelas == '7A' for siswa in first_page.context['siswa_list']))

        second_page = self.client.get(
            reverse('bendahara:siswa_list'),
            {'kelas': '7A', 'page': '2'},
        )
        self.assertEqual(second_page.context['page_obj'].number, 2)
        self.assertEqual(len(second_page.context['siswa_list']), 6)
        self.assertContains(first_page, '?kelas=7A&amp;page=2')

    @override_settings(
        DATA_API_URL='https://source.example.test/api/students/',
        DATA_API_KEY='test-api-key',
    )
    @patch('bendahara.views.open_api_request')
    def test_staff_syncs_all_pages_by_nis_and_preserves_local_pondok(self, mock_open_api_request):
        existing = Siswa.objects.create(
            nis='SYNC-001',
            nama='Nama Lama',
            kelas='7A',
            pondok='Pondok Lokal',
        )
        existing_inactive = Siswa.objects.create(
            nis='SYNC-INACTIVE',
            nama='Nama Lokal Nonaktif',
            kelas='7C',
            aktif=False,
        )
        Semester.objects.create(
            nama='Ganjil 2026/2027',
            tahun_ajaran='2026/2027',
            semester='Ganjil',
            tanggal_mulai=date(2026, 7, 1),
            tanggal_selesai=date(2026, 12, 31),
            aktif=True,
        )
        JenisPembayaran.objects.create(
            nama='Iuran Semester',
            nominal_default=100000,
            wajib_per_semester=True,
        )
        mock_open_api_request.side_effect = [
            self.make_api_response({
                'count': 4,
                'limit': 2,
                'offset': 0,
                'next_offset': 2,
                'results': [
                    {
                        'nis': 'SYNC-001',
                        'full_name': 'Nama Diperbarui',
                        'class_name': '8A',
                        'is_active': True,
                    },
                    {
                        'nis': '',
                        'full_name': 'NIS Kosong',
                        'class_name': '7A',
                        'is_active': True,
                    },
                ],
            }),
            self.make_api_response({
                'count': 4,
                'limit': 2,
                'offset': 2,
                'next_offset': None,
                'results': [
                    {
                        'nis': 'SYNC-002',
                        'full_name': 'Siswa Baru',
                        'class_name': '7B',
                        'is_active': True,
                    },
                    {
                        'nis': 'SYNC-INACTIVE',
                        'full_name': 'Siswa Nonaktif',
                        'class_name': '7C',
                        'is_active': False,
                    },
                ],
            }),
        ]

        first_response = self.client.post(
            reverse('bendahara:sync_siswa'),
            {'action': 'start'},
        )
        self.assertEqual(first_response.status_code, 200)
        self.assertTemplateUsed(first_response, 'bendahara/siswa_sync_progress.html')
        self.assertEqual(first_response.context['processed_count'], 2)
        self.assertContains(first_response, 'data-loading-title="Memproses halaman siswa"')
        self.assertEqual(mock_open_api_request.call_count, 1)

        response = self.client.post(
            reverse('bendahara:sync_siswa'),
            {'action': 'continue'},
            follow=True,
        )

        self.assertRedirects(response, reverse('bendahara:siswa_list'))
        existing.refresh_from_db()
        existing_inactive.refresh_from_db()
        self.assertEqual(existing.nama, 'Nama Diperbarui')
        self.assertEqual(existing.kelas, '8A')
        self.assertTrue(existing.aktif)
        self.assertEqual(existing.pondok, 'Pondok Lokal')
        self.assertTrue(Siswa.objects.get(nis='SYNC-002').aktif)
        self.assertEqual(existing_inactive.nama, 'Nama Lokal Nonaktif')
        self.assertFalse(existing_inactive.aktif)
        self.assertEqual(Siswa.objects.count(), 3)

        self.assertEqual(mock_open_api_request.call_count, 2)
        first_request = mock_open_api_request.call_args_list[0].args[0]
        second_request = mock_open_api_request.call_args_list[1].args[0]
        self.assertEqual(first_request.get_header('Authorization'), 'Bearer test-api-key')
        self.assertEqual(parse_qs(urlsplit(first_request.full_url).query), {
            'is_active': ['true'],
            'offset': ['0'],
        })
        self.assertEqual(parse_qs(urlsplit(second_request.full_url).query)['offset'], ['2'])
        self.assertEqual(Tagihan.objects.count(), 0)
        self.assertContains(response, '1 siswa baru ditambahkan dan 1 siswa diperbarui')
        self.assertContains(response, '1 data dilewati karena NIS kosong')
        self.assertContains(response, '1 siswa nonaktif dilewati')

    @override_settings(
        DATA_API_URL='https://source.example.test/api/students/',
        DATA_API_KEY='test-api-key',
    )
    @patch('bendahara.views.open_api_request')
    def test_api_failure_on_later_page_reports_prior_page_as_saved(self, mock_open_api_request):
        existing = Siswa.objects.create(
            nis='SYNC-003',
            nama='Nama Sebelum',
            kelas='7A',
        )
        mock_open_api_request.side_effect = [
            self.make_api_response({
                'next_offset': 10,
                'results': [{
                    'nis': 'SYNC-003',
                    'full_name': 'Nama Tidak Jadi',
                    'class_name': '8A',
                    'is_active': True,
                }],
            }),
            URLError('connection failed'),
        ]

        first_response = self.client.post(
            reverse('bendahara:sync_siswa'),
            {'action': 'start'},
        )
        self.assertEqual(first_response.status_code, 200)
        response = self.client.post(
            reverse('bendahara:sync_siswa'),
            {'action': 'continue'},
            follow=True,
        )

        existing.refresh_from_db()
        self.assertEqual(existing.nama, 'Nama Tidak Jadi')
        self.assertEqual(existing.kelas, '8A')
        self.assertContains(response, 'Tidak dapat menghubungi API siswa.')
        self.assertContains(response, 'Halaman sebelumnya sudah tersimpan.')

    def test_sync_requires_staff_and_post(self):
        regular_user = get_user_model().objects.create_user(
            username='regular-sync-user',
            password='Regular!Password2026',
        )
        self.client.force_login(regular_user)
        self.assertEqual(
            self.client.post(reverse('bendahara:sync_siswa')).status_code,
            403,
        )

        admin_user = get_user_model().objects.create_superuser(
            username='sync-post-admin',
            email='sync-post-admin@example.test',
            password='Admin!Secure2026',
        )
        self.client.force_login(admin_user)
        self.assertEqual(
            self.client.get(reverse('bendahara:sync_siswa')).status_code,
            405,
        )


class BulkBillingTests(TestCase):
    def setUp(self):
        admin_user = get_user_model().objects.create_superuser(
            username='bulk-billing-admin',
            email='bulk-billing-admin@example.test',
            password='Admin!Secure2026',
        )
        self.client.force_login(admin_user)
        self.semester = Semester.objects.create(
            nama='Ganjil 2026/2027',
            tahun_ajaran='2026/2027',
            semester='Ganjil',
            tanggal_mulai=date(2026, 7, 1),
            tanggal_selesai=date(2026, 12, 31),
            aktif=True,
        )
        self.jenis = JenisPembayaran.objects.create(
            nama='Iuran Semester',
            nominal_default=75000,
            wajib_per_semester=True,
        )
        self.siswa_7a = Siswa.objects.create(
            nis='BULK-7A-001',
            nama='Siswa Aktif 7A',
            kelas='7A',
        )
        self.siswa_7a_lain = Siswa.objects.create(
            nis='BULK-7A-002',
            nama='Siswa Aktif 7A Lain',
            kelas='7A',
        )
        self.siswa_8a = Siswa.objects.create(
            nis='BULK-8A-001',
            nama='Siswa Aktif 8A',
            kelas='8A',
        )
        self.siswa_7a_nonaktif = Siswa.objects.create(
            nis='BULK-7A-003',
            nama='Siswa Nonaktif 7A',
            kelas='7A',
            aktif=False,
        )

    def make_bulk_request(self, kelas):
        return self.client.post(
            reverse('bendahara:buat_tagihan_semester'),
            {
                'kelas': kelas,
                'semester': str(self.semester.pk),
                'jenis_pembayaran': [str(self.jenis.pk)],
                'nominal': '75000',
                'jatuh_tempo': '',
            },
            follow=True,
        )

    def test_bulk_billing_can_target_class_and_skip_existing_invoices(self):
        page = self.client.get(reverse('bendahara:buat_tagihan_semester'))
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.context['jumlah_siswa_target'], 3)
        self.assertContains(page, '7A (2 siswa aktif)')
        self.assertContains(page, '8A (1 siswa aktif)')

        first_response = self.make_bulk_request('7A')
        self.assertEqual(
            Tagihan.objects.filter(semester=self.semester).count(),
            2,
        )
        self.assertEqual(
            set(Tagihan.objects.filter(semester=self.semester).values_list('siswa_id', flat=True)),
            {self.siswa_7a.pk, self.siswa_7a_lain.pk},
        )
        self.assertContains(first_response, 'Berhasil membuat 2 tagihan baru untuk kelas 7A')

        repeated_response = self.make_bulk_request('7A')
        self.assertEqual(Tagihan.objects.filter(semester=self.semester).count(), 2)
        self.assertContains(repeated_response, '0 tagihan baru untuk kelas 7A')
        self.assertContains(repeated_response, '2 tagihan sudah ada dan tidak dibuat ulang')

        all_classes_response = self.make_bulk_request('')
        self.assertEqual(Tagihan.objects.filter(semester=self.semester).count(), 3)
        self.assertTrue(
            Tagihan.objects.filter(
                siswa=self.siswa_8a,
                semester=self.semester,
                jenis=self.jenis,
            ).exists()
        )
        self.assertFalse(
            Tagihan.objects.filter(
                siswa=self.siswa_7a_nonaktif,
                semester=self.semester,
            ).exists()
        )
        self.assertContains(all_classes_response, 'Berhasil membuat 1 tagihan baru untuk semua kelas')


class TagihanStudentSelectionTests(TestCase):
    def setUp(self):
        admin_user = get_user_model().objects.create_superuser(
            username='tagihan-selection-admin',
            email='tagihan-selection-admin@example.test',
            password='Admin!Secure2026',
        )
        self.client.force_login(admin_user)
        Semester.objects.create(
            nama='Ganjil 2025/2026',
            tahun_ajaran='2025/2026',
            semester='Ganjil',
            tanggal_mulai=date(2025, 7, 1),
            tanggal_selesai=date(2025, 12, 31),
            aktif=False,
        )
        self.semester = Semester.objects.create(
            nama='Genap 2025/2026',
            tahun_ajaran='2025/2026',
            semester='Genap',
            tanggal_mulai=date(2026, 1, 1),
            tanggal_selesai=date(2026, 6, 30),
            aktif=True,
        )

    def test_selection_page_shows_classes_without_loading_student_options(self):
        Siswa.objects.create(nis='TAG-SEL-001', nama='Nama Siswa Rahasia', kelas='7A')
        Siswa.objects.create(nis='TAG-SEL-002', nama='Siswa Nonaktif', kelas='8A', aktif=False)

        response = self.client.get(
            reverse('bendahara:tagihan_create'),
            {'semester': self.semester.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Pilih Kelas dan Siswa')
        self.assertContains(response, '7A')
        self.assertNotContains(response, 'Nama Siswa Rahasia')
        self.assertNotContains(response, '8A')

    def test_student_search_is_limited_to_active_students_in_selected_class(self):
        for index in range(11):
            Siswa.objects.create(
                nis=f'TAG-SEARCH-{index:02d}',
                nama=f'Cari Siswa {index:02d}',
                kelas='7A',
            )
        Siswa.objects.create(nis='TAG-SEARCH-OTHER', nama='Cari Siswa Lain', kelas='8A')
        Siswa.objects.create(
            nis='TAG-SEARCH-INACTIVE',
            nama='Cari Siswa Nonaktif',
            kelas='7A',
            aktif=False,
        )

        response = self.client.get(
            reverse('bendahara:tagihan_siswa_search'),
            {'kelas': '7A', 'q': 'Cari'},
        )

        results = response.json()['results']
        self.assertEqual(len(results), 10)
        self.assertTrue(all(result['kelas'] == '7A' for result in results))
        self.assertTrue(all('Nonaktif' not in result['nama'] for result in results))

    def test_tagihan_selection_rejects_student_from_another_class(self):
        siswa = Siswa.objects.create(nis='TAG-SEL-003', nama='Siswa Kelas 8', kelas='8A')

        response = self.client.post(
            reverse('bendahara:tagihan_create'),
            {
                'semester': self.semester.pk,
                'kelas_siswa': '7A',
                'siswa': siswa.pk,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Siswa tidak ditemukan di kelas tersebut atau sudah tidak aktif.')

    def test_valid_selection_preserves_requested_semester(self):
        siswa = Siswa.objects.create(nis='TAG-SEL-004', nama='Siswa Kelas 7', kelas='7A')

        response = self.client.post(
            reverse('bendahara:tagihan_create'),
            {
                'semester': self.semester.pk,
                'kelas_siswa': '7A',
                'siswa': siswa.pk,
            },
        )

        self.assertRedirects(
            response,
            f"{reverse('bendahara:tagihan_update', args=[siswa.pk])}?semester={self.semester.pk}",
            fetch_redirect_response=False,
        )


class PembayaranCreateTests(TestCase):
    def setUp(self):
        self.semester = Semester.objects.create(
            nama='Ganjil 2026/2027',
            tahun_ajaran='2026/2027',
            semester='Ganjil',
            tanggal_mulai=date(2026, 7, 1),
            tanggal_selesai=date(2026, 12, 31),
            aktif=True,
        )
        self.siswa = Siswa.objects.create(
            nis='BAYAR-001',
            nama='Siswa Pembayaran',
            kelas='7A',
        )
        self.tagihan_tersisa = Tagihan.objects.create(
            siswa=self.siswa,
            jenis=JenisPembayaran.objects.create(
                nama='SPP Belum Lunas',
                nominal_default=1000,
            ),
            semester=self.semester,
            nominal=1000,
        )
        tagihan_lunas = Tagihan.objects.create(
            siswa=self.siswa,
            jenis=JenisPembayaran.objects.create(
                nama='Seragam Lunas',
                nominal_default=500,
            ),
            semester=self.semester,
            nominal=500,
        )
        Pembayaran.objects.create(tagihan=tagihan_lunas, jumlah_bayar=500)

    def test_selecting_student_renders_only_tagihan_with_remaining_balance(self):
        response = self.client.get(
            reverse('bendahara:pembayaran_create'),
            {
                'siswa': self.siswa.pk,
                'semester': self.semester.pk,
                'auto_select': '1',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['selected_siswa'], self.siswa)
        self.assertFalse(response.context['lock_siswa'])
        self.assertTrue(response.context['form'].fields['siswa'].widget.is_hidden)
        self.assertContains(response, 'id="paymentStudentClass"')
        self.assertContains(response, 'id="paymentStudentSearch"')
        rows = [
            row
            for group in response.context['pembayaran_groups']
            for row in group['rows']
        ]
        self.assertEqual([row['tagihan'].pk for row in rows], [self.tagihan_tersisa.pk])

    def test_student_search_is_limited_to_selected_class_and_ten_results(self):
        Siswa.objects.bulk_create([
            Siswa(
                nis=f'PAYMENT-7A-{index:02d}',
                nama=f'Siswa Pembayaran 7A {index:02d}',
                kelas='7A',
            )
            for index in range(12)
        ])
        Siswa.objects.create(
            nis='PAYMENT-8A-001',
            nama='Siswa Pembayaran 8A',
            kelas='8A',
        )
        Siswa.objects.create(
            nis='PAYMENT-7A-INACTIVE',
            nama='Siswa Pembayaran Nonaktif',
            kelas='7A',
            aktif=False,
        )

        response = self.client.get(
            reverse('bendahara:pembayaran_siswa_search'),
            {'kelas': '7A', 'q': 'Siswa Pembayaran'},
        )

        self.assertEqual(response.status_code, 200)
        results = response.json()['results']
        self.assertEqual(len(results), 10)
        self.assertTrue(all(result['kelas'] == '7A' for result in results))
        self.assertNotIn('PAYMENT-8A-001', [result['nis'] for result in results])
        self.assertNotIn('PAYMENT-7A-INACTIVE', [result['nis'] for result in results])

        short_query = self.client.get(
            reverse('bendahara:pembayaran_siswa_search'),
            {'kelas': '7A', 'q': 'S'},
        )
        self.assertEqual(short_query.json()['results'], [])

    def test_payment_rejects_student_class_mismatch(self):
        response = self.client.post(
            reverse('bendahara:pembayaran_create'),
            {
                'siswa': str(self.siswa.pk),
                'kelas_siswa': '8A',
                'semester': str(self.semester.pk),
                'metode': 'Tunai',
                'keterangan': '',
                f'pilih_tagihan_{self.tagihan_tersisa.pk}': '1',
                f'jumlah_tagihan_{self.tagihan_tersisa.pk}': '300',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Kelas siswa yang dipilih tidak sesuai')
        self.assertFalse(Pembayaran.objects.filter(tagihan=self.tagihan_tersisa).exists())

    def test_specific_tagihan_links_keep_the_student_selector_locked(self):
        response = self.client.get(
            reverse('bendahara:pembayaran_create'),
            {
                'siswa': self.siswa.pk,
                'semester': self.semester.pk,
                'tagihan': self.tagihan_tersisa.pk,
                'auto_select': '1',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['lock_siswa'])
        self.assertTrue(response.context['pembayaran_groups'][0]['rows'][0]['selected'])

    def test_auto_selected_student_can_submit_payment(self):
        payment_url = (
            f"{reverse('bendahara:pembayaran_create')}?"
            f"siswa={self.siswa.pk}&semester={self.semester.pk}&auto_select=1"
        )
        response = self.client.post(payment_url, {
            'siswa': str(self.siswa.pk),
            'kelas_siswa': self.siswa.kelas,
            'semester': str(self.semester.pk),
            'metode': 'Tunai',
            'keterangan': '',
            f'pilih_tagihan_{self.tagihan_tersisa.pk}': '1',
            f'jumlah_tagihan_{self.tagihan_tersisa.pk}': '300',
        })

        self.assertEqual(response.status_code, 302)
        payment = Pembayaran.objects.get(tagihan=self.tagihan_tersisa)
        self.assertEqual(payment.jumlah_bayar, 300)
        self.assertEqual(payment.transaksi.siswa, self.siswa)


class StudentExitPaymentGuardTests(TestCase):
    def setUp(self):
        admin_user = get_user_model().objects.create_superuser(
            username='student-exit-admin',
            email='student-exit-admin@example.test',
            password='Admin!Secure2026',
        )
        self.client.force_login(admin_user)
        self.student = Siswa.objects.create(
            nis='EXIT-001',
            nama='Siswa Akan Keluar',
            kelas='9A',
        )
        self.old_semester = Semester.objects.create(
            nama='Ganjil 2024/2025',
            tahun_ajaran='2024/2025',
            semester='Ganjil',
            tanggal_mulai=date(2024, 7, 1),
            tanggal_selesai=date(2024, 12, 31),
            aktif=False,
        )

    def create_tagihan(self, nominal=1000):
        return Tagihan.objects.create(
            siswa=self.student,
            jenis=JenisPembayaran.objects.create(
                nama=f'Iuran Keluar {nominal}',
                nominal_default=nominal,
            ),
            semester=self.old_semester,
            nominal=nominal,
        )

    def test_student_with_outstanding_balance_cannot_be_deactivated_or_deleted(self):
        tagihan = self.create_tagihan()
        Pembayaran.objects.create(tagihan=tagihan, jumlah_bayar=400)
        self.assertEqual(get_siswa_tunggakan_summary(self.student), (1, 600))
        update_data = {
            'nis': self.student.nis,
            'nama': self.student.nama,
            'kelas': self.student.kelas,
            'pondok': '',
        }
        update_form = SiswaForm(update_data, instance=self.student)
        self.assertTrue(update_form.is_valid(), update_form.errors)
        self.assertFalse(update_form.cleaned_data['aktif'])

        response = self.client.post(
            reverse('bendahara:siswa_update', args=[self.student.pk]),
            update_data,
        )

        self.assertEqual(response.status_code, 200, response.get('Location'))
        self.assertIn('aktif', response.context['form'].errors)
        self.assertTrue(response.context['form']['aktif'].value())
        self.assertEqual(response.context['outstanding_total'], 600)
        self.student.refresh_from_db()
        self.assertTrue(self.student.aktif)

        delete_response = self.client.post(
            reverse('bendahara:siswa_delete', args=[self.student.pk]),
            follow=True,
        )
        self.assertTrue(Siswa.objects.filter(pk=self.student.pk).exists())
        self.assertContains(delete_response, 'Lunasi semua tagihan lintas semester terlebih dahulu')

    def test_paid_student_can_be_deactivated_but_financial_history_cannot_be_deleted(self):
        tagihan = self.create_tagihan()
        Pembayaran.objects.create(tagihan=tagihan, jumlah_bayar=1000)

        response = self.client.post(
            reverse('bendahara:siswa_update', args=[self.student.pk]),
            {
                'nis': self.student.nis,
                'nama': self.student.nama,
                'kelas': self.student.kelas,
                'pondok': '',
            },
        )

        self.assertRedirects(response, reverse('bendahara:siswa_list'))
        self.student.refresh_from_db()
        self.student.user.refresh_from_db()
        self.assertFalse(self.student.aktif)
        self.assertFalse(self.student.user.is_active)

        delete_response = self.client.post(
            reverse('bendahara:siswa_delete', args=[self.student.pk]),
            follow=True,
        )
        self.assertTrue(Siswa.objects.filter(pk=self.student.pk).exists())
        self.assertTrue(Tagihan.objects.filter(pk=tagihan.pk).exists())
        self.assertContains(delete_response, 'riwayat tagihan atau pembayaran')


class PemasukanNonSiswaTests(TestCase):
    def test_page_creates_and_updates_non_student_income(self):
        semester = Semester.objects.create(
            nama='Ganjil 2026/2027',
            tahun_ajaran='2026/2027',
            semester='Ganjil',
            tanggal_mulai=date(2026, 7, 1),
            tanggal_selesai=date(2026, 12, 31),
            aktif=True,
        )
        page_url = reverse('bendahara:pemasukan_non_siswa')

        self.assertEqual(self.client.get(page_url).status_code, 200)
        response = self.client.post(page_url, {
            'judul': 'Donasi kegiatan',
            'kategori': 'Donasi',
            'jumlah': '7500',
            'tanggal_pemasukan': '2026-11-17',
            'semester': str(semester.pk),
            'keterangan': 'Sumbangan kegiatan sekolah',
        })

        self.assertEqual(response.status_code, 302)
        pemasukan = PemasukanNonSiswa.objects.get(judul='Donasi kegiatan')
        self.assertEqual(pemasukan.semester, semester)
        self.assertEqual(pemasukan.kode_pemasukan, f'PN-20261117-{pemasukan.pk:04d}')

        update_response = self.client.post(
            reverse('bendahara:pemasukan_non_siswa_update', args=[pemasukan.pk]),
            {
                'judul': 'Donasi kegiatan diperbarui',
                'kategori': 'Donasi',
                'jumlah': '9000',
                'tanggal_pemasukan': '2026-11-17',
                'semester': str(semester.pk),
                'keterangan': 'Nominal dikoreksi',
            },
        )

        self.assertEqual(update_response.status_code, 302)
        pemasukan.refresh_from_db()
        self.assertEqual(pemasukan.judul, 'Donasi kegiatan diperbarui')
        self.assertEqual(pemasukan.jumlah, 9000)

    def test_form_rejects_non_positive_amount(self):
        form = PemasukanNonSiswaForm(data={
            'judul': 'Donasi kegiatan',
            'kategori': 'Donasi',
            'jumlah': '0',
            'tanggal_pemasukan': '2026-11-17',
            'semester': '',
            'keterangan': '',
        })

        self.assertFalse(form.is_valid())
        self.assertIn('jumlah', form.errors)

    def test_cash_summaries_include_non_student_income_without_reducing_student_arrears(self):
        semester = Semester.objects.create(
            nama='Ganjil 2026/2027',
            tahun_ajaran='2026/2027',
            semester='Ganjil',
            tanggal_mulai=date(2026, 7, 1),
            tanggal_selesai=date(2026, 12, 31),
            aktif=True,
        )
        siswa = Siswa.objects.create(nis='TEST-001', nama='Siswa Uji', kelas='7A')
        jenis = JenisPembayaran.objects.create(
            nama='SPP Uji',
            nominal_default=1000,
        )
        tagihan = Tagihan.objects.create(
            siswa=siswa,
            jenis=jenis,
            semester=semester,
            nominal=1000,
        )
        Pembayaran.objects.create(tagihan=tagihan, jumlah_bayar=200)
        PemasukanNonSiswa.objects.create(
            judul='Donasi kegiatan',
            kategori='Donasi',
            jumlah=500,
            semester=semester,
        )
        KasKeluar.objects.create(
            judul='Belanja kegiatan',
            kategori='Operasional',
            jumlah=100,
            semester=semester,
        )

        cash_position = get_cash_position_summary(semester)
        kas_summary = get_kas_summary(semester)

        self.assertEqual(cash_position['total_realisasi_masuk'], 700)
        self.assertEqual(cash_position['total_pemasukan_non_siswa'], 500)
        self.assertEqual(cash_position['saldo_aktual'], 600)
        self.assertEqual(cash_position['sisa_target_belum_masuk'], 800)
        self.assertEqual(kas_summary['total_kas_masuk'], 700)
        self.assertEqual(kas_summary['saldo_kas'], 600)


class DanaBOSPenerimaanTests(TestCase):
    def setUp(self):
        self.semester = Semester.objects.create(
            nama='Ganjil 2026/2027',
            tahun_ajaran='2026/2027',
            semester='Ganjil',
            tanggal_mulai=date(2026, 7, 1),
            tanggal_selesai=date(2026, 12, 31),
            aktif=True,
        )
        self.semester_lain = Semester.objects.create(
            nama='Genap 2026/2027',
            tahun_ajaran='2026/2027',
            semester='Genap',
            tanggal_mulai=date(2027, 1, 1),
            tanggal_selesai=date(2027, 6, 30),
        )
        self.page_url = reverse('bendahara:kas_sekolah')

    def post_receipt(self, *, stage, amount, reference, semester=None):
        return self.client.post(self.page_url, {
            'form_type': 'bos_receipt',
            'tahap_bos': str(stage),
            'tanggal_pemasukan': '2026-10-10',
            'jumlah': str(amount),
            'nomor_referensi': reference,
            'semester': str((semester or self.semester).pk),
            'keterangan': '',
        })

    def test_multiple_receipts_group_by_stage_and_reconcile_with_cash(self):
        self.assertEqual(
            self.post_receipt(stage=1, amount=3000000, reference='TRF-001').status_code,
            302,
        )
        self.assertEqual(
            self.post_receipt(stage=1, amount=2000000, reference='TRF-002').status_code,
            302,
        )
        self.assertEqual(
            self.post_receipt(stage=2, amount=5000000, reference='TRF-003').status_code,
            302,
        )
        self.assertEqual(
            self.post_receipt(
                stage=1,
                amount=1000000,
                reference='TRF-GENAP',
                semester=self.semester_lain,
            ).status_code,
            302,
        )
        pengeluaran = KasKeluar.objects.create(
            judul='Belanja operasional BOS',
            kategori='Operasional',
            jumlah=1200000,
            tanggal_pengeluaran=date(2026, 10, 11),
            semester=self.semester,
        )
        KasKeluarAlokasi.objects.create(
            kas_keluar=pengeluaran,
            kategori_pemasukan_non_siswa='BOS',
            nominal=1200000,
        )

        response = self.client.get(self.page_url, {'semester': self.semester.pk})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Dana BOS per Tahap')
        self.assertContains(response, 'Tahap 1')
        self.assertContains(response, 'TRF-001')
        self.assertEqual(response.context['total_dana_bos'], 10000000)
        self.assertEqual(response.context['total_dana_bos_dialokasikan'], 1200000)
        self.assertEqual(response.context['saldo_dana_bos'], 8800000)
        self.assertEqual(response.context['total_realisasi_masuk'], 10000000)
        self.assertEqual(response.context['saldo_aktual'], 8800000)
        stage_rows = {
            row['tahap_bos']: row
            for row in response.context['dana_bos_stage_rows']
        }
        self.assertEqual(stage_rows[1]['total'], 5000000)
        self.assertEqual(stage_rows[1]['jumlah_penerimaan'], 2)
        self.assertEqual(stage_rows[2]['total'], 5000000)
        self.assertEqual(stage_rows[2]['jumlah_penerimaan'], 1)

    def test_receipt_can_be_edited_and_generic_form_rejects_bos_category(self):
        self.post_receipt(stage=1, amount=250000, reference='TRF-EDIT')
        receipt = PemasukanNonSiswa.objects.get(nomor_referensi='TRF-EDIT')
        self.assertEqual(receipt.kategori, 'BOS')
        self.assertEqual(receipt.judul, 'Dana BOS Tahap 1')
        self.assertRedirects(
            self.client.get(
                reverse('bendahara:pemasukan_non_siswa_update', args=[receipt.pk])
            ),
            f'{self.page_url}?edit_bos={receipt.pk}&semester={self.semester.pk}',
            fetch_redirect_response=False,
        )
        edit_response = self.client.get(self.page_url, {
            'semester': self.semester.pk,
            'edit_bos': receipt.pk,
        })
        self.assertEqual(edit_response.status_code, 200)
        self.assertEqual(edit_response.context['editing_bos_item'], receipt)

        update_response = self.client.post(self.page_url, {
            'form_type': 'bos_receipt',
            'bos_receipt_id': str(receipt.pk),
            'tahap_bos': '2',
            'tanggal_pemasukan': '2026-10-12',
            'jumlah': '275000',
            'nomor_referensi': 'TRF-EDIT-UPDATE',
            'semester': str(self.semester.pk),
            'keterangan': 'Koreksi penerimaan',
        })
        self.assertEqual(update_response.status_code, 302)
        receipt.refresh_from_db()
        self.assertEqual(receipt.tahap_bos, 2)
        self.assertEqual(receipt.jumlah, 275000)
        self.assertEqual(receipt.kategori, 'BOS')
        self.assertEqual(PemasukanNonSiswa.objects.filter(kategori='BOS').count(), 1)

        generic_form = PemasukanNonSiswaForm(data={
            'judul': 'Dana BOS',
            'kategori': 'BOS',
            'jumlah': '100000',
            'tanggal_pemasukan': '2026-10-12',
            'semester': str(self.semester.pk),
            'keterangan': '',
        })
        self.assertFalse(generic_form.is_valid())
        self.assertIn('kategori', generic_form.errors)

    def test_form_requires_positive_stage_and_nonzero_amount(self):
        form = DanaBOSForm(data={
            'tahap_bos': '0',
            'tanggal_pemasukan': '2026-10-12',
            'jumlah': '0',
            'nomor_referensi': '',
            'semester': str(self.semester.pk),
            'keterangan': '',
        })

        self.assertFalse(form.is_valid())
        self.assertIn('tahap_bos', form.errors)
        self.assertIn('jumlah', form.errors)


class PembayaranReceiptTests(TestCase):
    def test_receipt_endpoint_opens_printable_html_instead_of_download(self):
        semester = Semester.objects.create(
            nama='Ganjil 2026/2027',
            tahun_ajaran='2026/2027',
            semester='Ganjil',
            tanggal_mulai=date(2026, 7, 1),
            tanggal_selesai=date(2026, 12, 31),
            aktif=True,
        )
        siswa = Siswa.objects.create(nis='PRINT-001', nama='Siswa Cetak', kelas='7A')
        jenis = JenisPembayaran.objects.create(nama='SPP Cetak', nominal_default=1000)
        tagihan = Tagihan.objects.create(
            siswa=siswa,
            jenis=jenis,
            semester=semester,
            nominal=1000,
        )
        pembayaran = Pembayaran.objects.create(tagihan=tagihan, jumlah_bayar=500)

        response = self.client.get(
            reverse('bendahara:pembayaran_download', args=[pembayaran.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn('attachment', response.get('Content-Disposition', ''))
        self.assertContains(response, 'window.print()')
        self.assertContains(response, 'size: 80mm auto')


class TagihanThermalPrintTests(TestCase):
    def setUp(self):
        self.semester = Semester.objects.create(
            nama='Ganjil 2026/2027',
            tahun_ajaran='2026/2027',
            semester='Ganjil',
            tanggal_mulai=date(2026, 7, 1),
            tanggal_selesai=date(2026, 12, 31),
            aktif=True,
        )
        self.jenis = JenisPembayaran.objects.create(
            nama='SPP Termal',
            nominal_default=1000,
        )

    def test_student_tagihan_opens_print_dialog_for_thermal_paper(self):
        siswa = Siswa.objects.create(
            nis='THERMAL-001',
            nama='Siswa Struk',
            kelas='7A',
        )
        Tagihan.objects.create(
            siswa=siswa,
            jenis=self.jenis,
            semester=self.semester,
            nominal=1000,
        )

        response = self.client.get(
            reverse('bendahara:tagihan_download', args=[siswa.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn('attachment', response.get('Content-Disposition', ''))
        self.assertContains(response, 'window.print()')
        self.assertContains(response, 'size: 80mm auto')

    def test_class_pdf_has_one_thermal_page_per_student(self):
        for nis, nama in [('THERMAL-002', 'Siswa Satu'), ('THERMAL-003', 'Siswa Dua')]:
            siswa = Siswa.objects.create(nis=nis, nama=nama, kelas='7A')
            Tagihan.objects.create(
                siswa=siswa,
                jenis=self.jenis,
                semester=self.semester,
                nominal=1000,
            )
        siswa_lain = Siswa.objects.create(
            nis='THERMAL-004',
            nama='Kelas Lain',
            kelas='8A',
        )
        Tagihan.objects.create(
            siswa=siswa_lain,
            jenis=self.jenis,
            semester=self.semester,
            nominal=1000,
        )

        response = self.client.get(
            reverse('bendahara:tagihan_kelas_pdf'),
            {'kelas': '7A', 'semester': self.semester.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertIn('attachment; filename="tagihan_kelas_7A.pdf"', response['Content-Disposition'])
        self.assertTrue(response.content.startswith(b'%PDF'))
        self.assertEqual(len(re.findall(rb'/Type\s*/Page\b', response.content)), 2)
        self.assertIn(b'/MediaBox [ 0 0 226.7717', response.content)

    def test_class_pdf_requires_class_selection(self):
        response = self.client.get(reverse('bendahara:tagihan_kelas_pdf'))
        self.assertEqual(response.status_code, 400)

    def test_tagihan_list_offers_class_thermal_pdf(self):
        response = self.client.get(
            reverse('bendahara:tagihan_list'),
            {'semester': self.semester.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse('bendahara:tagihan_kelas_pdf_page'))
        self.assertContains(response, reverse('bendahara:buat_tagihan_semester'))
        self.assertNotContains(response, 'Download PDF struk tagihan per kelas')
        self.assertNotContains(response, 'target="_blank"')

    def test_class_pdf_page_skips_loading_overlay_on_download(self):
        response = self.client.get(
            reverse('bendahara:tagihan_kelas_pdf_page'),
            {'semester': self.semester.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-skip-loading="true" class="space-y-5"')
        self.assertContains(response, 'satu struk per siswa')
        self.assertContains(response, '80 mm')


class KasKeluarAllocationTests(TestCase):
    def test_expense_can_be_allocated_to_non_student_income_category(self):
        semester = Semester.objects.create(
            nama='Ganjil 2026/2027',
            tahun_ajaran='2026/2027',
            semester='Ganjil',
            tanggal_mulai=date(2026, 7, 1),
            tanggal_selesai=date(2026, 12, 31),
            aktif=True,
        )
        PemasukanNonSiswa.objects.create(
            judul='Donasi kegiatan',
            kategori='Donasi',
            jumlah=800,
            semester=semester,
        )
        page_url = reverse('bendahara:kas_sekolah')

        page_response = self.client.get(page_url, {'semester': semester.pk})
        self.assertContains(page_response, 'non_siswa:Donasi')

        response = self.client.post(page_url, {
            'judul': 'Konsumsi kegiatan',
            'kategori': 'Konsumsi',
            'jumlah': '300',
            'tanggal_pengeluaran': '2026-11-17',
            'semester': str(semester.pk),
            'keterangan': '',
            'alokasi_sumber': 'non_siswa:Donasi',
            'alokasi_nominal': '300',
        })

        self.assertEqual(response.status_code, 302)
        kas_keluar = KasKeluar.objects.get(judul='Konsumsi kegiatan')
        allocation = KasKeluarAlokasi.objects.get(kas_keluar=kas_keluar)
        self.assertIsNone(allocation.jenis_pembayaran)
        self.assertEqual(allocation.kategori_pemasukan_non_siswa, 'Donasi')
        self.assertEqual(allocation.nominal, 300)

        edit_url = reverse('bendahara:kas_keluar_update', args=[kas_keluar.pk])
        edit_response = self.client.get(edit_url)
        self.assertEqual(
            edit_response.context['allocation_form_rows'][0]['source_value'],
            'non_siswa:Donasi',
        )
        update_response = self.client.post(edit_url, {
            'judul': 'Konsumsi kegiatan',
            'kategori': 'Konsumsi',
            'jumlah': '250',
            'tanggal_pengeluaran': '2026-11-17',
            'semester': str(semester.pk),
            'keterangan': '',
            'alokasi_sumber': 'non_siswa:Donasi',
            'alokasi_nominal': '250',
        })
        self.assertEqual(update_response.status_code, 302)
        allocation = KasKeluarAlokasi.objects.get(kas_keluar=kas_keluar)
        self.assertEqual(allocation.nominal, 250)

        summary_response = self.client.get(page_url, {'semester': semester.pk})
        category_row = summary_response.context['pemasukan_non_siswa_alokasi_rows'][0]
        self.assertEqual(category_row['kategori'], 'Donasi')
        self.assertEqual(category_row['masuk'], 800)
        self.assertEqual(category_row['keluar'], 250)
        self.assertEqual(category_row['saldo'], 550)
