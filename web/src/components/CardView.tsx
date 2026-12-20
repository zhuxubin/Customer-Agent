import { Card, CardAction } from '../types'
import { Icon } from '../icons'
import { Art } from '../art'
import { formatMoney, Goods, petLabel, shortSizeTitle } from './Goods'

interface Props {
  card: Card
  messageId: number
  onAction: (messageId: number, action: CardAction, card: Card) => void
}

export function CardView({ card, messageId, onAction }: Props) {
  const act = (action: CardAction, ctx: Card = card) => () => onAction(messageId, action, ctx)

  if (card.type === 'product' && card.product) {
    const product = card.product
    const coupon = card.coupon
    const actions = card.actions || []
    const warm = actions.find((a) => a.style === 'warm') as CardAction | undefined
    const primary = actions.filter((a) => a.style === 'primary')
    const textActions = actions.filter((a) => a.style === 'text')
    return (
      <div className="card">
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
        <div className="pet-line">
          <small>适用：{petLabel(product.pet_type)}</small>
        </div>
        {coupon && warm ? (
          <div className="warm">
            <b>
              <Icon name="coupon" /> {coupon.title}
            </b>
            <button disabled={warm.disabled} onClick={act(warm)}>
              {warm.label}
            </button>
          </div>
        ) : coupon && coupon.claimed ? (
          <div className="warm">
            <b>
              <Icon name="coupon" /> {coupon.title}
            </b>
            <button disabled>已领取 ✓</button>
          </div>
        ) : null}
        {coupon ? <small>优惠以结算页为准</small> : null}
        {primary.map((a) => (
          <div className="actions" key={a.label}>
            <button className="primary" onClick={act(a)}>
              {a.label}
            </button>
          </div>
        ))}
        {textActions.length > 0 ? (
          <div className="actions">
            {textActions.map((a) => (
              <button key={a.label} className="text" onClick={act(a)}>
                {a.icon ? <Icon name={a.icon} size={16} /> : null}
                {a.label}
              </button>
            ))}
          </div>
        ) : null}
      </div>
    )
  }

  if (card.type === 'product_list') {
    const items = card.products || []
    return (
      <div className="card product-list">
        <div className="between">
          <h3>{card.title || '为你推荐'}</h3>
        </div>
        {items.map((item, index) => {
          const product = item.product
          const pseudoCard: Card = {
            type: 'product',
            product,
            coupon: item.coupon || null,
            price: item.price,
            price_label: item.price_label,
            note: product.subtitle,
            actions: [],
          }
          return (
            <div className="pl-item" key={`${product.id}-${index}`}>
              <Art id={product.image_key} size={56} />
              <div className="grow">
                <b>{product.name}</b>
                <small>{product.subtitle}</small>
                <div className="pl-meta">
                  <span className="pet-tag">适用：{petLabel(item.pet_type)}</span>
                  <b className="pl-price">
                    ¥{formatMoney(item.price)} <small>{item.price_label}</small>
                  </b>
                </div>
                <button
                  className="soft pl-detail"
                  onClick={() =>
                    onAction(
                      messageId,
                      { action: 'open', target: 'product_detail', label: '查看详情' },
                      pseudoCard,
                    )
                  }
                >
                  查看详情
                </button>
              </div>
            </div>
          )
        })}
      </div>
    )
  }

  if (card.type === 'size_table') {
    return (
      <div className="card">
        <h3>{card.title}</h3>
        <p style={{ marginTop: 6 }}>{card.subtitle}</p>
        {(card.size_chart || []).map((s) => (
          <div className="facts" key={s.name}>
            <small>
              胸围 {s.min}–{s.max} cm
            </small>
            <b>{s.name} 码</b>
          </div>
        ))}
      </div>
    )
  }

  if (card.type === 'orders') {
    return (
      <div className="card">
        {(card.orders || []).map((order) => (
          <div className="order" key={order.order_id}>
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
              {order.actions.map((a) => (
                <button
                  key={a.label}
                  className={a.style || 'btn'}
                  onClick={act(a, { ...card, order_id: a.order_id ?? order.order_id })}
                >
                  {a.label}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
    )
  }

  if (card.type === 'logistics') {
    const item = card.item
    return (
      <div className="card">
        <div className="delivery">
          <div className="between">
            <div>
              <strong>预计送达</strong>
              <br />
              {card.eta_text}
            </div>
            <Icon name="truck" size={40} />
          </div>
        </div>
        {item ? (
          <Goods
            imageKey={item.image_key}
            name={item.product_name}
            sub={`${item.sku_title} × ${item.quantity}`}
            size={53}
            extra={
              <small>
                {card.carrier} {card.tracking_no}
              </small>
            }
          />
        ) : null}
        <div className="timeline">
          {(card.events || []).slice(0, 2).map((event, index) => (
            <div className="step" key={index}>
              {event.description}
              <small>{event.time_text}</small>
            </div>
          ))}
        </div>
        {(card.actions || []).map((a) => (
          <button key={a.label} className={`${a.style || 'soft'} full`} onClick={act(a)}>
            {a.label}
          </button>
        ))}
      </div>
    )
  }

  if (card.type === 'aftersale_confirm') {
    const item = card.item
    return (
      <div className="card">
        <div className="between">
          <h3>{card.title}</h3>
          <span className="tag">{card.tag}</span>
        </div>
        {item ? (
          <Goods
            imageKey={item.image_key}
            name={item.product_name}
            sub={`${item.sku_title} × ${item.quantity}`}
            size={58}
          />
        ) : null}
        <div className="sizes">
          <div>
            <small>原规格</small>
            <strong style={{ color: 'var(--ink)' }}>{shortSizeTitle(card.original_title)}</strong>
          </div>
          <span className="arrow">
            <Icon name="arrow" size={24} />
          </span>
          <div>
            <small>换为</small>
            <strong>{card.target_title || '-'}</strong>
          </div>
        </div>
        <div className="facts">
          <small>{card.type_label || '换货'}原因</small>
          <b>{card.reason}</b>
        </div>
        <div className="facts">
          <small>{card.type_label || '换货'}数量</small>
          <b>{card.quantity} 件</b>
        </div>
        <div className="note">
          <Icon name="shield" size={15} /> {card.note}
        </div>
        <div className="actions">
          {(card.actions || []).map((a) => (
            <button key={a.label} className={a.style || 'btn'} onClick={act(a)}>
              {a.label}
            </button>
          ))}
        </div>
      </div>
    )
  }

  if (card.type === 'aftersale_progress') {
    const item = card.item
    return (
      <div className="card">
        <div className="between">
          <h3>{card.title}</h3>
          <span className="tag">{card.tag}</span>
        </div>
        {item ? (
          <Goods
            imageKey={item.image_key}
            name={item.product_name}
            sub={`${item.sku_title} × ${item.quantity}`}
          />
        ) : null}
        <div className="facts">
          <small>申请编号</small>
          <b>{card.ticket_no}</b>
        </div>
        {card.target_title ? (
          <div className="facts">
            <small>{card.type_label || '换货'}规格</small>
            <b>
              {card.original_title} → {card.target_title}
            </b>
          </div>
        ) : null}
        <div className="facts">
          <small>{card.type_label || '售后'}原因</small>
          <b>{card.reason}</b>
        </div>
        <div className="facts">
          <small>数量</small>
          <b>{card.quantity} 件</b>
        </div>
        <div className="note">{card.note}</div>
      </div>
    )
  }

  if (card.type === 'coupon') {
    const actions = card.actions || []
    return (
      <div className="card">
        {(card.coupons || []).map((coupon) => (
          <div key={coupon.id}>
            <div className="warm">
              <b>
                <Icon name="coupon" /> {coupon.title}
              </b>
              {coupon.claimed ? (
                <button disabled>已领取 ✓</button>
              ) : (
                <button
                  onClick={act({
                    action: 'claim_coupon',
                    label: '领券',
                    coupon_id: coupon.id,
                  })}
                >
                  领券
                </button>
              )}
            </div>
            {coupon.product_name ? <p><small>适用商品　{coupon.product_name}</small></p> : null}
          </div>
        ))}
        {actions.length > 0 ? (
          <div className="actions">
            {actions.map((a) => (
              <button key={a.label} className={a.style || 'btn'} onClick={act(a)}>
                {a.label}
              </button>
            ))}
          </div>
        ) : null}
      </div>
    )
  }

  return null
}
