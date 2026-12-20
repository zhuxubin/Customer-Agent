import { ReactNode } from 'react'
import { Art } from '../art'

export function Goods({
  imageKey,
  name,
  sub,
  size = 65,
  extra,
}: {
  imageKey: string
  name: string
  sub?: string
  size?: number
  extra?: ReactNode
}) {
  return (
    <div className="item">
      <Art id={imageKey} size={size} />
      <div className="grow">
        <b>{name}</b>
        {sub ? <small>{sub}</small> : null}
        {extra}
      </div>
    </div>
  )
}

export function formatMoney(n: number | undefined | null): string {
  if (n === undefined || n === null) return '0'
  return Number.isInteger(n) ? String(n) : n.toFixed(2)
}

export function shortSizeTitle(title: string | undefined | null): string {
  if (!title) return ''
  const m = title.match(/([A-Za-z0-9]+)\s*码/)
  return m ? `${m[1].toUpperCase()} 码` : title
}

export function petLabel(petType: string | undefined | null): string {
  if (petType === 'cat') return '猫咪'
  if (petType === 'dog') return '狗狗'
  return '猫犬通用'
}
