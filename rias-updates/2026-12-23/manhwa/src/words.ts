export const pad = (i: number) => String(i + 1).padStart(2, '0')
export const shotName = {
  'extreme-wide': 'Extreme wide',
  wide: 'Wide shot',
  medium: 'Medium shot',
  'close-up': 'Close-up',
  'extreme-close-up': 'Extreme close-up',
  insert: 'Insert',
}
export const roleName = {
  establishing: 'Establishing',
  dialogue: 'Dialog',
  detail: 'Detail',
  action: 'Aksi',
  emotion: 'Emosi',
  silence: 'Hening',
  cliffhanger: 'Cliffhanger',
}
export const statusName = { draft: 'Draf', approved: 'Disetujui', rejected: 'Ditolak' }
export const decisionName = { pass: 'Lulus', revise: 'Perlu revisi', fail: 'Gagal' }
export const severityName = { critical: 'Kritis', major: 'Besar', minor: 'Kecil' }
