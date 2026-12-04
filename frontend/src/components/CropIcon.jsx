// Emoji where every platform has a glyph; drawn icons for pulses (🫘/🫛 are missing on many systems).
export default function CropIcon({ crop, size = 22 }) {
  if (crop?.emoji === 'bean') {
    return (
      <svg viewBox="0 0 32 32" width={size} height={size} className="inline-block align-middle">
        {[[10, 12, -25], [21, 11, 20], [15, 21, 5]].map(([x, y, r], i) => (
          <g key={i} transform={`translate(${x} ${y}) rotate(${r})`}>
            <ellipse rx="6.2" ry="4.6" fill={crop.color} />
            <ellipse rx="6.2" ry="4.6" fill="url(#beanShine)" />
            <path d="M-1.6 -1.2 q1.6 1.6 3.2 0" stroke="rgba(0,0,0,.35)" strokeWidth="1.1" fill="none" strokeLinecap="round" />
          </g>
        ))}
        <defs>
          <radialGradient id="beanShine" cx="35%" cy="30%" r="70%">
            <stop offset="0" stopColor="#fff" stopOpacity=".45" /><stop offset="1" stopColor="#000" stopOpacity=".15" />
          </radialGradient>
        </defs>
      </svg>
    )
  }
  if (crop?.emoji === 'pod') {
    return (
      <svg viewBox="0 0 32 32" width={size} height={size} className="inline-block align-middle">
        <path d="M5 24 C 9 10, 20 4, 28 6 C 25 15, 16 24, 5 24 Z" fill={crop.color} />
        <path d="M5 24 C 9 10, 20 4, 28 6" stroke="rgba(255,255,255,.35)" strokeWidth="1.2" fill="none" />
        {[[11, 17], [16, 13], [21, 9.5]].map(([x, y]) => <circle key={x} cx={x} cy={y} r="2.6" fill="rgba(255,255,255,.28)" />)}
        <path d="M28 6 q2 -2 1 -4" stroke={crop.color} strokeWidth="1.6" fill="none" strokeLinecap="round" />
      </svg>
    )
  }
  return <span style={{ fontSize: size }} className="leading-none">{crop?.emoji}</span>
}
