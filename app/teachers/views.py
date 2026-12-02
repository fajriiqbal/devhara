from functools import wraps

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from bendahara.models import Semester, Siswa, Tagihan

from .forms import GuruLoginForm
from .models import Guru


def teacher_required(view_func):
    @wraps(view_func)
    @login_required(login_url='teachers:login')
    def wrapped(request, *args, **kwargs):
        guru = Guru.objects.filter(user=request.user, aktif=True).first()
        if guru is None:
            messages.error(request, 'Akun ini tidak memiliki akses ke portal wali kelas.')
            return redirect('teachers:login')
        request.guru_profile = guru
        return view_func(request, *args, **kwargs)

    return wrapped


def teacher_login(request):
    if request.user.is_authenticated:
        guru = Guru.objects.filter(user=request.user, aktif=True).first()
        if guru:
            if guru.must_change_password:
                return redirect('teachers:password_change')
            return redirect('teachers:dashboard')

    form = GuruLoginForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        identifier = form.cleaned_data['identifier']
        guru = (
            Guru.objects.select_related('user')
            .filter(username=identifier, aktif=True)
            .first()
        )
        if guru is None:
            guru = (
                Guru.objects.select_related('user')
                .filter(nip=identifier, aktif=True)
                .first()
            )

        user = None
        if guru and guru.user and guru.user.is_active:
            user = authenticate(
                request,
                username=guru.user.get_username(),
                password=form.cleaned_data['password'],
            )

        if user and guru and user.pk == guru.user_id:
            login(request, user)
            if guru.must_change_password:
                return redirect('teachers:password_change')
            return redirect('teachers:dashboard')
        form.add_error(None, 'Username atau kata sandi tidak sesuai, atau akun tidak aktif.')

    return render(request, 'teachers/login.html', {'form': form})


@teacher_required
def teacher_dashboard(request):
    guru = request.guru_profile
    if guru.must_change_password:
        return redirect('teachers:password_change')

    semester_queryset = Semester.objects.filter(
        tagihan_set__siswa__kelas=guru.kelas_wali,
    ).distinct().order_by('-tanggal_mulai')
    selected_semester = (
        semester_queryset.filter(aktif=True).first()
        or semester_queryset.first()
    )
    semester_id = request.GET.get('semester')
    if semester_id:
        selected_semester = get_object_or_404(semester_queryset, pk=semester_id)

    siswa_list = list(
        Siswa.objects.filter(aktif=True, kelas=guru.kelas_wali).order_by('nama', 'nis')
    )
    tagihan_rows_by_siswa = {siswa.pk: [] for siswa in siswa_list}
    total_tagihan = 0
    total_terbayar = 0
    total_sisa = 0

    tagihan_queryset = Tagihan.objects.none()
    if selected_semester and siswa_list:
        tagihan_queryset = (
            Tagihan.objects.filter(siswa__in=siswa_list, semester=selected_semester)
            .select_related('siswa', 'jenis', 'semester')
            .annotate(
                portal_total_terbayar=Coalesce(Sum('pembayaran_set__jumlah_bayar'), 0)
            )
            .order_by('siswa__nama', 'jenis__nama', 'urutan_periode', 'pk')
        )

    for tagihan in tagihan_queryset:
        paid = tagihan.portal_total_terbayar
        remaining = max(tagihan.nominal - paid, 0)
        status = (
            'Lunas' if paid >= tagihan.nominal
            else 'Cicilan' if paid > 0
            else 'Belum Bayar'
        )
        tagihan_rows_by_siswa[tagihan.siswa_id].append({
            'tagihan': tagihan,
            'total_terbayar': paid,
            'sisa': remaining,
            'status': status,
        })
        total_tagihan += tagihan.nominal
        total_terbayar += paid
        total_sisa += remaining

    siswa_rows = [
        {
            'siswa': siswa,
            'tagihan_rows': tagihan_rows_by_siswa[siswa.pk],
            'total_tagihan': sum(row['tagihan'].nominal for row in tagihan_rows_by_siswa[siswa.pk]),
            'total_terbayar': sum(row['total_terbayar'] for row in tagihan_rows_by_siswa[siswa.pk]),
            'total_sisa': sum(row['sisa'] for row in tagihan_rows_by_siswa[siswa.pk]),
        }
        for siswa in siswa_list
    ]

    return render(request, 'teachers/dashboard.html', {
        'guru': guru,
        'semester_list': semester_queryset,
        'selected_semester': selected_semester,
        'siswa_rows': siswa_rows,
        'total_siswa': len(siswa_rows),
        'total_tagihan': total_tagihan,
        'total_terbayar': total_terbayar,
        'total_sisa': total_sisa,
    })


@teacher_required
def teacher_password_change(request):
    guru = request.guru_profile
    form = PasswordChangeForm(request.user, request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        guru.must_change_password = False
        guru.save(update_fields=['must_change_password'])
        update_session_auth_hash(request, user)
        messages.success(request, 'Kata sandi berhasil diperbarui.')
        return redirect('teachers:dashboard')

    return render(request, 'teachers/password_change.html', {
        'guru': guru,
        'form': form,
    })


@teacher_required
@require_POST
def teacher_logout(request):
    logout(request)
    return redirect('teachers:login')
