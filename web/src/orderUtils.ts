import { CardAction, OrderDetail, OrderView } from './types'

export function orderActions(order: OrderDetail): CardAction[] {
  const actions: CardAction[] = [
    { action: 'open', target: 'order_detail', label: '咨询订单', style: 'btn', order_id: order.id },
  ]
  if (order.aftersale) {
    actions.push({ action: 'ask', text: '查看售后进度', label: '售后进度', style: 'soft' })
  } else if (order.status === 'delivered') {
    actions.push({ action: 'ask', text: '申请换货', label: '申请售后', style: 'soft' })
  } else if (order.shipment) {
    actions.push({
      action: 'ask',
      text: `查看订单尾号 ${order.order_no_tail} 的物流`,
      label: '查看物流',
      style: 'soft',
    })
  }
  return actions
}

export function orderToView(order: OrderDetail): OrderView {
  return {
    order_id: order.id,
    order_no_tail: order.order_no_tail,
    status: order.status,
    status_label: order.status_label,
    paid_amount: order.paid_amount,
    receiver_name: order.receiver_name,
    receiver_phone: order.receiver_phone,
    receiver_address: order.receiver_address,
    item: order.item
      ? {
          product_name: order.item.product_name,
          sku_title: order.item.sku_title,
          quantity: order.item.quantity,
          image_key: order.item.image_key,
        }
      : null,
    shipment: order.shipment,
    aftersale: order.aftersale,
    actions: orderActions(order),
  }
}
