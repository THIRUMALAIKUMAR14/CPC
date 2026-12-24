export const humanize = (s) => String(s ?? '').replace(/_/g, ' ')

export function formatValue(v) {
  if (v === null || v === undefined || v === '') return '—'
  if (Array.isArray(v)) return v.join(', ')
  if (typeof v === 'object') return Object.entries(v).map(([k, x]) => `${humanize(k)}: ${x}`).join(' · ')
  if (typeof v === 'boolean') return v ? 'yes' : 'no'
  return String(v)
}

export function formatBytes(n) {
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`
  return `${(n / 1024 / 1024).toFixed(1)} MB`
}

export const pct = (x) => (x == null ? '—' : `${Math.round(x * 100)}%`)

/** Natural order for rule numbers like "6(1)(e)", "10(1)", "13(2),(3)". */
export function ruleNumberKey(subRule) {
  return String(subRule)
    .split(/[^0-9a-z]+/i)
    .filter(Boolean)
    .map((p) => (/^\d+$/.test(p) ? p.padStart(4, '0') : p))
    .join('.')
}

// Declarations shown under "Extracted information" (subfield names come from rules.json)
export const EXTRACTED_FIELDS = [
  ['product_name', 'Product / brand name'],
  ['generic_name', 'Common or generic name'],
  ['net_quantity', 'Net quantity'],
  ['mrp', 'MRP'],
  ['unit_sale_price', 'Unit sale price'],
  ['mfg_date', 'Month & year of manufacture'],
  ['best_before', 'Best before'],
  ['use_by', 'Use by / expiry'],
  ['manufacturer_name', 'Manufacturer name'],
  ['manufacturer_address', 'Manufacturer address'],
  ['packer_name', 'Packer name'],
  ['packer_address', 'Packer address'],
  ['importer_name', 'Importer name'],
  ['importer_address', 'Importer address'],
  ['country_of_origin', 'Country of origin'],
  ['consumer_care_name', 'Consumer care: name'],
  ['consumer_care_address', 'Consumer care: address'],
  ['consumer_care_phone', 'Consumer care: phone'],
  ['consumer_care_email', 'Consumer care: e-mail'],
  ['multipack_declaration', 'Multipack declaration'],
  ['dimensions', 'Dimensions'],
  ['barcode', 'Barcode / GTIN'],
  ['website', 'Website (information only)'],
]

export const SIDES = ['Front', 'Back', 'Side', 'Top', 'Bottom', 'Other']
export const defaultSide = (i) => ['Front', 'Back', 'Side', 'Top', 'Bottom', 'Other'][i] ?? 'Other'
