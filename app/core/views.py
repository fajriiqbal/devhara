import logging
from functools import wraps

from django.contrib import messages
from django.contrib.auth import (
    authenticate,
    get_user_model,
    login,
    logout,
    update_session_auth_hash,
)
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Prefetch, Sum
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.timezone import localdate
from django.views.decorators.http import require_POST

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
from .forms import StudentLoginForm, StudentProfileForm


logger = logging.getLogger(__name__)


def student_required(view_func):
    @wraps(view_func)
    @login_required(login_url='student_login')
    def wrapped(request, *args, **kwargs):
        siswa = Siswa.objects.filter(user=request.user, aktif=True).first()
        if siswa is None:
            logout(request)
            messages.error(request, 'Akun ini tidak memiliki akses ke portal siswa.')
            return redirect('student_login')
        request.student_profile = siswa
        return view_func(request, *args, **kwargs)

    return wrapped


def home(request):
    semester_aktif = Semester.objects.filter(aktif=True).first()
    return render(request, 'core/home.html', {
        'semester_aktif': semester_aktif,
    })


def _provision_missing_student_account(request, nis, password):
    if password != nis:
        return None

    with transaction.atomic():
        siswa = (
            Siswa.objects.select_for_update()
            .filter(nis=nis, aktif=True, user__isnull=True)
            .first()
        )
        if siswa is None:
            return None

        User = get_user_model()
        if User.objects.filter(username=nis).exists():
            logger.warning(
                'Cannot provision student account for Siswa #%s: username is already in use.',
                siswa.pk,
            )
            return None

        siswa.save()

    return authenticate(request, username=nis, password=password)


def student_login(request):
    if request.user.is_authenticated and Siswa.objects.filter(
        user=request.user,
        aktif=True,
    ).exists():
        return redirect('student_dashboard')

    form = StudentLoginForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        nis = form.cleaned_data['username']
        password = form.cleaned_data['password']
        user = authenticate(
            request,
            username=nis,
            password=password,
        )
        if user is None:
            user = _provision_missing_student_account(request, nis, password)
        if user and Siswa.objects.filter(user=user, aktif=True).exists():
            login(request, user)
            return redirect('student_dashboard')
        form.add_error(None, 'NIS atau kata sandi tidak sesuai, atau akun tidak aktif.')

    return render(request, 'core/student_login.html', {'form': form})


@student_required
def student_dashboard(request):
    siswa = request.student_profile
    semester_queryset = Semester.objects.filter(
        tagihan_set__siswa=siswa,
    ).distinct().order_by('-tanggal_mulai')
    selected_semester = semester_queryset.filter(aktif=True).first() or semester_queryset.first()
    semester_id = request.GET.get('semester')
    if semester_id:
        selected_semester = get_object_or_404(semester_queryset, pk=semester_id)

    tagihan_queryset = (
        Tagihan.objects.filter(siswa=siswa)
        .select_related('jenis', 'semester')
        .annotate(portal_total_terbayar=Coalesce(Sum('pembayaran_set__jumlah_bayar'), 0))
    )
    if selected_semester:
        tagihan_queryset = tagihan_queryset.filter(semester=selected_semester)
    tagihan_items = list(tagihan_queryset.order_by('jenis__nama', 'urutan_periode', 'pk'))
    tagihan_rows = []
    for tagihan in tagihan_items:
        total_terbayar = tagihan.portal_total_terbayar
        tagihan_rows.append({
            'tagihan': tagihan,
            'total_terbayar': total_terbayar,
            'sisa': max(tagihan.nominal - total_terbayar, 0),
            'status': (
                'Lunas' if total_terbayar >= tagihan.nominal
                else 'Cicilan' if total_terbayar > 0
                else 'Belum Bayar'
            ),
        })

    pembayaran_queryset = Pembayaran.objects.filter(
        tagihan__siswa=siswa,
    ).select_related('tagihan__jenis', 'tagihan__semester').order_by('-tanggal_bayar')
    if selected_semester:
        pembayaran_queryset = pembayaran_queryset.filter(tagihan__semester=selected_semester)

    context = {
        'siswa': siswa,
        'semester_list': semester_queryset,
        'selected_semester': selected_semester,
        'tagihan_rows': tagihan_rows,
        'total_tagihan': sum(item.nominal for item in tagihan_items),
        'total_terbayar': sum(row['total_terbayar'] for row in tagihan_rows),
        'total_sisa': sum(row['sisa'] for row in tagihan_rows),
        'pembayaran_items': list(pembayaran_queryset[:10]),
    }
    return render(request, 'core/student_dashboard.html', context)


@require_POST
def student_logout(request):
    logout(request)
    return redirect('student_login')


@student_required
def student_profile(request):
    siswa = request.student_profile
    form = StudentProfileForm(
        request.POST or None,
        user=request.user,
    )
    if request.method == 'POST' and form.is_valid():
        if form.cleaned_data['change_password']:
            request.user.set_password(form.cleaned_data['new_password1'])
            request.user.save(update_fields=['password'])
            update_session_auth_hash(request, request.user)
            messages.success(request, 'Kata sandi berhasil diperbarui.')
        else:
            messages.info(request, 'Profil tidak berubah.')
        return redirect('student_profile')

    return render(request, 'core/student_profile.html', {
        'siswa': siswa,
        'form': form,
    })


def monitoring_bendahara(request):
    today = localdate()
    semester_aktif = Semester.objects.filter(aktif=True).first()

    if semester_aktif:
        tagihan_queryset = (
            Tagihan.objects.filter(semester=semester_aktif)
            .select_related('siswa', 'jenis', 'semester')
            .prefetch_related('pembayaran_set')
        )
        pembayaran_queryset = (
            Pembayaran.objects.select_related(
                'transaksi',
                'tagihan__siswa',
                'tagihan__jenis',
                'tagihan__semester',
            )
            .filter(tagihan__semester=semester_aktif)
            .order_by('-tanggal_bayar')
        )
        kas_keluar_queryset = (
            KasKeluar.objects.filter(semester=semester_aktif)
            .select_related('jenis_pembayaran')
            .prefetch_related('alokasi_set__jenis_pembayaran')
            .order_by('-tanggal_pengeluaran', '-id')
        )
        pemasukan_non_siswa_queryset = (
            PemasukanNonSiswa.objects.filter(semester=semester_aktif)
            .order_by('-tanggal_pemasukan', '-id')
        )
    else:
        tagihan_queryset = Tagihan.objects.none()
        pembayaran_queryset = Pembayaran.objects.none()
        kas_keluar_queryset = KasKeluar.objects.none()
        pemasukan_non_siswa_queryset = PemasukanNonSiswa.objects.none()

    tagihan_items = list(tagihan_queryset)
    pembayaran_items = list(pembayaran_queryset[:8])
    kas_keluar_items = list(kas_keluar_queryset[:6])
    pemasukan_non_siswa_items = list(pemasukan_non_siswa_queryset[:6])

    total_siswa_aktif = Siswa.objects.filter(aktif=True).count()
    total_jenis_pembayaran_aktif = JenisPembayaran.objects.filter(aktif=True).count()
    total_tagihan = len(tagihan_items)
    total_target_masuk = sum(tagihan.nominal for tagihan in tagihan_items)
    total_pembayaran_siswa = sum(tagihan.total_terbayar for tagihan in tagihan_items)
    total_pemasukan_non_siswa = pemasukan_non_siswa_queryset.aggregate(
        total=Coalesce(Sum('jumlah'), 0)
    )['total']
    total_kas_masuk = total_pembayaran_siswa + total_pemasukan_non_siswa
    total_sisa = max(total_target_masuk - total_pembayaran_siswa, 0)
    total_pengeluaran = sum(item.jumlah for item in kas_keluar_queryset)
    saldo_aktual = total_kas_masuk - total_pengeluaran

    non_student_category_income_rows = (
        pemasukan_non_siswa_queryset.exclude(kategori='')
        .values('kategori')
        .annotate(total=Coalesce(Sum('jumlah'), 0))
    )
    non_student_category_summary = {
        row['kategori']: {
            'kategori': row['kategori'],
            'masuk': row['total'],
            'keluar': 0,
        }
        for row in non_student_category_income_rows
    }
    non_student_allocations = []
    if semester_aktif:
        non_student_allocations = (
            KasKeluarAlokasi.objects.filter(
                kas_keluar__semester=semester_aktif,
                kategori_pemasukan_non_siswa__isnull=False,
            )
            .values('kategori_pemasukan_non_siswa')
            .annotate(total=Coalesce(Sum('nominal'), 0))
        )
    for row in non_student_allocations:
        category = row['kategori_pemasukan_non_siswa']
        category_summary = non_student_category_summary.setdefault(category, {
            'kategori': category,
            'masuk': 0,
            'keluar': 0,
        })
        category_summary['keluar'] = row['total']
    non_student_category_summary_rows = list(non_student_category_summary.values())
    for row in non_student_category_summary_rows:
        row['saldo'] = row['masuk'] - row['keluar']
    non_student_category_summary_rows.sort(
        key=lambda row: (row['masuk'], row['kategori'].casefold()),
        reverse=True,
    )

    for kas_keluar in kas_keluar_items:
        allocations = list(kas_keluar.alokasi_set.all())
        if allocations:
            kas_keluar.monitoring_allocation_rows = [
                {
                    'label': (
                        f'Jenis Pembayaran - {allocation.jenis_pembayaran.nama}'
                        if allocation.jenis_pembayaran_id
                        else f'Pemasukan Non-Siswa - {allocation.kategori_pemasukan_non_siswa}'
                    ),
                    'nominal': allocation.nominal,
                }
                for allocation in allocations
            ]
        elif kas_keluar.jenis_pembayaran_id:
            kas_keluar.monitoring_allocation_rows = [{
                'label': f'Jenis Pembayaran - {kas_keluar.jenis_pembayaran.nama}',
                'nominal': kas_keluar.jumlah,
            }]
        else:
            kas_keluar.monitoring_allocation_rows = []

    siswa_objects = (
        Siswa.objects.filter(aktif=True)
        .prefetch_related(
            Prefetch(
                'tagihan_set',
                queryset=tagihan_queryset,
            )
        )
        .order_by('nama')
    )

    siswa_tunggakan = []
    pondok_summary_map = {}
    for siswa in siswa_objects:
        siswa_tagihan = list(siswa.tagihan_set.all())
        if not siswa_tagihan:
            continue

        siswa_total_sisa = sum(tagihan.sisa_tagihan for tagihan in siswa_tagihan)
        if siswa_total_sisa > 0:
            siswa_tunggakan.append({
                'siswa': siswa,
                'total_sisa': siswa_total_sisa,
                'jumlah_item': sum(1 for tagihan in siswa_tagihan if tagihan.sisa_tagihan > 0),
            })

            pondok_key = siswa.pondok or 'Belum Diisi'
            if pondok_key not in pondok_summary_map:
                pondok_summary_map[pondok_key] = {
                    'pondok': pondok_key,
                    'jumlah_siswa': 0,
                    'total_sisa': 0,
                }
            pondok_summary_map[pondok_key]['jumlah_siswa'] += 1
            pondok_summary_map[pondok_key]['total_sisa'] += siswa_total_sisa

    siswa_tunggakan.sort(key=lambda item: item['total_sisa'], reverse=True)
    pondok_summary_rows = sorted(
        pondok_summary_map.values(),
        key=lambda item: item['total_sisa'],
        reverse=True,
    )

    jenis_summary_map = {}
    for tagihan in tagihan_items:
        jenis_summary_map.setdefault(tagihan.jenis_id, {
            'jenis': tagihan.jenis,
            'target': 0,
            'masuk': 0,
            'sisa': 0,
        })
        jenis_summary_map[tagihan.jenis_id]['target'] += tagihan.nominal
        jenis_summary_map[tagihan.jenis_id]['masuk'] += tagihan.total_terbayar
        jenis_summary_map[tagihan.jenis_id]['sisa'] += tagihan.sisa_tagihan
    jenis_summary_rows = sorted(jenis_summary_map.values(), key=lambda item: item['target'], reverse=True)

    context = {
        'today': today,
        'semester_aktif': semester_aktif,
        'total_siswa_aktif': total_siswa_aktif,
        'total_jenis_pembayaran_aktif': total_jenis_pembayaran_aktif,
        'total_tagihan': total_tagihan,
        'total_target_masuk': total_target_masuk,
        'total_pembayaran_siswa': total_pembayaran_siswa,
        'total_pemasukan_non_siswa': total_pemasukan_non_siswa,
        'total_kas_masuk': total_kas_masuk,
        'total_sisa': total_sisa,
        'total_pengeluaran': total_pengeluaran,
        'saldo_aktual': saldo_aktual,
        'pembayaran_items': pembayaran_items,
        'pemasukan_non_siswa_items': pemasukan_non_siswa_items,
        'non_student_category_summary_rows': non_student_category_summary_rows,
        'kas_keluar_items': kas_keluar_items,
        'siswa_tunggakan': siswa_tunggakan[:8],
        'pondok_summary_rows': pondok_summary_rows[:8],
        'jenis_summary_rows': jenis_summary_rows[:8],
    }
    return render(request, 'core/monitoring_bendahara.html', context)
