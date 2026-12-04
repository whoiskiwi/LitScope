/**
 * BehavioralBadge — "Behavioral" when the paper is a behavioral study, otherwise nothing.
 *
 * A paper counts as behavioral if the earlier classifier marked it so (MISQ, ISR, JMIS) or the
 * AI labels include the Behavioral tradition. Checked against the pilot's blind references,
 * neither marked a non-behavioral paper as behavioral. The earlier classifier's "non-behavioral"
 * missed about one behavioral paper in nine, so it is not shown.
 */
export function isBehavioral(paper) {
  return paper.is_behavioral === true
    || !!paper.ai_labels?.labels.some(l => l.facet === 'research_tradition' && l.value === 'behavioral')
}

export default function BehavioralBadge({ paper }) {
  if (!isBehavioral(paper)) return null
  return (
    <span style={{
      fontSize: 12, color: '#2e7d32', background: '#e8f5e9',
      borderRadius: 4, padding: '2px 8px', whiteSpace: 'nowrap',
    }}>
      Behavioral
    </span>
  )
}
