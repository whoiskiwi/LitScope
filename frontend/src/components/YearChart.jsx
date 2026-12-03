import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts'

// Papers per publication year. `data` is /api/stats by_year: [{ year, count }].
export default function YearChart({ data }) {
  return (
    <ResponsiveContainer width="100%" height={220}>
      <LineChart data={data} margin={{ top: 0, right: 16, bottom: 0, left: 0 }}>
        <XAxis dataKey="year" tick={{ fontSize: 12 }} minTickGap={24} />
        <YAxis tick={{ fontSize: 12 }} width={44} />
        <Tooltip />
        <Line type="monotone" dataKey="count" name="Papers" stroke="#1a6a8a" strokeWidth={2} dot={false} />
      </LineChart>
    </ResponsiveContainer>
  )
}
