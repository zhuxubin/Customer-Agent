export const paths: Record<string, string> = {
  back: 'M15 5l-7 7 7 7',
  next: 'M9 5l7 7-7 7',
  head: 'M8 14v-2a4 4 0 0 1 8 0v2',
  truck:
    'M2 17V5h12v12H8m-6 0h2m10-9h4l4 5v4h-2m-4 0h-2m2 0a2 2 0 1 0 4 0 2 2 0 1 0-4 0m-12 0a2 2 0 1 0 4 0 2 2 0 1 0-4 0M18 9v4h4',
  box: 'M12 2 2.5 7v10L12 22l9.5-5V7L12 2Zm0 10v10M3 7l9 5 9-5M7 4.7l9.6 4.8v4',
  swap: 'M4 8h16l-5-5m5 13H4l5 5',
  coupon: 'M3 5h18v5a2 2 0 1 0 0 4v5H3v-5a2 2 0 1 0 0-4V5Zm12 0v2m0 4v2m0 4v2',
  arrow: 'M5 12h14m-6-6 6 6-6 6',
  up: 'M12 19V5M5 12l7-7 7 7',
  plus: 'M5 12h14M12 5v14',
  smile: 'M22 12a10 10 0 1 0-20 0 10 10 0 1 0 20 0M8 14q4 5 8 0m-7-5v1m6-1v1',
  clock: 'M3 12a9 9 0 1 0 9-9 9 9 0 0 0-8 5M3 3v5h5m4-1v5l3 2',
  bag: 'M4 7h16l1 14H3L4 7ZM9 10V6a3 3 0 1 1 6 0v4',
  copy: 'M9 9h12v12H9zM5 15H3V3h12v2',
  check: 'M5 12l5 5L20 7',
  chat: 'M21 11.5a9 9 0 0 1-9 9q-2 0-4-1L3 21l1.4-5A9 9 0 1 1 21 11.5ZM8 10h8m-8 4h5',
  photo: 'M3 4h18v16H3ZM3 17l5-5 4 4 5-6 4 5M8 8h.3',
  shield: 'M12 2l8 3v6q0 7-8 11-8-4-8-11V5Zm-4 9 3 3 5-5',
  edit: 'M4 16 17 3l4 4L8 20l-5 1zM14 6l4 4',
  down: 'M5 9l7 7 7-7',
  send: 'M3 4l18 8-18 8 2-8-2-8Zm2 8h9',
  star: 'M12 2Q13 11 22 12 13 13 12 22 11 13 2 12 11 11 12 2Z',
}

export function Icon({ name, size = 18 }: { name: string; size?: number }) {
  const d = paths[name] || ''
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={d} />
    </svg>
  )
}
