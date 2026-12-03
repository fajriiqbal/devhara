from datetime import date

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from bendahara.models import JenisPembayaran, Pembayaran, Semester, Siswa, Tagihan

from .models import Guru


class TeacherPortalTests(TestCase):
    def setUp(self):
        self.semester = Semester.objects.create(
            nama='Ganjil 2026/2027',
            tahun_ajaran='2026/2027',
            semester='Ganjil',
            tanggal_mulai=date(2026, 7, 1),
            tanggal_selesai=date(2026, 12, 31),
            aktif=True,
        )
        self.siswa_wali = Siswa.objects.create(
            nis='GURU-SISWA-001',
            nama='Siswa Kelas Wali',
            kelas='7A',
        )
        self.siswa_lain = Siswa.objects.create(
            nis='GURU-SISWA-002',
            nama='Siswa Kelas Lain',
            kelas='7B',
        )
        self.jenis = JenisPembayaran.objects.create(
            nama='SPP Guru Portal',
            nominal_default=1000,
        )
        self.tagihan_wali = Tagihan.objects.create(
            siswa=self.siswa_wali,
            jenis=self.jenis,
            semester=self.semester,
            nominal=1000,
        )
        self.tagihan_lain = Tagihan.objects.create(
            siswa=self.siswa_lain,
            jenis=self.jenis,
            semester=self.semester,
            nominal=2000,
        )
        Pembayaran.objects.create(tagihan=self.tagihan_wali, jumlah_bayar=250)
        self.guru = Guru.objects.create(
            username='guru-7a',
            nip='1977001',
            nama='Guru Wali',
            kelas_wali='7A',
        )

    def test_creating_teacher_provisions_nip_password_and_forces_password_change(self):
        self.assertEqual(self.guru.user.username, 'guru-7a')
        self.assertTrue(self.guru.user.check_password(self.guru.nip))
        self.assertTrue(self.guru.must_change_password)
        self.assertTrue(self.guru.user.is_active)

    def test_teacher_login_displays_blurred_page_loader(self):
        response = self.client.get(reverse('teachers:login'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="pageLoader"')
        self.assertContains(response, 'backdrop-blur-md')

    def test_teacher_login_requires_password_change_before_accessing_class_data(self):
        response = self.client.post(reverse('teachers:login'), {
            'identifier': self.guru.username,
            'password': self.guru.nip,
        })

        self.assertRedirects(response, reverse('teachers:password_change'))
        response = self.client.get(reverse('teachers:dashboard'))
        self.assertRedirects(response, reverse('teachers:password_change'))

        response = self.client.post(reverse('teachers:password_change'), {
            'old_password': self.guru.nip,
            'new_password1': 'Teacher!Secure2026',
            'new_password2': 'Teacher!Secure2026',
        })

        self.assertRedirects(response, reverse('teachers:dashboard'))
        self.guru.refresh_from_db()
        self.guru.user.refresh_from_db()
        self.assertFalse(self.guru.must_change_password)
        self.assertTrue(self.guru.user.check_password('Teacher!Secure2026'))

    def test_teacher_can_login_using_nip_instead_of_username(self):
        response = self.client.post(reverse('teachers:login'), {
            'identifier': self.guru.nip,
            'password': self.guru.nip,
        })

        self.assertRedirects(response, reverse('teachers:password_change'))
        self.assertEqual(self.client.session['_auth_user_id'], str(self.guru.user_id))

    def test_teacher_login_rejects_wrong_password_for_username_or_nip(self):
        for identifier in (self.guru.username, self.guru.nip):
            with self.subTest(identifier=identifier):
                response = self.client.post(reverse('teachers:login'), {
                    'identifier': identifier,
                    'password': 'wrong-password',
                })

                self.assertEqual(response.status_code, 200)
                self.assertNotIn('_auth_user_id', self.client.session)

    def test_dashboard_only_displays_students_and_bills_in_assigned_class(self):
        self.guru.must_change_password = False
        self.guru.save(update_fields=['must_change_password'])
        self.client.force_login(self.guru.user)

        response = self.client.get(reverse('teachers:dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['total_siswa'], 1)
        self.assertEqual(response.context['total_tagihan'], 1000)
        self.assertEqual(response.context['total_terbayar'], 250)
        self.assertEqual(response.context['total_sisa'], 750)
        self.assertContains(response, 'Siswa Kelas Wali')
        self.assertNotContains(response, 'Siswa Kelas Lain')
        self.assertEqual(len(response.context['siswa_rows'][0]['tagihan_rows']), 1)

    def test_teacher_cannot_select_semester_that_has_only_other_class_data(self):
        other_semester = Semester.objects.create(
            nama='Genap 2026/2027',
            tahun_ajaran='2026/2027',
            semester='Genap',
            tanggal_mulai=date(2027, 1, 1),
            tanggal_selesai=date(2027, 6, 30),
        )
        Tagihan.objects.create(
            siswa=self.siswa_lain,
            jenis=self.jenis,
            semester=other_semester,
            nominal=2000,
        )
        self.guru.must_change_password = False
        self.guru.save(update_fields=['must_change_password'])
        self.client.force_login(self.guru.user)

        response = self.client.get(
            reverse('teachers:dashboard'),
            {'semester': other_semester.pk},
        )

        self.assertEqual(response.status_code, 404)

    def test_inactive_teacher_cannot_login(self):
        self.guru.aktif = False
        self.guru.save()

        response = self.client.post(reverse('teachers:login'), {
            'identifier': self.guru.username,
            'password': self.guru.nip,
        })

        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_username_collision_does_not_create_teacher_or_replace_user(self):
        existing_user = get_user_model().objects.create_user(
            username='already-used',
            password='Existing!Password2026',
        )

        with self.assertRaises(ValidationError):
            Guru.objects.create(
                username='already-used',
                nip='1977002',
                nama='Guru Bentrok',
                kelas_wali='8A',
            )

        self.assertTrue(get_user_model().objects.filter(pk=existing_user.pk).exists())
        self.assertFalse(Guru.objects.filter(nip='1977002').exists())

    def test_class_assignment_is_unique_per_homeroom(self):
        with self.assertRaises(ValidationError):
            Guru.objects.create(
                username='guru-7a-lain',
                nip='1977003',
                nama='Guru Wali Lain',
                kelas_wali='7A',
            )

        self.assertFalse(Guru.objects.filter(username='guru-7a-lain').exists())

    def test_admin_can_create_teacher_account_for_an_existing_class(self):
        admin_user = get_user_model().objects.create_superuser(
            username='admin-test',
            email='admin@example.test',
            password='Admin!Secure2026',
        )
        self.client.force_login(admin_user)

        response = self.client.post(
            reverse('admin:teachers_guru_add'),
            {
                'username': 'guru-7b',
                'nip': '1977004',
                'nama': 'Guru Kelas 7B',
                'kelas_wali': '7B',
                'aktif': 'on',
                '_save': 'Simpan',
            },
        )

        self.assertEqual(response.status_code, 302)
        guru = Guru.objects.get(username='guru-7b')
        self.assertEqual(guru.kelas_wali, '7B')
        self.assertTrue(guru.user.check_password(guru.nip))
        self.assertTrue(guru.must_change_password)

    def test_admin_can_reset_teacher_password_to_nip(self):
        admin_user = get_user_model().objects.create_superuser(
            username='admin-reset',
            email='admin-reset@example.test',
            password='Admin!Secure2026',
        )
        self.guru.user.set_password('PreviouslyChanged!2026')
        self.guru.user.save(update_fields=['password'])
        self.guru.must_change_password = False
        self.guru.save(update_fields=['must_change_password'])
        self.client.force_login(admin_user)

        response = self.client.post(
            reverse('admin:teachers_guru_changelist'),
            {
                'action': 'reset_temporary_password',
                '_selected_action': [str(self.guru.pk)],
            },
        )

        self.assertEqual(response.status_code, 302)
        self.guru.refresh_from_db()
        self.guru.user.refresh_from_db()
        self.assertTrue(self.guru.user.check_password(self.guru.nip))
        self.assertTrue(self.guru.must_change_password)

    def test_logout_requires_post_and_ends_teacher_session(self):
        self.guru.must_change_password = False
        self.guru.save(update_fields=['must_change_password'])
        self.client.force_login(self.guru.user)

        response = self.client.post(reverse('teachers:logout'))

        self.assertRedirects(response, reverse('teachers:login'))
        self.assertNotIn('_auth_user_id', self.client.session)
