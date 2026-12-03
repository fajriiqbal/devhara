from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.template.loader import render_to_string
from django.test import TestCase
from django.test import RequestFactory
from django.urls import reverse
from django.utils.timezone import localdate

from bendahara.models import (
    JenisPembayaran,
    KasKeluar,
    KasKeluarAlokasi,
    Pembayaran,
    PemasukanNonSiswa,
    Semester,
    Siswa,
    Tagihan,
)


class StudentPortalTests(TestCase):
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
            nis='PORTAL-001',
            nama='Siswa Portal',
            kelas='7A',
        )
        jenis = JenisPembayaran.objects.create(nama='SPP Portal', nominal_default=1000)
        tagihan = Tagihan.objects.create(
            siswa=self.siswa,
            jenis=jenis,
            semester=self.semester,
            nominal=1000,
        )
        Pembayaran.objects.create(tagihan=tagihan, jumlah_bayar=250)

    def test_home_student_portal_button_opens_login(self):
        login_url = reverse('student_login')
        response = self.client.get(reverse('home'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'href="{login_url}"')
        login_response = self.client.get(login_url)
        self.assertEqual(login_response.status_code, 200)
        self.assertContains(login_response, 'id="pageLoader"')
        self.assertContains(login_response, 'backdrop-blur-md')

    def test_home_teacher_portal_card_links_to_teacher_login(self):
        response = self.client.get(reverse('home'))
        teacher_login_url = reverse('teachers:login')

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'href="{teacher_login_url}"')
        self.assertContains(response, 'Masuk Portal Guru')
        self.assertNotContains(response, 'Segera Hadir')
        self.assertEqual(self.client.get(teacher_login_url).status_code, 200)

    def test_siswa_account_uses_nis_credentials_and_sees_only_own_bills(self):
        other_siswa = Siswa.objects.create(
            nis='PORTAL-002',
            nama='Siswa Lain',
            kelas='8A',
        )
        jenis = JenisPembayaran.objects.first()
        Tagihan.objects.create(
            siswa=other_siswa,
            jenis=jenis,
            semester=self.semester,
            nominal=900,
        )

        self.assertEqual(self.siswa.user.username, self.siswa.nis)
        self.assertTrue(self.siswa.user.check_password(self.siswa.nis))
        response = self.client.post(reverse('student_login'), {
            'username': self.siswa.nis,
            'password': self.siswa.nis,
        })

        self.assertRedirects(response, reverse('student_dashboard'))
        response = self.client.get(reverse('student_dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Siswa Portal')
        self.assertNotContains(response, 'Siswa Lain')
        self.assertEqual(response.context['total_tagihan'], 1000)
        self.assertEqual(response.context['total_terbayar'], 250)
        self.assertEqual(response.context['total_sisa'], 750)

    def test_unlinked_student_can_provision_account_with_initial_nis_password(self):
        student_user = self.siswa.user
        Siswa.objects.filter(pk=self.siswa.pk).update(user=None)
        student_user.delete()

        response = self.client.post(reverse('student_login'), {
            'username': self.siswa.nis,
            'password': self.siswa.nis,
        })

        self.assertRedirects(response, reverse('student_dashboard'))
        self.siswa.refresh_from_db()
        self.assertIsNotNone(self.siswa.user_id)
        self.assertTrue(self.siswa.user.check_password(self.siswa.nis))

    def test_unlinked_student_is_not_provisioned_with_wrong_password(self):
        student_user = self.siswa.user
        Siswa.objects.filter(pk=self.siswa.pk).update(user=None)
        student_user.delete()

        response = self.client.post(reverse('student_login'), {
            'username': self.siswa.nis,
            'password': 'not-the-nis',
        })

        self.assertEqual(response.status_code, 200)
        self.assertFalse(get_user_model().objects.filter(username=self.siswa.nis).exists())
        self.siswa.refresh_from_db()
        self.assertIsNone(self.siswa.user_id)

    def test_inactive_unlinked_student_cannot_provision_an_account(self):
        student_user = self.siswa.user
        Siswa.objects.filter(pk=self.siswa.pk).update(user=None, aktif=False)
        student_user.delete()

        response = self.client.post(reverse('student_login'), {
            'username': self.siswa.nis,
            'password': self.siswa.nis,
        })

        self.assertEqual(response.status_code, 200)
        self.assertFalse(get_user_model().objects.filter(username=self.siswa.nis).exists())
        self.siswa.refresh_from_db()
        self.assertIsNone(self.siswa.user_id)

    def test_unlinked_student_does_not_claim_an_existing_username(self):
        student_user = self.siswa.user
        Siswa.objects.filter(pk=self.siswa.pk).update(user=None)
        student_user.delete()
        existing_user = get_user_model().objects.create_user(
            username=self.siswa.nis,
            password=self.siswa.nis,
        )

        response = self.client.post(reverse('student_login'), {
            'username': self.siswa.nis,
            'password': self.siswa.nis,
        })

        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.siswa.refresh_from_db()
        self.assertIsNone(self.siswa.user_id)
        self.assertFalse(Siswa.objects.filter(user=existing_user).exists())

    def test_profile_can_leave_password_unchanged_or_change_it(self):
        profile_url = reverse('student_profile')
        self.client.force_login(self.siswa.user)

        unchanged_response = self.client.post(profile_url, {
            'change_password': '',
            'current_password': '',
            'new_password1': '',
            'new_password2': '',
        })
        self.assertRedirects(unchanged_response, profile_url)
        self.assertTrue(self.siswa.user.check_password(self.siswa.nis))

        new_password = 'ExtremelySafe!P4ssword2026'
        changed_response = self.client.post(profile_url, {
            'change_password': 'on',
            'current_password': self.siswa.nis,
            'new_password1': new_password,
            'new_password2': new_password,
        })
        self.assertRedirects(changed_response, profile_url)
        self.siswa.user.refresh_from_db()
        self.assertTrue(self.siswa.user.check_password(new_password))
        self.assertEqual(self.client.get(reverse('student_dashboard')).status_code, 200)

    def test_dashboard_uses_student_layout_and_displays_due_date(self):
        tagihan = Tagihan.objects.get(siswa=self.siswa)
        tagihan.jatuh_tempo = localdate() + timedelta(days=3)
        tagihan.save(update_fields=['jatuh_tempo'])
        self.client.force_login(self.siswa.user)

        response = self.client.get(reverse('student_dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'student-bottom-nav')
        self.assertContains(response, 'Mendekati jatuh tempo')
        self.assertContains(response, 'Lihat rincian lengkap')
        self.assertContains(response, 'Tercatat')
        self.assertContains(response, f'data-due-date="{tagihan.jatuh_tempo.isoformat()}"')

    def test_profile_uses_student_layout_and_keeps_logout_available(self):
        self.client.force_login(self.siswa.user)

        response = self.client.get(reverse('student_profile'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'student-bottom-nav')
        self.assertContains(response, 'Simpan Perubahan')
        self.assertContains(response, reverse('student_logout'))
        self.assertContains(response, 'student-portal.css')

    def test_logout_ends_student_session(self):
        self.client.force_login(self.siswa.user)

        response = self.client.post(reverse('student_logout'))

        self.assertRedirects(response, reverse('student_login'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_password_change_requires_current_password(self):
        self.client.force_login(self.siswa.user)
        response = self.client.post(reverse('student_profile'), {
            'change_password': 'on',
            'current_password': 'not-the-current-password',
            'new_password1': 'ExtremelySafe!P4ssword2026',
            'new_password2': 'ExtremelySafe!P4ssword2026',
        })

        self.assertEqual(response.status_code, 200)
        self.siswa.user.refresh_from_db()
        self.assertTrue(self.siswa.user.check_password(self.siswa.nis))

    def test_inactive_student_cannot_login_and_account_is_disabled(self):
        self.siswa.aktif = False
        self.siswa.save()
        self.siswa.user.refresh_from_db()

        self.assertFalse(self.siswa.user.is_active)
        response = self.client.post(reverse('student_login'), {
            'username': self.siswa.nis,
            'password': self.siswa.nis,
        })
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_student_account_creation_rejects_an_existing_username_collision(self):
        User = get_user_model()
        User.objects.create_user(username='COLLISION-001', password='an-existing-password')

        with self.assertRaises(ValidationError):
            Siswa.objects.create(
                nis='COLLISION-001',
                nama='Siswa Bentrok',
                kelas='7A',
            )

        self.assertFalse(Siswa.objects.filter(nis='COLLISION-001').exists())

    def test_updating_nis_keeps_custom_password_but_syncs_initial_password(self):
        self.siswa.nis = 'PORTAL-003'
        self.siswa.save()
        self.siswa.user.refresh_from_db()
        self.assertEqual(self.siswa.user.username, 'PORTAL-003')
        self.assertTrue(self.siswa.user.check_password('PORTAL-003'))

        self.siswa.user.set_password('Custom!Password2026')
        self.siswa.user.save(update_fields=['password'])
        self.siswa.nis = 'PORTAL-004'
        self.siswa.save()
        self.siswa.user.refresh_from_db()
        self.assertEqual(self.siswa.user.username, 'PORTAL-004')
        self.assertTrue(self.siswa.user.check_password('Custom!Password2026'))


class StudentBaseTemplateTests(TestCase):
    def test_student_layout_renders_existing_student_navigation_routes(self):
        request = RequestFactory().get('/siswa/')
        html = render_to_string('core/student_base.html', {}, request=request)

        self.assertIn('Navigasi utama siswa', html)
        self.assertIn('/siswa/#beranda', html)
        self.assertIn('/siswa/#tagihan', html)
        self.assertIn('/siswa/#riwayat', html)
        self.assertIn('/siswa/profil/', html)
        self.assertIn('/siswa/logout/', html)


class MonitoringBendaharaTests(TestCase):
    def test_monitoring_includes_non_student_income_and_category_allocations(self):
        semester = Semester.objects.create(
            nama='Ganjil 2026/2027',
            tahun_ajaran='2026/2027',
            semester='Ganjil',
            tanggal_mulai=date(2026, 7, 1),
            tanggal_selesai=date(2026, 12, 31),
            aktif=True,
        )
        siswa = Siswa.objects.create(nis='MON-001', nama='Siswa Monitoring', kelas='7A')
        jenis = JenisPembayaran.objects.create(nama='SPP Monitoring', nominal_default=1000)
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
        kas_keluar = KasKeluar.objects.create(
            judul='Konsumsi kegiatan',
            kategori='Konsumsi',
            jumlah=100,
            semester=semester,
        )
        KasKeluarAlokasi.objects.create(
            kas_keluar=kas_keluar,
            kategori_pemasukan_non_siswa='Donasi',
            nominal=100,
        )

        response = self.client.get(reverse('monitoring_bendahara'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['total_target_masuk'], 1000)
        self.assertEqual(response.context['total_pembayaran_siswa'], 200)
        self.assertEqual(response.context['total_pemasukan_non_siswa'], 500)
        self.assertEqual(response.context['total_kas_masuk'], 700)
        self.assertEqual(response.context['total_sisa'], 800)
        self.assertEqual(response.context['total_pengeluaran'], 100)
        self.assertEqual(response.context['saldo_aktual'], 600)

        category_row = response.context['non_student_category_summary_rows'][0]
        self.assertEqual(category_row['kategori'], 'Donasi')
        self.assertEqual(category_row['masuk'], 500)
        self.assertEqual(category_row['keluar'], 100)
        self.assertEqual(category_row['saldo'], 400)
        self.assertContains(response, 'Pemasukan Non-Siswa - Donasi')
