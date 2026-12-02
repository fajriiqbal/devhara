from io import BytesIO
from datetime import date

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from openpyxl import Workbook, load_workbook

from teachers.models import Guru
from .forms import PemasukanNonSiswaForm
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
from .views import get_cash_position_summary, get_kas_summary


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
        self.assertFalse(response.context['form'].fields['siswa'].widget.is_hidden)
        rows = [
            row
            for group in response.context['pembayaran_groups']
            for row in group['rows']
        ]
        self.assertEqual([row['tagihan'].pk for row in rows], [self.tagihan_tersisa.pk])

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
