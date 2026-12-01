/**
 * Helper konversi satuan data otomatis dari basis GB:
 * - < 1.000 GB        -> GB (Gigabyte), 1 desimal
 * - >= 1.000 GB       -> TB (Terabyte), 2 desimal (1 TB = 1.000 GB standar SI/ISP)
 * - >= 1.000.000 GB   -> PB (Petabyte), 2 desimal (1 PB = 1.000 TB)
 */
export function splitDataSizeFromGb(gbValue) {
  const num = Number(gbValue);
  if (!Number.isFinite(num) || num <= 0) {
    return {
      value: '0.0',
      unit: 'GB',
      fullUnit: 'Gigabyte',
      formatted: '0.0 GB'
    };
  }

  if (num >= 1_000_000) {
    const value = (num / 1_000_000).toFixed(2);
    return {
      value,
      unit: 'PB',
      fullUnit: 'Petabyte',
      formatted: `${value} PB`
    };
  }

  if (num >= 1_000) {
    const value = (num / 1_000).toFixed(2);
    return {
      value,
      unit: 'TB',
      fullUnit: 'Terabyte',
      formatted: `${value} TB`
    };
  }

  const value = num.toFixed(1);
  return {
    value,
    unit: 'GB',
    fullUnit: 'Gigabyte',
    formatted: `${value} GB`
  };
}

export function formatDataSizeFromGb(gbValue) {
  return splitDataSizeFromGb(gbValue).formatted;
}
