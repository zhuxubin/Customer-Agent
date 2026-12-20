export interface User {
  id: number
  username: string
  display_name: string
  role: 'customer' | 'agent'
}

export interface AgentInfo {
  id: number
  user_id: number
  display_name: string
}

export interface SessionItem {
  id: number
  customer_id: number
  title: string
  mode: 'ai' | 'queued' | 'human'
  agent: AgentInfo | null
  last_message_at: string | null
  created_at: string
  queue_position?: number | null
  handoff_summary?: string | null
}

export interface MessageBlock {
  type: 'text' | 'card' | 'suggest'
  text?: string
  card?: Card
  items?: string[]
}

export interface MessageItem {
  id: number
  session_id: number
  sender_type: 'customer' | 'ai' | 'agent' | 'system'
  sender_id: number | null
  sender_name: string | null
  blocks: MessageBlock[]
  created_at: string
}

export interface CardAction {
  action: string
  label: string
  style?: string
  text?: string
  target?: string
  icon?: string
  coupon_id?: number
  order_id?: number
  disabled?: boolean
}

export interface SizeChartItem {
  name: string
  min: number
  max: number
}

export interface ProductCoupon {
  id: number
  title: string
  threshold_amount: number
  discount_amount: number
  valid_days: number
  per_user_limit: number
  description: string
  product_id: number | null
  product_name?: string | null
  claimed: boolean
  claimed_at?: string | null
  expires_at?: string | null
}

export interface ProductData {
  id: number
  name: string
  subtitle: string
  description: string
  category?: string
  image_key: string
  pet_type?: string
  original_price: number
  sale_price: number
  size_chart: SizeChartItem[]
  skus: { id: number; title: string; price: number; stock: number }[]
}

export interface ProductListItem {
  product: ProductData
  coupon?: ProductCoupon | null
  price: number
  price_label: string
  pet_type?: string
  match_score?: number | null
}

export interface CardItemView {
  product_name: string
  sku_title: string
  quantity: number
  image_key: string
}

export interface Card {
  type: string
  product?: ProductData
  products?: ProductListItem[]
  coupon?: ProductCoupon | null
  coupons?: ProductCoupon[]
  price?: number
  price_label?: string
  note?: string | null
  actions?: CardAction[]
  title?: string
  subtitle?: string
  size_chart?: SizeChartItem[]
  product_id?: number
  orders?: OrderView[]
  order_id?: number
  order_no_tail?: string
  eta_text?: string
  carrier?: string
  tracking_no?: string
  item?: CardItemView | null
  events?: { description: string; time_text: string }[]
  tag?: string
  ticket_no?: string
  type_label?: string
  status?: string
  status_label?: string
  original_title?: string
  target_title?: string | null
  reason?: string
  quantity?: number
  allowed_targets?: string[]
  allowed_reasons?: string[]
  note_text?: string
}

export interface OrderItemView {
  product_name: string
  sku_title: string
  quantity: number
  image_key: string
}

export interface OrderView {
  order_id: number
  order_no_tail: string
  status: string
  status_label: string
  paid_amount: number
  receiver_name?: string
  receiver_phone?: string
  receiver_address?: string
  item: OrderItemView | null
  shipment?: { carrier: string; tracking_no: string; eta_text: string } | null
  aftersale?: { id: number; ticket_no: string; status: string; status_label: string } | null
  actions: CardAction[]
}

export interface OrderDetail {
  id: number
  order_no: string
  order_no_tail: string
  status: string
  status_label: string
  paid_amount: number
  discount_amount: number
  receiver_name: string
  receiver_phone: string
  receiver_address: string
  created_at: string
  item: (OrderItemView & { product_id: number; sku_id: number | null }) | null
  shipment: { carrier: string; tracking_no: string; eta_text: string } | null
  aftersale: { id: number; ticket_no: string; status: string; status_label: string } | null
}

export interface WsEvent {
  type: string
  data?: any
}
