/**
 * format.js — Small display helpers shared by pages.
 */

/** "A, B, C, D" → "A, B, C et al." */
export function shortAuthors(authors) {
  if (!authors) return null
  const names = authors.split(',').map(a => a.trim()).filter(Boolean)
  return names.length > 3 ? `${names.slice(0, 3).join(', ')} et al.` : names.join(', ')
}
