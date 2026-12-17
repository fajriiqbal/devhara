from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Count
from itertools import zip_longest

from .models import (
    JenisPembayaran,
    KasKeluar,
    KATEGORI_DANA_BOS,
    Pembayaran,
    PemasukanNonSiswa,
    Semester,
    Siswa,
    Tagihan,
)


def positive_integer_attrs(*, placeholder):
    return {
        'min': '1',
        'step': '1',
        'inputmode': 'numeric',
        'placeholder': placeholder,
        'autocomplete': 'off',
    }


def currency_input_attrs(*, placeholder):
    attrs = positive_integer_attrs(placeholder=placeholder)
    attrs['data-currency-input'] = 'true'
    return attrs


class LoginForm(forms.Form):
    username = forms.CharField(label='Username', max_length=150)
    password = forms.CharField(label='Password', widget=forms.PasswordInput)


class SiswaForm(forms.ModelForm):
    class Meta:
        model = Siswa
        fields = ['nis', 'nama', 'kelas', 'pondok', 'aktif']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['nis'].label = 'NIS / Username Awal'
        self.fields['nis'].help_text = (
            'Akun portal siswa dibuat otomatis dengan username NIS dan kata sandi awal yang sama.'
        )

    def clean_nis(self):
        nis = self.cleaned_data['nis']
        User = get_user_model()
        users = User.objects.filter(username=nis)
        if self.instance.user_id:
            users = users.exclude(pk=self.instance.user_id)
        if users.exists():
            raise forms.ValidationError(
                'NIS ini sudah digunakan sebagai username akun lain.'
            )
        return nis


class JenisPembayaranForm(forms.ModelForm):
    class Meta:
        model = JenisPembayaran
        fields = [
            'nama',
            'nominal_default',
            'target_kelas',
            'deskripsi',
            'aktif',
            'wajib_per_semester',
            'is_bulanan',
            'jumlah_bulan_per_semester',
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['nama'].widget.attrs.update({
            'placeholder': 'Contoh: SPP, Jemputan, Wisuda',
        })
        self.fields['nominal_default'].widget.attrs.update(
            currency_input_attrs(placeholder='Masukkan nominal default')
        )
        self.fields['jumlah_bulan_per_semester'].widget.attrs.update({
            'min': '1',
            'step': '1',
            'inputmode': 'numeric',
            'placeholder': 'Contoh: 6',
            'autocomplete': 'off',
        })
        self.fields['target_kelas'].label = 'Berlaku untuk kelas'
        self.fields['target_kelas'].help_text = (
            'Pilih "Semua Kelas" jika tagihan ini berlaku umum, atau batasi untuk kelas tertentu seperti kelas 9.'
        )
        self.fields['wajib_per_semester'].label = 'Muncul setiap semester'
        self.fields['wajib_per_semester'].help_text = (
            'Aktifkan jika tagihan ini perlu otomatis dibuat saat siswa baru ditambahkan pada semester aktif.'
        )
        self.fields['is_bulanan'].label = 'Gunakan tagihan per bulan'
        self.fields['jumlah_bulan_per_semester'].label = 'Jumlah bulan per semester'
        self.fields['jumlah_bulan_per_semester'].help_text = (
            'Dipakai saat jenis pembayaran dibuat bulanan, misalnya SPP 6 bulan.'
        )

    def clean_nominal_default(self):
        nominal = self.cleaned_data.get('nominal_default')
        if nominal is None or nominal <= 0:
            raise forms.ValidationError('Nominal default harus lebih dari 0.')
        return nominal

    def clean_jumlah_bulan_per_semester(self):
        jumlah = self.cleaned_data.get('jumlah_bulan_per_semester') or 0
        if jumlah <= 0:
            raise forms.ValidationError('Jumlah bulan per semester harus lebih dari 0.')
        return jumlah


class SemesterForm(forms.ModelForm):
    class Meta:
        model = Semester
        fields = ['nama', 'tahun_ajaran', 'semester', 'tanggal_mulai', 'tanggal_selesai', 'aktif']
        widgets = {
            'tanggal_mulai': forms.DateInput(attrs={'type': 'date'}),
            'tanggal_selesai': forms.DateInput(attrs={'type': 'date'}),
        }

    def clean(self):
        cleaned_data = super().clean()
        tanggal_mulai = cleaned_data.get('tanggal_mulai')
        tanggal_selesai = cleaned_data.get('tanggal_selesai')

        if tanggal_mulai and tanggal_selesai and tanggal_mulai > tanggal_selesai:
            raise forms.ValidationError("Tanggal mulai harus lebih kecil dari tanggal selesai.")

        return cleaned_data


class TagihanForm(forms.ModelForm):
    class Meta:
        model = Tagihan
        fields = ['siswa', 'jenis', 'semester', 'nominal', 'periode', 'jatuh_tempo', 'catatan']
        widgets = {
            'jatuh_tempo': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['nominal'].widget.attrs.update(
            currency_input_attrs(placeholder='Masukkan nominal tagihan')
        )
        self.fields['periode'].widget.attrs.update({
            'placeholder': 'Contoh: Juli 2026',
        })

    def clean_nominal(self):
        nominal = self.cleaned_data.get('nominal')
        if nominal is None or nominal <= 0:
            raise forms.ValidationError('Nominal tagihan harus lebih dari 0.')
        return nominal


class PembayaranForm(forms.ModelForm):
    class Meta:
        model = Pembayaran
        fields = ['tagihan', 'jumlah_bayar', 'metode', 'keterangan']

    def __init__(self, *args, **kwargs):
        siswa_id = kwargs.pop('siswa_id', None)
        tagihan_id = kwargs.pop('tagihan_id', None)
        semester_id = kwargs.pop('semester_id', None)
        super().__init__(*args, **kwargs)
        self.fields['jumlah_bayar'].widget.attrs.update(
            currency_input_attrs(placeholder='Masukkan jumlah bayar')
        )
        if not semester_id:
            active_semester = Semester.objects.filter(aktif=True).first()
            semester_id = active_semester.pk if active_semester else None

        base_queryset = Tagihan.objects.select_related('siswa', 'jenis', 'semester').order_by(
            'siswa__nama', 'jenis__nama', 'semester__nama'
        )
        if siswa_id:
            base_queryset = base_queryset.filter(siswa_id=siswa_id)
        if semester_id:
            base_queryset = base_queryset.filter(semester_id=semester_id)

        available_tagihan = [
            tagihan.pk
            for tagihan in base_queryset
            if tagihan.sisa_tagihan > 0
        ]
        self.fields['tagihan'].queryset = Tagihan.objects.select_related(
            'siswa', 'jenis', 'semester'
        ).filter(pk__in=available_tagihan).order_by('siswa__nama', 'jenis__nama', 'semester__nama')
        self.fields['tagihan'].label_from_instance = self._tagihan_label

        if tagihan_id and self.fields['tagihan'].queryset.filter(pk=tagihan_id).exists():
            self.fields['tagihan'].initial = tagihan_id
            selected_tagihan = self.fields['tagihan'].queryset.get(pk=tagihan_id)
            self.fields['jumlah_bayar'].initial = selected_tagihan.sisa_tagihan

    def _tagihan_label(self, obj):
        return (
            f"{obj.siswa.nama} - {obj.jenis.nama} - {obj.semester.nama} - "
            f"Sisa Rp {obj.sisa_tagihan:,}"
        )

    def clean(self):
        cleaned_data = super().clean()
        tagihan = cleaned_data.get('tagihan')
        jumlah_bayar = cleaned_data.get('jumlah_bayar')

        if not tagihan or jumlah_bayar is None:
            return cleaned_data

        if jumlah_bayar <= 0:
            self.add_error('jumlah_bayar', 'Jumlah bayar harus lebih dari 0.')
        elif jumlah_bayar > tagihan.sisa_tagihan:
            self.add_error(
                'jumlah_bayar',
                f'Jumlah bayar melebihi sisa tagihan Rp {tagihan.sisa_tagihan:,}.',
            )

        return cleaned_data


class PembayaranMultiForm(forms.Form):
    siswa = forms.ModelChoiceField(
        queryset=Siswa.objects.filter(aktif=True).order_by('nama'),
        label='Siswa',
        empty_label='Pilih siswa',
        widget=forms.HiddenInput(),
    )
    kelas_siswa = forms.CharField(required=False, widget=forms.HiddenInput())
    semester = forms.ModelChoiceField(
        queryset=Semester.objects.all().order_by('-tanggal_mulai'),
        label='Semester',
        required=False,
        empty_label='Pilih semester',
    )
    metode = forms.CharField(label='Metode', max_length=50, required=False)
    keterangan = forms.CharField(label='Keterangan', required=False, widget=forms.Textarea)

    def __init__(self, *args, **kwargs):
        siswa_id = kwargs.pop('siswa_id', None)
        semester_id = kwargs.pop('semester_id', None)
        kelas_siswa = kwargs.pop('kelas_siswa', None)
        super().__init__(*args, **kwargs)

        active_semester = Semester.objects.filter(aktif=True).first()
        if active_semester and not semester_id:
            semester_id = active_semester.pk

        if siswa_id:
            self.fields['siswa'].initial = siswa_id
            self.fields['kelas_siswa'].initial = (
                Siswa.objects.filter(pk=siswa_id, aktif=True)
                .values_list('kelas', flat=True)
                .first()
            )
        elif kelas_siswa:
            self.fields['kelas_siswa'].initial = kelas_siswa
        if semester_id:
            self.fields['semester'].initial = semester_id

        self.fields['semester'].widget.attrs.update({
            'data-searchable': 'true',
            'data-search-placeholder': 'Cari semester',
        })
        self.fields['metode'].widget.attrs.update({
            'placeholder': 'Contoh: Tunai, Transfer, QRIS',
        })
        self.fields['keterangan'].widget.attrs.update({'rows': 4})

    def clean(self):
        cleaned_data = super().clean()
        siswa = cleaned_data.get('siswa')
        kelas_siswa = cleaned_data.get('kelas_siswa')
        if siswa and kelas_siswa and siswa.kelas != kelas_siswa:
            self.add_error(None, 'Kelas siswa yang dipilih tidak sesuai. Cari dan pilih ulang siswa.')
        return cleaned_data


class PembayaranEditForm(forms.Form):
    jumlah_bayar = forms.IntegerField(label='Jumlah Bayar')
    metode = forms.CharField(label='Metode', max_length=50, required=False)
    keterangan = forms.CharField(label='Keterangan', required=False, widget=forms.Textarea)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['jumlah_bayar'].widget.attrs.update(
            currency_input_attrs(placeholder='Masukkan jumlah bayar yang benar')
        )
        self.fields['metode'].widget.attrs.update({
            'placeholder': 'Contoh: Tunai, Transfer, QRIS',
        })
        self.fields['keterangan'].widget.attrs.update({'rows': 4})

    def clean_jumlah_bayar(self):
        jumlah = self.cleaned_data.get('jumlah_bayar')
        if jumlah is None or jumlah <= 0:
            raise forms.ValidationError('Jumlah bayar harus lebih dari 0.')
        return jumlah


class BulkTagihanForm(forms.Form):
    kelas = forms.ChoiceField(
        choices=[('', 'Semua kelas')],
        required=False,
        label='Target Kelas',
        widget=forms.Select(attrs={
            'class': 'w-full rounded-xl border-slate-300 bg-white px-4 py-3',
        }),
    )
    semester = forms.ModelChoiceField(
        queryset=Semester.objects.filter(aktif=True),
        label='Semester',
        widget=forms.Select(attrs={
            'class': 'form-control',
            'data-searchable': 'true',
            'data-search-placeholder': 'Cari semester',
        })
    )
    jenis_pembayaran = forms.ModelMultipleChoiceField(
        queryset=JenisPembayaran.objects.filter(aktif=True, wajib_per_semester=True),
        label='Jenis Pembayaran',
        widget=forms.CheckboxSelectMultiple
    )
    nominal = forms.IntegerField(
        label='Nominal per Siswa',
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            **currency_input_attrs(placeholder='Masukkan nominal per siswa'),
        })
    )
    jatuh_tempo = forms.DateField(
        label='Jatuh Tempo',
        required=False,
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'})
    )

    def clean(self):
        cleaned_data = super().clean()
        nominal = cleaned_data.get('nominal')
        if nominal is not None and nominal <= 0:
            raise forms.ValidationError("Nominal harus lebih dari 0.")
        return cleaned_data

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        active_class_counts = (
            Siswa.objects.filter(aktif=True)
            .exclude(kelas='')
            .values('kelas')
            .annotate(jumlah=Count('pk'))
            .order_by('kelas')
        )
        self.fields['kelas'].choices = [('', 'Semua kelas')] + [
            (row['kelas'], f"{row['kelas']} ({row['jumlah']} siswa aktif)")
            for row in active_class_counts
        ]
        active_semester = Semester.objects.filter(aktif=True).first()
        self.fields['semester'].queryset = Semester.objects.filter(aktif=True)
        if active_semester:
            self.fields['semester'].initial = active_semester


class KasKeluarForm(forms.ModelForm):
    class Meta:
        model = KasKeluar
        fields = ['judul', 'kategori', 'jumlah', 'tanggal_pengeluaran', 'semester', 'keterangan']
        widgets = {
            'tanggal_pengeluaran': forms.DateInput(attrs={'type': 'date'}),
            'keterangan': forms.Textarea(attrs={'rows': 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        active_semester = Semester.objects.filter(aktif=True).first()
        self.available_jenis_queryset = JenisPembayaran.objects.filter(aktif=True).order_by('nama')
        semester_id = (
            self.data.get('semester')
            if self.is_bound
            else self.instance.semester_id or (active_semester.pk if active_semester else None)
        )
        try:
            semester_id = int(semester_id) if semester_id else None
        except (TypeError, ValueError):
            semester_id = None
        category_queryset = (
            PemasukanNonSiswa.objects.exclude(kategori='')
            .order_by('kategori')
            .values_list('kategori', flat=True)
            .distinct()
        )
        if semester_id:
            category_queryset = category_queryset.filter(semester_id=semester_id)
        self.available_non_student_categories = list(category_queryset)
        if self.instance.pk and (
            not self.is_bound or semester_id == self.instance.semester_id
        ):
            saved_categories = self.instance.alokasi_set.filter(
                jenis_pembayaran__isnull=True,
            ).exclude(
                kategori_pemasukan_non_siswa='',
            ).values_list('kategori_pemasukan_non_siswa', flat=True)
            self.available_non_student_categories = sorted(
                set(self.available_non_student_categories).union(saved_categories),
                key=str.casefold,
            )
        self.available_allocation_sources = [
            {
                'value': f'jenis:{jenis.pk}',
                'label': f'Jenis Pembayaran - {jenis.nama}',
            }
            for jenis in self.available_jenis_queryset
        ] + [
            {
                'value': f'non_siswa:{category}',
                'label': f'Pemasukan Non-Siswa - {category}',
            }
            for category in self.available_non_student_categories
        ]
        self.fields['judul'].widget.attrs.update({
            'placeholder': 'Contoh: Belanja ATK semester genap',
        })
        self.fields['kategori'].widget.attrs.update({
            'placeholder': 'Contoh: Honor, Transport, Konsumsi, ATK',
        })
        self.fields['jumlah'].widget.attrs.update({
            **currency_input_attrs(placeholder='Masukkan nominal tanpa titik atau koma'),
        })
        self.fields['semester'].queryset = Semester.objects.all().order_by('-tanggal_mulai')
        self.fields['semester'].required = False
        self.fields['semester'].widget.attrs.update({
            'data-searchable': 'true',
            'data-search-placeholder': 'Cari semester',
        })
        if active_semester:
            self.fields['semester'].initial = active_semester

    def clean_jumlah(self):
        jumlah = self.cleaned_data.get('jumlah')
        if jumlah is None or jumlah <= 0:
            raise forms.ValidationError('Jumlah pengeluaran harus lebih dari 0.')
        return jumlah

    def _get_list_data(self, key):
        if hasattr(self.data, 'getlist'):
            return self.data.getlist(key)

        value = self.data.get(key, [])
        if isinstance(value, list):
            return value
        if value in (None, ''):
            return []
        return [value]

    def get_allocation_rows(self):
        if self.is_bound:
            source_values = self._get_list_data('alokasi_sumber')
            nominal_values = self._get_list_data('alokasi_nominal')
            rows = []
            for source_value, nominal_value in zip_longest(source_values, nominal_values, fillvalue=''):
                rows.append({
                    'source_value': (source_value or '').strip(),
                    'nominal': (nominal_value or '').strip(),
                })
            return rows or [{'source_value': '', 'nominal': ''}]

        if self.instance.pk:
            allocation_rows = [
                {
                    'source_value': (
                        f'jenis:{item.jenis_pembayaran_id}'
                        if item.jenis_pembayaran_id
                        else f'non_siswa:{item.kategori_pemasukan_non_siswa}'
                    ),
                    'nominal': str(item.nominal),
                }
                for item in self.instance.alokasi_set.select_related('jenis_pembayaran').all()
            ]
            if allocation_rows:
                return allocation_rows

            if self.instance.jenis_pembayaran_id:
                return [{
                    'source_value': f'jenis:{self.instance.jenis_pembayaran_id}',
                    'nominal': str(self.instance.jumlah),
                }]

        return [{'source_value': '', 'nominal': ''}]

    def clean(self):
        cleaned_data = super().clean()
        jumlah = cleaned_data.get('jumlah')
        if jumlah is None:
            return cleaned_data

        source_values = self._get_list_data('alokasi_sumber')
        nominal_values = self._get_list_data('alokasi_nominal')
        jenis_map = {
            str(item.pk): item
            for item in self.available_jenis_queryset
        }
        category_set = set(self.available_non_student_categories)
        allocation_rows = []
        total_alokasi = 0
        seen_sources = set()

        for source_value, nominal_value in zip_longest(source_values, nominal_values, fillvalue=''):
            source_value = (source_value or '').strip()
            nominal_value = (nominal_value or '').strip()

            if not source_value and not nominal_value:
                continue

            if not source_value:
                raise forms.ValidationError('Pilih sumber dana untuk setiap baris alokasi yang diisi.')

            if source_value.startswith('jenis:'):
                jenis = jenis_map.get(source_value.partition(':')[2])
                if jenis is None:
                    raise forms.ValidationError('Jenis pembayaran pada alokasi tidak valid.')
                category = ''
                source_label = jenis.nama
                source_key = ('jenis', jenis.pk)
            elif source_value.startswith('non_siswa:'):
                jenis = None
                category = source_value.partition(':')[2].strip()
                if category not in category_set:
                    raise forms.ValidationError('Kategori pemasukan non-siswa pada alokasi tidak valid.')
                source_label = f'Pemasukan Non-Siswa ({category})'
                source_key = ('non_siswa', category)
            else:
                raise forms.ValidationError('Sumber dana pada alokasi tidak valid.')

            if source_key in seen_sources:
                raise forms.ValidationError(f'Alokasi untuk {source_label} cukup dibuat satu baris saja.')
            seen_sources.add(source_key)

            if not nominal_value:
                raise forms.ValidationError(f'Nominal alokasi untuk {source_label} wajib diisi.')

            try:
                nominal = int(nominal_value)
            except ValueError:
                raise forms.ValidationError(f'Nominal alokasi untuk {source_label} harus berupa angka.')

            if nominal <= 0:
                raise forms.ValidationError(f'Nominal alokasi untuk {source_label} harus lebih dari 0.')

            allocation_rows.append({
                'jenis': jenis,
                'kategori_pemasukan_non_siswa': category,
                'label': source_label,
                'nominal': nominal,
            })
            total_alokasi += nominal

        if allocation_rows and total_alokasi != jumlah:
            raise forms.ValidationError(
                f'Total alokasi harus sama dengan jumlah pengeluaran, yaitu Rp {jumlah:,}.'
            )

        cleaned_data['allocation_rows'] = allocation_rows
        cleaned_data['total_alokasi'] = total_alokasi
        return cleaned_data


class PemasukanNonSiswaForm(forms.ModelForm):
    class Meta:
        model = PemasukanNonSiswa
        fields = ['judul', 'kategori', 'jumlah', 'tanggal_pemasukan', 'semester', 'keterangan']
        widgets = {
            'tanggal_pemasukan': forms.DateInput(attrs={'type': 'date'}),
            'keterangan': forms.Textarea(attrs={'rows': 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        active_semester = Semester.objects.filter(aktif=True).first()
        self.fields['judul'].widget.attrs.update({
            'placeholder': 'Contoh: Donasi kegiatan madrasah',
        })
        self.fields['kategori'].widget.attrs.update({
            'placeholder': 'Contoh: Donasi, bantuan, hasil usaha',
        })
        self.fields['jumlah'].widget.attrs.update(
            currency_input_attrs(placeholder='Masukkan nominal tanpa titik atau koma')
        )
        self.fields['semester'].queryset = Semester.objects.all().order_by('-tanggal_mulai')
        self.fields['semester'].required = False
        self.fields['semester'].widget.attrs.update({
            'data-searchable': 'true',
            'data-search-placeholder': 'Cari semester',
        })
        if active_semester:
            self.fields['semester'].initial = active_semester

    def clean_kategori(self):
        kategori = (self.cleaned_data.get('kategori') or '').strip()
        if kategori.casefold() == KATEGORI_DANA_BOS.casefold():
            raise forms.ValidationError(
                'Gunakan formulir Dana BOS per Tahap di menu Kas Sekolah.'
            )
        return kategori

    def clean_jumlah(self):
        jumlah = self.cleaned_data.get('jumlah')
        if jumlah is None or jumlah <= 0:
            raise forms.ValidationError('Jumlah pemasukan harus lebih dari 0.')
        return jumlah


class DanaBOSForm(forms.ModelForm):
    class Meta:
        model = PemasukanNonSiswa
        fields = [
            'tahap_bos',
            'tanggal_pemasukan',
            'jumlah',
            'nomor_referensi',
            'semester',
            'keterangan',
        ]
        labels = {
            'tahap_bos': 'Tahap ke-',
            'tanggal_pemasukan': 'Tanggal diterima',
            'jumlah': 'Nominal diterima',
            'nomor_referensi': 'Nomor referensi / bukti',
            'semester': 'Semester',
            'keterangan': 'Keterangan',
        }
        help_texts = {
            'nomor_referensi': 'Opsional, misalnya nomor transaksi atau bukti transfer.',
        }
        widgets = {
            'tanggal_pemasukan': forms.DateInput(attrs={'type': 'date'}),
            'keterangan': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        active_semester = Semester.objects.filter(aktif=True).first()
        self.fields['tahap_bos'].required = True
        self.fields['tahap_bos'].widget.attrs.update({
            'min': '1',
            'step': '1',
            'inputmode': 'numeric',
            'placeholder': 'Contoh: 1',
        })
        self.fields['jumlah'].widget.attrs.update(
            currency_input_attrs(placeholder='Masukkan nominal transfer')
        )
        self.fields['nomor_referensi'].widget.attrs.update({
            'placeholder': 'Contoh: TRF-2026-001',
        })
        self.fields['semester'].queryset = Semester.objects.all().order_by('-tanggal_mulai')
        self.fields['semester'].required = True
        self.fields['semester'].widget.attrs.update({
            'data-searchable': 'true',
            'data-search-placeholder': 'Cari semester',
        })
        if active_semester and not self.instance.pk:
            self.fields['semester'].initial = active_semester

    def clean_jumlah(self):
        jumlah = self.cleaned_data.get('jumlah')
        if jumlah is None or jumlah <= 0:
            raise forms.ValidationError('Jumlah penerimaan harus lebih dari 0.')
        return jumlah

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.kategori = KATEGORI_DANA_BOS
        instance.judul = f'Dana BOS Tahap {instance.tahap_bos}'
        if commit:
            instance.save()
            self.save_m2m()
        return instance
