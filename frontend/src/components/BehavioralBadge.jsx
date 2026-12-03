// Three states: true = Behavioral, false = Non-behavioral, null = not classified yet.
const STYLES = {
  true:  { label: 'Behavioral',     color: '#2e7d32', bg: '#e8f5e9' },
  false: { label: 'Non-behavioral', color: '#666',    bg: '#f5f5f5' },
  null:  { label: 'Unclassified',   color: '#999',    bg: '#fafafa' },
}

export default function BehavioralBadge({ value }) {
  const { label, color, bg } = STYLES[value === true ? 'true' : value === false ? 'false' : 'null']
  return (
    <span style={{
      fontSize: 12, color, background: bg,
      borderRadius: 4, padding: '2px 8px', whiteSpace: 'nowrap',
    }}>
      {label}
    </span>
  )
}
