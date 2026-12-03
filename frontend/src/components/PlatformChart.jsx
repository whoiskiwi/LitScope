import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts'

// Papers per journal. `data` is /api/stats by_platform: [{ journal, total, ... }].
export default function PlatformChart({ data }) {
  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <XAxis dataKey="journal" tick={{ fontSize: 12 }} interval={0} />
        <YAxis tick={{ fontSize: 12 }} width={44} />
        <Tooltip cursor={{ fill: 'rgba(26, 106, 138, 0.06)' }} />
        <Bar dataKey="total" name="Papers" fill="#1a6a8a" radius={[3, 3, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  )
}
