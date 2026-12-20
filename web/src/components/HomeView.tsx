import { useState } from 'react'
import { Art } from '../art'
import { Icon } from '../icons'
import { OrderDetail } from '../types'
import { Goods } from './Goods'
import { DialogState } from './Dialogs'

const FAQ_BATCHES = [
  [
    '宠物用品有哪些满减活动？',
    '胸背带尺码怎么选？',
    '胸背带偏小，怎么换货？',
  ],
  [
    '猫粮开封后怎么保存？',
    '可以修改收货地址吗？',
    '包裹可以放驿站吗？',
  ],
]

const SERVICES: { label: string; icon: string; text: string }[] = [
  { label: '我的订单', icon: 'box', text: '我的订单' },
  { label: '查物流', icon: 'truck', text: '我的猫粮到哪儿了？' },
  { label: '退换售后', icon: 'swap', text: '胸背带偏小，想换 M 码' },
  { label: '优惠活动', icon: 'coupon', text: '宠物用品有哪些满减活动？' },
]

export function HomeView({
  orders,
  compact,
  onSend,
  onOpenDialog,
}: {
  orders: OrderDetail[]
  compact: boolean
  onSend: (text: string) => void
  onOpenDialog: (dialog: DialogState) => void
}) {
  const [batch, setBatch] = useState(0)
  const recent = orders[0]

  return (
    <>
      <div className="hero">
        <div>
          <h1>你好，我是小禾</h1>
          <p>想给毛孩子挑点什么？</p>
        </div>
        <div className="art">
          <Art id="bot" size={110} />
        </div>
      </div>

      <div className="homecard grid">
        {SERVICES.map((service) => (
          <button key={service.label} onClick={() => onSend(service.text)}>
            <span className="tile">
              <Icon name={service.icon} size={24} />
            </span>
            {service.label}
          </button>
        ))}
      </div>

      {compact && recent ? (
        <div className="homecard">
          <div className="between">
            <h3>最近订单</h3>
            <button className="text" onClick={() => onOpenDialog({ type: 'orders' })}>
              全部订单 <Icon name="next" size={14} />
            </button>
          </div>
          {recent.item ? (
            <Goods
              imageKey={recent.item.image_key}
              name={recent.item.product_name}
              sub={`${recent.item.sku_title} × ${recent.item.quantity}`}
              size={68}
              extra={
                <div className="row" style={{ marginTop: 8 }}>
                  <button
                    className="pill"
                    onClick={() => onOpenDialog({ type: 'order_detail', orderId: recent.id })}
                  >
                    咨询订单
                  </button>
                  <button
                    className="pill"
                    onClick={() => onSend(`查看订单尾号 ${recent.order_no_tail} 的物流`)}
                  >
                    查看物流
                  </button>
                </div>
              }
            />
          ) : null}
        </div>
      ) : null}

      <div className="homecard faq">
        <div className="between">
          <h3>大家都在问</h3>
          <button className="text" onClick={() => setBatch((b) => 1 - b)}>
            <Icon name="swap" size={16} /> 换一批
          </button>
        </div>
        {FAQ_BATCHES[batch].map((question) => (
          <button key={question} className="link" onClick={() => onSend(question)}>
            <span className="grow">{question}</span>
            <Icon name="next" size={16} />
          </button>
        ))}
      </div>
    </>
  )
}
