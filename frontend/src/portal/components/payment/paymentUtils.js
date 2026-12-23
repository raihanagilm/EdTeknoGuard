/**
 * Helper Utility Format Rupiah, Tanggal, & Virtual Account
 * Khusus domain modul pembayaran TeknoCust.
 */

export const rupiah = (n) =>
  n === null || n === undefined || n === '' ? '-' : `Rp ${Number(n).toLocaleString('id-ID')}`;

export const BULAN = [
  'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
  'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember'
];

/** "2026-10" -> "Oktober 2026" */
export const periodeTeks = (p) => {
  if (!p) return '';
  const [y, m] = String(p).split('-');
  const idx = Number(m) - 1;
  return BULAN[idx] ? `${BULAN[idx]} ${y}` : p;
};

/** "2026-10-30" -> "30 Okt 2026" */
export const tanggalTeks = (d) => {
  if (!d) return '-';
  const dt = new Date(d);
  if (Number.isNaN(dt.getTime())) return d;
  return `${dt.getDate()} ${BULAN[dt.getMonth()].slice(0, 3)} ${dt.getFullYear()}`;
};

/** Tampilan 4-4-4-4 agar mudah dibaca. Tombol salin tetap memakai 16 digit bersih. */
export const vaTampil = (va) => String(va || '').replace(/(\d{4})(?=\d)/g, '$1 ').trim();

export const jenisTagihanTeks = (type) => {
  const t = String(type || '').toLowerCase();
  if (t === 'langganan') return 'Iuran Langganan';
  if (t === 'pemasangan') return 'Biaya Pemasangan';
  return type ? type.charAt(0).toUpperCase() + type.slice(1) : 'Tagihan';
};

export const billingModeTeks = (mode) => {
  const m = String(mode || '').trim().toLowerCase();
  if (m === 'prabayar' || m === 'prepaid') return 'Prabayar';
  if (m === 'pascabayar' || m === 'postpaid') return 'Pascabayar';
  return '-';
};

/** Kanal bank default mengacu struktur respons Network Bill / Faspay (biaya admin Rp 4.440) */
export const getDefaultChannels = (customerId = '1', total = 150000) => {
  const numericOnly = String(customerId || '').replace(/\D/g, '') || '1';
  const cleanId = numericOnly.padStart(4, '0').slice(-4);
  const fee = 4440;
  return [
    {
      channel: '802',
      bank: 'Mandiri Virtual Account',
      va_number: `885580500000${cleanId}`,
      admin_fee: fee,
      amount_to_pay: total + fee
    },
    {
      channel: '723',
      bank: 'BSI Virtual Account',
      va_number: `126010500000${cleanId}`,
      admin_fee: fee,
      amount_to_pay: total + fee
    },
    {
      channel: '408',
      bank: 'Maybank Virtual Account',
      va_number: `782180720000${cleanId}`,
      admin_fee: fee,
      amount_to_pay: total + fee
    },
    {
      channel: '402',
      bank: 'Permata Virtual Account',
      va_number: `735170000000${cleanId}`,
      admin_fee: fee,
      amount_to_pay: total + fee
    }
  ];
};

