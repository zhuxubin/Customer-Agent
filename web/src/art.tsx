export function SvgDefs() {
  return (
    <svg
      style={{ position: 'absolute', pointerEvents: 'none' }}
      aria-hidden="true"
      xmlns="http://www.w3.org/2000/svg"
      width="0"
      height="0"
      viewBox="0 0 0 0"
    >
      <defs>
        <linearGradient id="sky" x1="0%" x2="10%" y1="0%" y2="100%">
          <stop stopColor="#D7F5E9" />
          <stop offset="1" stopColor="#F5F8F7" />
        </linearGradient>
        <linearGradient id="leaf" x1="0%" x2="10%" y1="0%" y2="100%">
          <stop stopColor="var(--ring)" />
          <stop offset="1" stopColor="var(--p)" />
        </linearGradient>
        <linearGradient id="head" x1="0%" x2="10%" y1="0%" y2="100%">
          <stop stopColor="#FFFFFF" />
          <stop offset="1" stopColor="var(--halo)" />
        </linearGradient>
        <linearGradient id="eye" x1="0%" x2="10%" y1="0%" y2="100%">
          <stop stopColor="var(--face)" />
          <stop offset="1" stopColor="var(--ink)" />
        </linearGradient>
        <linearGradient id="sun" x1="0%" x2="10%" y1="0%" y2="100%">
          <stop stopColor="#FFE79A" />
          <stop offset="1" stopColor="#F4AE23" />
        </linearGradient>
        <linearGradient id="canvas" x1="0%" x2="10%" y1="0%" y2="100%">
          <stop stopColor="#EDF4F1" />
          <stop offset="1" stopColor="#DCECE6" />
        </linearGradient>
        <linearGradient id="sea" x1="0%" x2="10%" y1="0%" y2="100%">
          <stop stopColor="var(--ring)" />
          <stop offset="1" stopColor="var(--p)" />
        </linearGradient>
      </defs>
      <symbol id="bot" viewBox="0 0 118 100">
        <g transform="translate(0 0) scale(1)">
          <path
            d="M58 34Q58 23 52 13"
            fill="none"
            stroke="var(--p)"
            strokeWidth="4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path d="M55 23Q34 26 32 8 52 5 55 23" fill="url(#leaf)" />
          <path d="M57 23Q56 0 83 3 80 25 57 23" fill="url(#leaf)" />
          <path
            d="M14 68C7 6 111 9 104 69"
            fill="none"
            stroke="var(--strong)"
            strokeWidth="7"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <rect x="4" y="50" width="18" height="31" rx="9" fill="url(#sun)" />
          <rect x="96" y="50" width="18" height="31" rx="9" fill="url(#sun)" />
          <rect x="13" y="28" width="92" height="68" rx="32" fill="url(#head)" stroke="#FFFFFF" strokeWidth="1.5" />
          <rect x="22" y="40" width="74" height="43" rx="22" fill="url(#eye)" />
          <path
            d="M36 60Q40 50 45 60M71 60Q75 50 80 60"
            fill="none"
            stroke="var(--m)"
            strokeWidth="4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M52 66Q58 74 65 66"
            fill="none"
            stroke="var(--m)"
            strokeWidth="3"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <rect x="31" y="65" width="10" height="4" rx="2" fill="#FFA086" />
          <rect x="77" y="65" width="10" height="4" rx="2" fill="#FFA086" />
          <path
            d="M104 75Q105 89 83 88"
            fill="none"
            stroke="var(--p)"
            strokeWidth="3"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <rect x="74" y="85" width="12" height="6" rx="3" fill="var(--p)" />
        </g>
      </symbol>
      <symbol id="food" viewBox="0 0 100 100">
        <rect width="100" height="100" rx="16" fill="#FFF2D9" />
        <ellipse cx="51" cy="89" rx="34" ry="5" fill="#ECDAB6" />
        <path d="M21 10 Q51 7 79 10L77 22 82 82 77 89H23L18 82 23 22Z" fill="#F9AD48" stroke="#B86629" strokeWidth="1.2" />
        <path d="M72 12L78 10 76 22 81 82 76 88 71 81Z" fill="#D67D2F" />
        <path d="M22 13H77M23 18H76" stroke="#FFF2CD" strokeWidth="2" />
        <path d="M23 23L74 23 77 67Q48 82 21 65Z" fill="#FFFAED" />
        <rect x="33" y="26" width="32" height="6" rx="3" fill="#185979" />
        <path
          d="M29 53L30 36Q31 33 35 36L44 42Q50 40 55 42L65 35Q69 34 69 38L68 55Q73 72 50 74 25 73 29 53Z"
          fill="#F6A34D"
          stroke="#8E4827"
          strokeWidth="1.4"
        />
        <path d="M33 40L40 44 33 48M66 40L59 44 65 48" fill="#EF8671" />
        <path d="M46 43L47 47M52 43L51 47M31 54L36 56M67 54L62 56" stroke="#B65A25" strokeWidth="2.6" strokeLinecap="round" />
        <path d="M30 61Q40 61 49 53 57 61 68 61 67 73 49 73 32 73 30 61" fill="#FFF9E6" />
        <g fill="#402D27">
          <circle cx="40" cy="54" r="2.4" />
          <circle cx="58" cy="54" r="2.4" />
          <path d="M46 58H52L49 61Z" />
        </g>
        <path
          d="M44 62Q46 65 49 61 52 65 54 62M36 59L25 57M36 62L25 64M62 59L73 56M62 62L73 64"
          stroke="#4C3026"
          strokeWidth="1.3"
          fill="none"
          strokeLinecap="round"
        />
        <path d="M21 74Q47 81 76 74L77 87 23 87Z" fill="#135977" />
        <path d="M38 82Q44 75 54 82L60 78V86L54 82Q45 89 38 82" fill="#FFF5C8" />
      </symbol>
      <symbol id="harness" viewBox="0 0 100 100">
        <rect width="100" height="100" rx="16" fill="#DDEFF6" />
        <circle cx="50" cy="47" r="40" fill="#C5E4F1" />
        <ellipse cx="50" cy="91" rx="33" ry="4" fill="#B1CCDA" />
        <path d="M33 48Q22 57 20 80Q18 91 31 91L68 91Q84 92 80 77Q76 56 66 48Z" fill="#DA8546" stroke="#9B572A" strokeWidth="1.4" />
        <path d="M28 76Q17 77 20 88Q26 94 35 89M71 76Q84 76 81 88Q76 94 65 89" fill="#FFFAEB" />
        <path d="M28 54L38 51 50 64 62 51 73 55 64 73 71 85Q50 96 29 85L36 73Z" fill="#007FAC" stroke="#094765" strokeWidth="3" strokeLinejoin="round" />
        <path d="M31 57L43 73 35 85M69 57L57 73 65 85" fill="none" stroke="#8ED6E7" strokeWidth="2" strokeDasharray="3 2" />
        <rect x="39" y="70" width="22" height="12" rx="4" fill="#0A3D5D" />
        <rect x="43" y="72" width="14" height="8" rx="2" fill="#FFC85E" />
        <path
          d="M24 35Q11 21 16 8Q20 2 38 18Q50 14 62 18Q82 1 85 10Q89 22 77 36Q85 54 64 61Q50 66 34 60Q15 52 24 35Z"
          fill="#EB9950"
          stroke="#935227"
          strokeWidth="1.6"
        />
        <path d="M21 14Q21 22 27 29L33 22ZM80 14Q80 23 74 29L68 22Z" fill="#F5B3A1" />
        <path d="M46 18Q50 17 54 18L56 33Q60 43 77 43Q74 62 50 62Q25 61 23 44Q40 43 44 33Z" fill="#FFFAED" />
        <g fill="#332720">
          <circle cx="36" cy="35" r="3.6" />
          <circle cx="64" cy="35" r="3.6" />
          <path d="M44 42Q45 37 56 41Q56 45 50 47Q45 46 44 42" />
        </g>
        <circle cx="37" cy="34" r="1.1" fill="#FFF" />
        <circle cx="65" cy="34" r="1.1" fill="#FFF" />
        <path d="M45 50Q49 62 55 50L50 47Z" fill="#ED827E" />
        <path d="M40 47Q44 54 50 46Q56 54 60 47" stroke="#463127" fill="none" strokeWidth="2" strokeLinecap="round" />
      </symbol>
      <symbol id="litter" viewBox="0 0 100 100">
        <rect width="100" height="100" rx="16" fill="#EAF5F3" />
        <ellipse cx="50" cy="91" rx="28" ry="4" fill="#CFE3DE" />
        <path d="M27 16h46l5 10v59q0 6-6 6H28q-6 0-6-6V26z" fill="#F7FBFA" stroke="#7FBFB0" strokeWidth="2" />
        <path d="M32 16l-5 10h46l-5-10" fill="#D9EFE9" stroke="#7FBFB0" strokeWidth="2" strokeLinejoin="round" />
        <rect x="33" y="36" width="34" height="42" rx="8" fill="#FFFFFF" stroke="#BFE0D8" strokeWidth="1.5" />
        <g fill="#3E9C8A">
          <circle cx="42" cy="50" r="3.4" />
          <circle cx="52" cy="46" r="3.4" />
          <circle cx="61" cy="51" r="3.4" />
          <ellipse cx="51" cy="58" rx="6" ry="5" />
        </g>
        <path d="M36 70h28" stroke="#BFE0D8" strokeWidth="3" strokeLinecap="round" />
      </symbol>
      <symbol id="toy" viewBox="0 0 100 100">
        <rect width="100" height="100" rx="16" fill="#FFF1E3" />
        <ellipse cx="50" cy="91" rx="28" ry="4" fill="#F0D9BF" />
        <path d="M20 78L64 28" stroke="#9A7250" strokeWidth="5" strokeLinecap="round" />
        <path d="M64 28Q78 14 86 24Q78 36 64 28Z" fill="#59B4D9" stroke="#2C7FA3" strokeWidth="1.5" />
        <path d="M66 26Q74 24 80 24M68 28Q74 30 79 32" stroke="#B9E4F4" strokeWidth="1.6" fill="none" strokeLinecap="round" />
        <circle cx="34" cy="66" r="13" fill="#F6A34D" stroke="#B86629" strokeWidth="1.6" />
        <path d="M25 60Q33 66 27 74M31 55Q41 64 35 76M42 60Q45 69 38 76" stroke="#FFE3B8" strokeWidth="1.6" fill="none" strokeLinecap="round" />
        <circle cx="20" cy="62" r="4" fill="#FFC85E" stroke="#B86629" strokeWidth="1.2" />
      </symbol>
      <symbol id="care" viewBox="0 0 100 100">
        <rect width="100" height="100" rx="16" fill="#EEF6FF" />
        <ellipse cx="50" cy="91" rx="26" ry="4" fill="#D5E4F5" />
        <rect x="38" y="10" width="24" height="12" rx="4" fill="#8FB6E8" />
        <path d="M40 22h20l6 12v50q0 6-6 6H40q-6 0-6-6V34z" fill="#FFFFFF" stroke="#7FA8DD" strokeWidth="2" />
        <rect x="39" y="44" width="22" height="24" rx="5" fill="#DCECFF" />
        <path d="M44 56h12M50 50v12" stroke="#4E86CF" strokeWidth="3" strokeLinecap="round" />
      </symbol>
      <symbol id="bed" viewBox="0 0 100 100">
        <rect width="100" height="100" rx="16" fill="#FFF4EA" />
        <ellipse cx="50" cy="89" rx="34" ry="5" fill="#EFDCC8" />
        <path d="M16 62q0-16 16-16h36q16 0 16 16v10q0 10-12 10H28q-12 0-12-10z" fill="#F3B67C" stroke="#B97A45" strokeWidth="2" />
        <path d="M26 58q4-8 12-8h24q8 0 12 8-6 8-24 8T26 58Z" fill="#FFE8CE" stroke="#D89C66" strokeWidth="1.5" />
        <path d="M22 76h56" stroke="#D89C66" strokeWidth="3" strokeLinecap="round" />
      </symbol>
      <symbol id="bowl" viewBox="0 0 100 100">
        <rect width="100" height="100" rx="16" fill="#F5F1E8" />
        <ellipse cx="50" cy="90" rx="30" ry="4" fill="#E2D8C4" />
        <path d="M18 46h64q-3 32-32 32T18 46Z" fill="#7FB8C9" stroke="#3E7F93" strokeWidth="2" />
        <ellipse cx="50" cy="46" rx="32" ry="9" fill="#FFE9C7" stroke="#3E7F93" strokeWidth="2" />
        <g fill="#B9772F">
          <circle cx="40" cy="45" r="3.2" />
          <circle cx="50" cy="43" r="3.2" />
          <circle cx="60" cy="46" r="3.2" />
          <circle cx="55" cy="50" r="2.6" />
        </g>
      </symbol>
    </svg>
  )
}

const KNOWN_ART = new Set(['bot', 'food', 'harness', 'litter', 'toy', 'care', 'bed', 'bowl'])

export function Art({
  id,
  size,
  className,
}: {
  id: string
  size: number
  className?: string
}) {
  const symbolId = KNOWN_ART.has(id) ? id : 'bot'
  return (
    <svg width={size} height={size} aria-hidden="true" className={className}>
      <use href={`#${symbolId}`} />
    </svg>
  )
}
