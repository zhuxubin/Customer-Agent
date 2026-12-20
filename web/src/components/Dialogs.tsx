import { FormEvent, ReactNode, useState } from 'react'
import { Card, CardAction, OrderDetail, ProductCoupon, SessionItem } from '../types'
import { Icon } from '../icons'
import { Art } from '../art'
import { formatMoney, Goods, petLabel } from './Goods'
import { orderToView } from '../orderUtils'
import { CardView } from './CardView'

export type DialogState =
  | { type: 'orders' }
  | { type: 'order_detail'; orderId?: number }
  | { type: 'logistics_full'; card: Card }
  | { type: 'size_table'; card: Card }
  | { type: 'product_detail'; card: Card }
  | { type: 'coupon_rules'; card?: Card }
  | { type: 'my_coupons' }
  | { type: 'edit_aftersale'; card: Card; messageId: number }
  | { type: 'history' }
  | { type: 'more_services' }
  | { type: 'emoji' }
  | { type: 'guide' }

interface DialogProps {
  dialog: DialogState
  onClose: () => void
  openDialog: (dialog: DialogState) => void
  orders: OrderDetail[]
  coupons: ProductCoupon[]
  sessions: SessionItem[]
  activeSessionId: number | null
  onOrderAction: (action: CardAction, order: OrderDetail) => void
  onSend: (text: string) => void
  onSwitchSession: (id: number) => void
  onNewSession: () => void
  onModifyAftersale: (messageId: number, card: Card, targetTitle: string, reason: string) => void
  onInsertEmoji: (emoji: string) => void
  onClaimCouponById: (couponId: number) => void
}

function Modal({
  title,
  onClose,
  children,
}: {
  title: string
  onClose: () => void
  children: ReactNode
}) {
  return (
    <div
      className="modal-backdrop"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div className="modal" role="dialog" aria-label={title}>
        <div className="between dialog-head">
          <h2>{title}</h2>
          <button className="icon" onClick={onClose} aria-label="关闭">
            ✕
          </button>
        </div>
        <div className="dialog-body">{children}</div>
      </div>
    </div>
  )
}

const MODE_LABEL: Record<string, string> = {
  ai: '小禾接待',
  queued: '排队中',
  human: '人工接待',
}

export function Dialogs(props: DialogProps) {
  const {
    dialog,
    onClose,
    openDialog,
    orders,
    coupons,
    sessions,
    activeSessionId,
    onOrderAction,
    onSend,
    onSwitchSession,
    onNewSession,
    onModifyAftersale,
    onInsertEmoji,
    onClaimCouponById,
  } = props

  if (dialog.type === 'orders') {
    return (
      <Modal title="我的订单" onClose={onClose}>
        {orders.length === 0 ? <p>暂无订单</p> : null}
        {orders.map((order) => (
          <div className="order" key={order.id}>
            <div className="between">
              <small>订单尾号 {order.order_no_tail}</small>
              <b className="accent">{order.status_label}</b>
            </div>
            {order.item ? (
              <Goods
                imageKey={order.item.image_key}
                name={order.item.product_name}
                sub={`${order.item.sku_title} × ${order.item.quantity}`}
              />
            ) : null}
            <div className="actions">
              {orderToView(order).actions.map((action) => (
                <button
                  key={action.label}
                  className={action.style || 'btn'}
                  onClick={() => onOrderAction(action, order)}
                >
                  {action.label}
                </button>
              ))}
            </div>
          </div>
        ))}
      </Modal>
    )
  }

  if (dialog.type === 'order_detail') {
    const order = orders.find((o) => o.id === dialog.orderId) || orders[0]
    if (!order) {
      return (
        <Modal title="订单详情" onClose={onClose}>
          <p>暂无订单</p>
        </Modal>
      )
    }
    return (
      <Modal title={`订单详情 · ${order.order_no_tail}`} onClose={onClose}>
        {order.item ? (
          <Goods
            imageKey={order.item.image_key}
            name={order.item.product_name}
            sub={`${order.item.sku_title} × ${order.item.quantity}`}
          />
        ) : null}
        <div className="facts">
          <small>实付款</small>
          <b>¥{formatMoney(order.paid_amount)}</b>
        </div>
        <div className="facts">
          <small>状态</small>
          <b>{order.status_label}</b>
        </div>
        <div className="actions">
          <button
            className="btn"
            onClick={() => {
              onClose()
              onSend(
                order.item ? `想了解一下这款${order.item.product_name}` : '商品咨询'
              )
            }}
          >
            咨询商品
          </button>
          {order.aftersale ? (
            <button
              className="primary"
              onClick={() => {
                onClose()
                onSend('查看售后进度')
              }}
            >
              售后进度
            </button>
          ) : order.shipment ? (
            <button
              className="primary"
              onClick={() => {
                onClose()
                onSend(`查看订单尾号 ${order.order_no_tail} 的物流`)
              }}
            >
              查看物流
            </button>
          ) : (
            <button
              className="primary"
              onClick={() => {
                onClose()
                onSend('申请换货')
              }}
            >
              申请售后
            </button>
          )}
        </div>
      </Modal>
    )
  }

  if (dialog.type === 'logistics_full') {
    const card = dialog.card
    return (
      <Modal title="完整物流" onClose={onClose}>
        {card.item ? (
          <Goods
            imageKey={card.item.image_key}
            name={card.item.product_name}
            sub={`${card.item.sku_title} × ${card.item.quantity}`}
          />
        ) : null}
        <div className="facts">
          <small>{card.carrier}</small>
          <b>{card.tracking_no}</b>
        </div>
        <p className="accent">预计 {card.eta_text} 送达</p>
        <div className="timeline">
          {(card.events || []).map((event, index) => (
            <div className="step" key={index}>
              {event.description}
              <small>{event.time_text}</small>
            </div>
          ))}
        </div>
        <div className="actions">
          <button
            className="soft"
            onClick={() => {
              onClose()
              onSend('可以放驿站吗？')
            }}
          >
            可以放驿站吗？
          </button>
          <button
            className="primary"
            onClick={() => {
              onClose()
              onSend('转人工')
            }}
          >
            转人工
          </button>
        </div>
      </Modal>
    )
  }

  if (dialog.type === 'size_table' && dialog.card.product) {
    const product = dialog.card.product
    return (
      <Modal title="尺码表" onClose={onClose}>
        <h3>{product.name}</h3>
        <p>按狗狗胸围选码，测量时让狗狗自然站立。</p>
        {product.size_chart.map((s) => (
          <div className="facts" key={s.name}>
            <small>
              胸围 {s.min}–{s.max} cm
            </small>
            <b>{s.name} 码</b>
          </div>
        ))}
      </Modal>
    )
  }

  if (dialog.type === 'product_detail' && dialog.card.product) {
    const card = dialog.card
    const product = card.product!
    return (
      <Modal title="商品详情" onClose={onClose}>
        <Goods
          imageKey={product.image_key}
          name={product.name}
          sub={card.note || product.subtitle}
          size={83}
          extra={
            <div className="price">
              ¥{formatMoney(card.price)} <small>{card.price_label}</small>
            </div>
          }
        />
        {card.coupon ? (
          <div className="warm">
            <b>
              <Icon name="coupon" /> {card.coupon.title}
            </b>
            {card.coupon.claimed ? (
              <button disabled>已领取 ✓</button>
            ) : (
              <button onClick={() => onClaimCouponById(card.coupon!.id)}>领券</button>
            )}
          </div>
        ) : null}
        <div className="facts">
          <small>适用宠物</small>
          <b>{petLabel(product.pet_type)}</b>
        </div>
        <p>{product.description}</p>
        <div className="actions">
          {product.size_chart.length > 0 ? (
            <button className="soft" onClick={() => openDialog({ type: 'size_table', card })}>
              尺码表
            </button>
          ) : null}
          {card.coupon ? (
            <button className="soft" onClick={() => openDialog({ type: 'coupon_rules', card })}>
              活动规则
            </button>
          ) : null}
        </div>
      </Modal>
    )
  }

  if (dialog.type === 'coupon_rules') {
    const coupon =
      dialog.card?.coupon || dialog.card?.coupons?.[0] || coupons[0] || null
    return (
      <Modal title="活动规则" onClose={onClose}>
        {coupon ? (
          <>
            <div className="warm">
              <b>
                <Icon name="coupon" /> {coupon.title}
              </b>
              {coupon.claimed ? (
                <button disabled>已领取 ✓</button>
              ) : (
                <button onClick={() => onClaimCouponById(coupon.id)}>领券</button>
              )}
            </div>
            <p>{coupon.description}</p>
            {coupon.product_name ? (
              <div className="facts">
                <small>适用商品</small>
                <b>{coupon.product_name}</b>
              </div>
            ) : null}
          </>
        ) : (
          <p>暂无进行中的活动</p>
        )}
        {dialog.card?.product ? (
          <button
            className="primary full"
            onClick={() => openDialog({ type: 'product_detail', card: dialog.card! })}
          >
            查看适用商品
          </button>
        ) : null}
      </Modal>
    )
  }

  if (dialog.type === 'my_coupons') {
    return (
      <Modal title="我的优惠券" onClose={onClose}>
        {coupons.length === 0 ? <p>暂无优惠券</p> : null}
        {coupons.map((coupon) => (
          <div key={coupon.id} style={{ marginBottom: 14 }}>
            <div className="card" style={{ marginTop: 0 }}>
              <div className="warm" style={{ marginTop: 0 }}>
                <b>
                  <Icon name="coupon" /> {coupon.title}
                </b>
                {coupon.claimed ? (
                  <button disabled>已领取 ✓</button>
                ) : (
                  <button onClick={() => onClaimCouponById(coupon.id)}>领券</button>
                )}
              </div>
              {coupon.product_name ? <p><small>适用商品　{coupon.product_name}</small></p> : null}
              <p><small>{coupon.description}</small></p>
            </div>
          </div>
        ))}
      </Modal>
    )
  }

  if (dialog.type === 'edit_aftersale') {
    return (
      <EditAftersaleDialog
        card={dialog.card}
        messageId={dialog.messageId}
        onClose={onClose}
        onModifyAftersale={onModifyAftersale}
        onSend={onSend}
      />
    )
  }

  if (dialog.type === 'history') {
    return (
      <Modal title="历史会话" onClose={onClose}>
        <button
          className="primary full"
          onClick={() => {
            onNewSession()
            onClose()
          }}
        >
          <Icon name="plus" /> 发起咨询
        </button>
        <div style={{ marginTop: 14 }}>
          {sessions.length === 0 ? <p>暂无历史会话</p> : null}
          {sessions.map((session) => (
            <div className="history-row" key={session.id}>
              <button
                className={`link ${session.id === activeSessionId ? 'selected' : ''}`}
                onClick={() => {
                  onSwitchSession(session.id)
                  onClose()
                }}
              >
                <span className="tile">
                  <Icon name="chat" size={18} />
                </span>
                <span className="grow">{session.title}</span>
                <small>{MODE_LABEL[session.mode]}</small>
              </button>
            </div>
          ))}
        </div>
      </Modal>
    )
  }

  if (dialog.type === 'more_services') {
    const items: [string, string, string, () => void][] = [
      ['orders', '我的订单', 'box', () => onSend('我的订单')],
      ['track', '查物流', 'truck', () => onSend('我的猫粮到哪儿了？')],
      ['swap', '退换售后', 'swap', () => onSend('胸背带偏小，想换 M 码')],
      ['promo', '优惠活动', 'coupon', () => onSend('宠物用品有哪些满减活动？')],
      ['product', '商品咨询', 'bag', () => onSend('胸背带尺码怎么选？')],
      ['coupons', '我的优惠', 'coupon', () => openDialog({ type: 'my_coupons' })],
      ['progress', '售后进度', 'clock', () => onSend('查看售后进度')],
      ['history', '历史会话', 'chat', () => openDialog({ type: 'history' })],
    ]
    return (
      <Modal title="更多服务" onClose={onClose}>
        {items.map(([key, label, icon, handler]) => (
          <button
            key={key}
            className="link"
            onClick={() => {
              onClose()
              handler()
            }}
          >
            <span className="tile">
              <Icon name={icon} size={20} />
            </span>
            <span className="grow">{label}</span>
            <Icon name="next" size={16} />
          </button>
        ))}
      </Modal>
    )
  }

  if (dialog.type === 'emoji') {
    const emojis = ['😊', '👍', '🙏', '😃', '👏', '😅', '😢', '🤔', '❤️', '👌', '🎉', '🌱']
    return (
      <Modal title="选择表情" onClose={onClose}>
        <div className="emoji-grid">
          {emojis.map((emoji) => (
            <button key={emoji} onClick={() => onInsertEmoji(emoji)}>
              {emoji}
            </button>
          ))}
        </div>
      </Modal>
    )
  }

  if (dialog.type === 'guide') {
    return (
      <Modal title="体验场景" onClose={onClose}>
        <p>可以直接在对话里输入下面的问题，体验商品咨询、物流查询、换货申请与转人工：</p>
        {[
          '狗狗胸围 45 cm，胸背带选什么码？有优惠吗？',
          '我的猫粮到哪儿了？',
          '胸背带偏小，想换 M 码',
          '宠物用品有哪些满减活动？',
          '猫粮能放驿站吗？白天不在家。',
        ].map((text) => (
          <button
            key={text}
            className="link"
            onClick={() => {
              onClose()
              onSend(text)
            }}
          >
            <span className="tile">
              <Icon name="chat" size={18} />
            </span>
            <span className="grow">{text}</span>
            <Icon name="next" size={16} />
          </button>
        ))}
      </Modal>
    )
  }

  return null
}

function EditAftersaleDialog({
  card,
  messageId,
  onClose,
  onModifyAftersale,
  onSend,
}: {
  card: Card
  messageId: number
  onClose: () => void
  onModifyAftersale: (messageId: number, card: Card, targetTitle: string, reason: string) => void
  onSend: (text: string) => void
}) {
  const targets = card.allowed_targets || []
  const reasons = card.allowed_reasons || []
  const [target, setTarget] = useState(card.target_title || targets[0] || '')
  const [reason, setReason] = useState(card.reason || reasons[0] || '')

  const submit = (e: FormEvent) => {
    e.preventDefault()
    onModifyAftersale(messageId, card, target, reason)
    onClose()
  }

  return (
    <Modal title="修改换货信息" onClose={onClose}>
      {card.item ? (
        <Goods
          imageKey={card.item.image_key}
          name={card.item.product_name}
          sub={`${card.item.sku_title} × ${card.item.quantity}`}
        />
      ) : null}
      <form onSubmit={submit}>
        <label>
          换为
          <select value={target} onChange={(e) => setTarget(e.target.value)}>
            {targets.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </label>
        <label>
          换货原因
          <select value={reason} onChange={(e) => setReason(e.target.value)}>
            {reasons.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </label>
        <div className="actions">
          <button type="button" className="btn" onClick={onClose}>
            取消
          </button>
          <button type="submit" className="primary">
            保存修改
          </button>
        </div>
      </form>
      <button
        className="text full"
        style={{ marginTop: 10 }}
        onClick={() => {
          onClose()
          onSend('转人工')
        }}
      >
        有问题？转人工
      </button>
    </Modal>
  )
}

export function UnusedArt() {
  return <Art id="bot" size={1} />
}
