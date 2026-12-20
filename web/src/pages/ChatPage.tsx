import { FormEvent, useEffect, useMemo, useRef, useState } from 'react'
import { api, getToken, wsUrl } from '../api'
import { Art } from '../art'
import { Icon } from '../icons'
import { Card, CardAction, MessageItem, OrderDetail, ProductCoupon, SessionItem, User, WsEvent } from '../types'
import { CardView } from '../components/CardView'
import { DialogState, Dialogs } from '../components/Dialogs'
import { Goods } from '../components/Goods'
import { HomeView } from '../components/HomeView'
import { orderActions } from '../orderUtils'

function useMediaQuery(query: string) {
  const [matches, setMatches] = useState(() => window.matchMedia(query).matches)
  useEffect(() => {
    const mql = window.matchMedia(query)
    const onChange = () => setMatches(mql.matches)
    mql.addEventListener('change', onChange)
    setMatches(mql.matches)
    return () => mql.removeEventListener('change', onChange)
  }, [query])
  return matches
}

function pad(n: number) {
  return String(n).padStart(2, '0')
}

function friendlyMessageTime(iso: string | null | undefined): string {
  if (!iso) return ''
  const d = new Date(iso)
  const now = new Date()
  const hm = `${pad(d.getHours())}:${pad(d.getMinutes())}`
  if (d.toDateString() === now.toDateString()) return `今天 ${hm}`
  const yesterday = new Date(now)
  yesterday.setDate(now.getDate() - 1)
  if (d.toDateString() === yesterday.toDateString()) return `昨天 ${hm}`
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${hm}`
}

function isToday(iso: string | null | undefined): boolean {
  if (!iso) return true
  return new Date(iso).toDateString() === new Date().toDateString()
}

function messageText(message: MessageItem): string {
  return message.blocks
    .filter((b) => b.type === 'text')
    .map((b) => b.text || '')
    .join('\n')
}

function findCouponCardMessage(messages: MessageItem[], couponId: number): MessageItem | null {
  for (let i = messages.length - 1; i >= 0; i--) {
    const message = messages[i]
    for (const block of message.blocks) {
      if (block.type !== 'card' || !block.card) continue
      const card = block.card
      if (
        (card.type === 'product' && card.coupon?.id === couponId) ||
        (card.type === 'coupon' && (card.coupons || []).some((c) => c.id === couponId)) ||
        (card.type === 'product_list' &&
          (card.products || []).some((item) => item.coupon?.id === couponId))
      ) {
        return message
      }
    }
  }
  return null
}

export function ChatPage({ user, onLogout }: { user: User; onLogout: () => void }) {
  const isCompact = useMediaQuery('(max-width:700px)')
  const [sessions, setSessions] = useState<SessionItem[]>([])
  const [activeId, setActiveId] = useState<number | null>(null)
  const [activeSession, setActiveSession] = useState<SessionItem | null>(null)
  const [messages, setMessages] = useState<MessageItem[]>([])
  const [orders, setOrders] = useState<OrderDetail[]>([])
  const [coupons, setCoupons] = useState<ProductCoupon[]>([])
  const [streamingText, setStreamingText] = useState('')
  const [aiThinking, setAiThinking] = useState(false)
  const [queuePosition, setQueuePosition] = useState<number | null>(null)
  const [input, setInput] = useState('')
  const [toast, setToast] = useState('')
  const [dialog, setDialog] = useState<DialogState | null>(null)

  const wsRef = useRef<WebSocket | null>(null)
  const activeIdRef = useRef<number | null>(null)
  const feedRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const toastTimer = useRef<number | undefined>(undefined)

  useEffect(() => {
    document.body.className = isCompact ? 'compact' : 'wide'
    return () => {
      document.body.className = ''
    }
  }, [isCompact])

  const showToast = (text: string) => {
    setToast(text)
    window.clearTimeout(toastTimer.current)
    toastTimer.current = window.setTimeout(() => setToast(''), 2400)
  }

  const refreshOrders = () => {
    api<{ orders: OrderDetail[] }>('/api/me/orders')
      .then((res) => setOrders(res.orders))
      .catch(() => undefined)
  }

  const refreshCoupons = () => {
    api<{ coupons: ProductCoupon[] }>('/api/me/coupons')
      .then((res) => setCoupons(res.coupons))
      .catch(() => undefined)
  }

  const selectSession = async (id: number) => {
    setActiveId(id)
    activeIdRef.current = id
    setStreamingText('')
    setAiThinking(false)
    setQueuePosition(null)
    try {
      const [sessRes, msgRes] = await Promise.all([
        api<{ session: SessionItem }>(`/api/sessions/${id}`),
        api<{ messages: MessageItem[] }>(`/api/sessions/${id}/messages`),
      ])
      if (activeIdRef.current !== id) return
      setActiveSession(sessRes.session)
      setQueuePosition(sessRes.session.queue_position ?? null)
      setMessages(msgRes.messages)
    } catch (err) {
      showToast((err as Error).message)
    }
  }

  const updateSessionInList = (session: SessionItem) => {
    setSessions((prev) => {
      if (!prev.some((s) => s.id === session.id)) return [session, ...prev]
      return prev.map((s) => (s.id === session.id ? { ...s, ...session } : s))
    })
  }

  const handleEvent = (ev: WsEvent) => {
    const d = ev.data || {}
    switch (ev.type) {
      case 'message.created': {
        const msg = d as MessageItem
        if (msg.session_id === activeIdRef.current) {
          if (msg.sender_type === 'ai') {
            setStreamingText('')
            setAiThinking(false)
          }
          setMessages((prev) => (prev.some((m) => m.id === msg.id) ? prev : [...prev, msg]))
        }
        setSessions((prev) => {
          if (!prev.some((s) => s.id === msg.session_id)) return prev
          const updated = prev.map((s) =>
            s.id === msg.session_id ? { ...s, last_message_at: msg.created_at } : s,
          )
          updated.sort((a, b) =>
            (b.last_message_at || b.created_at).localeCompare(a.last_message_at || a.created_at),
          )
          return updated
        })
        break
      }
      case 'message.updated': {
        const msg = d as MessageItem
        if (msg.session_id === activeIdRef.current) {
          setMessages((prev) => prev.map((m) => (m.id === msg.id ? msg : m)))
        }
        break
      }
      case 'ai.delta':
        if (d.session_id === activeIdRef.current) {
          setAiThinking(false)
          setStreamingText((prev) => prev + (d.delta || ''))
        }
        break
      case 'ai.failed':
        if (d.session_id === activeIdRef.current) {
          setStreamingText('')
          setAiThinking(false)
          if (d.message) showToast(d.message)
        }
        break
      case 'session.updated': {
        const s = d as SessionItem
        updateSessionInList(s)
        if (s.id === activeIdRef.current) {
          setActiveSession(s)
          setQueuePosition(s.mode === 'queued' ? (s.queue_position ?? null) : null)
        }
        break
      }
      case 'queue.updated':
        if (d.session_id === activeIdRef.current) setQueuePosition(d.position)
        break
      case 'toast':
        if (!d.session_id || d.session_id === activeIdRef.current) showToast(d.text)
        break
      case 'user.data_updated':
        if (d.scope === 'orders') refreshOrders()
        if (d.scope === 'coupons') refreshCoupons()
        break
      case 'error':
        if (!d.session_id || d.session_id === activeIdRef.current) showToast(d.message || '操作失败')
        break
    }
  }

  useEffect(() => {
    let closed = false
    let timer: number | undefined
    const connect = () => {
      const ws = new WebSocket(wsUrl(getToken()))
      wsRef.current = ws
      ws.onmessage = (event) => {
        try {
          handleEvent(JSON.parse(event.data))
        } catch {
          // 忽略无法解析的消息
        }
      }
      ws.onclose = () => {
        if (!closed) timer = window.setTimeout(connect, 1500)
      }
    }
    connect()
    return () => {
      closed = true
      window.clearTimeout(timer)
      wsRef.current?.close()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    ;(async () => {
      try {
        const [sessRes, ordersRes, couponsRes] = await Promise.all([
          api<{ sessions: SessionItem[] }>('/api/sessions'),
          api<{ orders: OrderDetail[] }>('/api/me/orders'),
          api<{ coupons: ProductCoupon[] }>('/api/me/coupons'),
        ])
        setOrders(ordersRes.orders)
        setCoupons(couponsRes.coupons)
        let list = sessRes.sessions
        if (list.length === 0) {
          const created = await api<{ session: SessionItem }>('/api/sessions', { method: 'POST' })
          list = [created.session]
        }
        setSessions(list)
        await selectSession(list[0].id)
      } catch (err) {
        showToast((err as Error).message)
      }
    })()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    const el = feedRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [messages, streamingText, aiThinking, activeSession?.mode])

  const sendWs = (payload: unknown) => {
    const ws = wsRef.current
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(payload))
    } else {
      showToast('连接已断开，请稍后重试')
    }
  }

  const sendMessage = (raw: string) => {
    const text = raw.trim()
    if (!text) {
      inputRef.current?.focus()
      return
    }
    if (!activeId) return
    sendWs({ type: 'message.send', data: { session_id: activeId, text } })
    setInput('')
    if ((activeSession?.mode || 'ai') === 'ai') setAiThinking(true)
  }

  const createSession = async () => {
    try {
      const res = await api<{ session: SessionItem }>('/api/sessions', { method: 'POST' })
      setSessions((prev) => [res.session, ...prev])
      await selectSession(res.session.id)
    } catch (err) {
      showToast((err as Error).message)
    }
  }

  const requestHandoff = async () => {
    if (!activeId) return
    try {
      const res = await api<{ session: SessionItem }>(`/api/sessions/${activeId}/handoff`, {
        method: 'POST',
      })
      setActiveSession(res.session)
      setQueuePosition(res.session.queue_position ?? null)
      updateSessionInList(res.session)
    } catch (err) {
      showToast((err as Error).message)
    }
  }

  const cancelHandoff = async () => {
    if (!activeId) return
    try {
      const res = await api<{ session: SessionItem }>(`/api/sessions/${activeId}/cancel-handoff`, {
        method: 'POST',
      })
      setActiveSession(res.session)
      setQueuePosition(null)
      updateSessionInList(res.session)
    } catch (err) {
      showToast((err as Error).message)
    }
  }

  const endHumanSession = async () => {
    if (!activeId) return
    try {
      const res = await api<{ session: SessionItem }>(`/api/sessions/${activeId}/end`, {
        method: 'POST',
      })
      setActiveSession(res.session)
      setQueuePosition(null)
      updateSessionInList(res.session)
    } catch (err) {
      showToast((err as Error).message)
    }
  }

  const handleCardAction = (messageId: number, action: CardAction, card: Card) => {
    if (!activeId || action.disabled) return
    if (action.action === 'ask' && action.text) {
      sendMessage(action.text)
      return
    }
    if (action.action === 'open' && action.target) {
      if (action.target === 'order_detail') {
        setDialog({ type: 'order_detail', orderId: action.order_id })
      } else if (action.target === 'logistics_full') {
        setDialog({ type: 'logistics_full', card })
      } else if (action.target === 'size_table') {
        setDialog({ type: 'size_table', card })
      } else if (action.target === 'product_detail') {
        setDialog({ type: 'product_detail', card })
      } else if (action.target === 'coupon_rules') {
        setDialog({ type: 'coupon_rules', card })
      }
      return
    }
    if (action.action === 'claim_coupon' && action.coupon_id) {
      sendWs({
        type: 'card.action',
        data: {
          session_id: activeId,
          message_id: messageId,
          action: 'claim_coupon',
          payload: { coupon_id: action.coupon_id },
        },
      })
      return
    }
    if (action.action === 'confirm_aftersale') {
      sendWs({
        type: 'card.action',
        data: { session_id: activeId, message_id: messageId, action: 'confirm_aftersale' },
      })
      return
    }
    if (action.action === 'modify_aftersale') {
      setDialog({ type: 'edit_aftersale', card, messageId })
    }
  }

  const handleOrderAction = (action: CardAction, order: OrderDetail) => {
    if (action.action === 'open' && action.target === 'order_detail') {
      setDialog({ type: 'order_detail', orderId: order.id })
      return
    }
    if (action.action === 'ask' && action.text) {
      setDialog(null)
      setActiveId(activeId)
      sendMessage(action.text)
    }
  }

  const claimCouponById = (couponId: number) => {
    if (!activeId) return
    const message = findCouponCardMessage(messages, couponId)
    if (!message) {
      showToast('请先发送“优惠活动”咨询后再领取优惠券')
      return
    }
    sendWs({
      type: 'card.action',
      data: {
        session_id: activeId,
        message_id: message.id,
        action: 'claim_coupon',
        payload: { coupon_id: couponId },
      },
    })
  }

  const modifyAftersale = (messageId: number, _card: Card, targetTitle: string, reason: string) => {
    if (!activeId) return
    sendWs({
      type: 'card.action',
      data: {
        session_id: activeId,
        message_id: messageId,
        action: 'modify_aftersale',
        payload: { target_title: targetTitle, reason },
      },
    })
  }

  const insertEmoji = (emoji: string) => {
    setInput((prev) => prev + emoji)
    setDialog(null)
    window.setTimeout(() => inputRef.current?.focus(), 0)
  }

  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    sendMessage(input)
    inputRef.current?.focus()
  }

  const mode = activeSession?.mode || 'ai'
  const waiting = mode === 'queued'
  const human = mode === 'human'
  const isEmpty = messages.length === 0 && !streamingText && !waiting
  const title = waiting
    ? '等待人工接入'
    : human
      ? `人工客服 · ${activeSession?.agent?.display_name || ''}`
      : '小禾宠物客服'
  const placeholder = waiting
    ? '给人工客服留言…'
    : human
      ? `回复${activeSession?.agent?.display_name || '人工客服'}…`
      : '输入你想问的问题…'

  const grouped = useMemo(() => {
    const today: SessionItem[] = []
    const earlier: SessionItem[] = []
    for (const session of sessions) {
      if (isToday(session.last_message_at || session.created_at)) today.push(session)
      else earlier.push(session)
    }
    return { today, earlier }
  }, [sessions])

  const quickItems: { label: string; icon: string; onClick: () => void }[] = isEmpty
    ? [
        { label: '商品咨询', icon: 'bag', onClick: () => sendMessage('胸背带尺码怎么选？') },
        {
          label: '我的优惠',
          icon: 'coupon',
          onClick: () => {
            refreshCoupons()
            setDialog({ type: 'my_coupons' })
          },
        },
        { label: '历史会话', icon: 'clock', onClick: () => setDialog({ type: 'history' }) },
      ]
    : [
        { label: '我的订单', icon: 'box', onClick: () => sendMessage('我的订单') },
        { label: '售后进度', icon: 'swap', onClick: () => sendMessage('查看售后进度') },
        { label: '历史会话', icon: 'clock', onClick: () => setDialog({ type: 'history' }) },
      ]

  const renderMessage = (message: MessageItem) => {
    if (message.sender_type === 'customer') {
      return (
        <div className="mine" key={message.id}>
          {messageText(message)}
        </div>
      )
    }
    if (message.sender_type === 'system') {
      return (
        <div className="notice" key={message.id}>
          {messageText(message)}
        </div>
      )
    }
    const ai = message.sender_type === 'ai'
    return (
      <div className="reply" key={message.id}>
        {ai ? (
          <div className="avatar">
            <Art id="bot" size={34} />
          </div>
        ) : (
          <div className="initial">{(message.sender_name || '人')[0]}</div>
        )}
        <div>
          <div className="by">
            {ai ? '小禾 · 智能客服' : `${message.sender_name || '人工客服'} · 人工客服`}
          </div>
          {message.blocks.map((block, index) => {
            if (block.type === 'text') {
              return (
                <div className="bubble" key={index}>
                  {block.text}
                </div>
              )
            }
            if (block.type === 'card' && block.card) {
              return (
                <CardView
                  key={index}
                  card={block.card}
                  messageId={message.id}
                  onAction={handleCardAction}
                />
              )
            }
            if (block.type === 'suggest') {
              return (
                <div className="suggest" key={index}>
                  {(block.items || []).map((text) => (
                    <button key={text} className="pill" onClick={() => sendMessage(text)}>
                      {text}
                    </button>
                  ))}
                </div>
              )
            }
            return null
          })}
        </div>
      </div>
    )
  }

  const headerButton = waiting ? (
    <button className="outline" onClick={cancelHandoff}>
      取消排队
    </button>
  ) : human ? (
    <button className="outline" onClick={endHumanSession}>
      结束会话
    </button>
  ) : (
    <button className="outline" onClick={requestHandoff}>
      <Icon name="head" size={16} /> 转人工
    </button>
  )

  return (
    <>
      <div className="bar">
        <div className="logo">
          <Art id="bot" size={40} />
          小禾宠物店 <small>智能客服</small>
        </div>
        <div className="row">
          <button onClick={() => setDialog({ type: 'guide' })}>体验场景</button>
        </div>
      </div>

      <div id="shell">
        {!isCompact ? (
          <aside id="left">
            <button className="primary" onClick={createSession}>
              <Icon name="plus" size={18} /> 发起咨询
            </button>
            <div className="history">
              {grouped.today.length > 0 ? <small>今天</small> : null}
              {grouped.today.map((session) => (
                <button
                  key={session.id}
                  className={session.id === activeId ? 'selected' : ''}
                  onClick={() => selectSession(session.id)}
                >
                  <Icon name="chat" size={18} />
                  <span>{session.title}</span>
                </button>
              ))}
              {grouped.earlier.length > 0 ? <small>更早</small> : null}
              {grouped.earlier.map((session) => (
                <button
                  key={session.id}
                  className={session.id === activeId ? 'selected' : ''}
                  onClick={() => selectSession(session.id)}
                >
                  <Icon name="chat" size={18} />
                  <span>{session.title}</span>
                </button>
              ))}
            </div>
            <div className="account">
              <div className="initial">{user.display_name[0]}</div>
              <div className="grow">
                <b>{user.display_name}</b>
                <br />
                <small>演示账号</small>
              </div>
              <button className="text" onClick={onLogout}>
                退出
              </button>
            </div>
          </aside>
        ) : null}

        <main id="chat" className={isEmpty ? 'welcome' : ''}>
          {isCompact ? (
            <header className="between">
              <button
                className="icon"
                onClick={() => setDialog({ type: 'history' })}
                aria-label="历史会话"
              >
                <Icon name={isEmpty ? 'clock' : 'back'} size={23} />
              </button>
              <h2>{title}</h2>
              {headerButton}
            </header>
          ) : (
            <header className="between">
              <div className="who">
                <button
                  className="mobile history-toggle icon"
                  onClick={() => setDialog({ type: 'history' })}
                  aria-label="历史会话"
                >
                  <Icon name="clock" size={20} />
                </button>
                {human ? (
                  <div className="initial">{(activeSession?.agent?.display_name || '人')[0]}</div>
                ) : (
                  <div className="avatar">
                    <Art id="bot" size={42} />
                  </div>
                )}
                <div>
                  <h2>{title}</h2>
                  <div className="online">{waiting ? '排队中' : '在线'}</div>
                </div>
              </div>
              {headerButton}
            </header>
          )}

          <div id="feed" ref={feedRef} role="log" aria-label="咨询记录">
            {isEmpty ? (
              <HomeView
                compact={isCompact}
                orders={orders}
                onSend={sendMessage}
                onOpenDialog={setDialog}
              />
            ) : (
              <>
                <div className="time">
                  {friendlyMessageTime(messages[0]?.created_at || activeSession?.created_at)}
                </div>
                {messages.map(renderMessage)}
                {aiThinking && !streamingText ? (
                  <div className="reply">
                    <div className="avatar">
                      <Art id="bot" size={34} />
                    </div>
                    <div>
                      <div className="by">小禾 · 智能客服</div>
                      <div className="bubble streaming">正在思考</div>
                    </div>
                  </div>
                ) : null}
                {streamingText ? (
                  <div className="reply">
                    <div className="avatar">
                      <Art id="bot" size={34} />
                    </div>
                    <div>
                      <div className="by">小禾 · 智能客服</div>
                      <div className="bubble streaming">{streamingText}</div>
                    </div>
                  </div>
                ) : null}
                {waiting ? (
                  <div className="card queue">
                    <div className="tile">
                      <Icon name="head" size={30} />
                    </div>
                    <h2>正在为你接入人工客服</h2>
                    <b className="accent">前面还有 {queuePosition ?? 0} 人</b>
                    <p>你可以继续留言，客服接入后会看到之前的对话和订单。</p>
                    <div className="actions">
                      <button className="btn" onClick={cancelHandoff}>
                        取消排队
                      </button>
                    </div>
                  </div>
                ) : null}
              </>
            )}
          </div>

          <footer>
            <div className="quick">
              {quickItems.map((item) => (
                <button key={item.label} className="pill" onClick={item.onClick}>
                  <Icon name={item.icon} size={16} />
                  {item.label}
                </button>
              ))}
            </div>
            <form className="entry" onSubmit={onSubmit}>
              <button
                type="button"
                className="icon"
                aria-label="更多服务"
                onClick={() => setDialog({ type: 'more_services' })}
              >
                <Icon name="plus" size={23} />
              </button>
              <input
                ref={inputRef}
                aria-label="消息"
                maxLength={500}
                autoComplete="off"
                placeholder={placeholder}
                value={input}
                onChange={(e) => setInput(e.target.value)}
              />
              <button
                type="button"
                className="icon"
                aria-label="表情"
                onClick={() => setDialog({ type: 'emoji' })}
              >
                <Icon name="smile" size={22} />
              </button>
              <button className="icon send" aria-label="发送" type="submit">
                <Icon name="up" size={23} />
              </button>
            </form>
          </footer>
        </main>

        {!isCompact ? (
          <aside id="right">
            <div className="between">
              <h2>最近订单</h2>
              <button className="text" onClick={() => setDialog({ type: 'orders' })}>
                查看全部 <Icon name="next" size={14} />
              </button>
            </div>
            {orders.slice(0, 2).map((order) => (
              <div className="side-order" key={order.id}>
                <div className="between">
                  <small>订单尾号 {order.order_no_tail}</small>
                  <b className="accent">{order.status_label}</b>
                </div>
                {order.item ? (
                  <Goods
                    imageKey={order.item.image_key}
                    name={order.item.product_name}
                    sub={`${order.item.sku_title} × ${order.item.quantity}`}
                    size={56}
                  />
                ) : null}
                <div className="actions">
                  {orderActions(order).map((action) => (
                    <button
                      key={action.label}
                      className={action.style || 'btn'}
                      onClick={() => handleOrderAction(action, order)}
                    >
                      {action.label}
                    </button>
                  ))}
                </div>
              </div>
            ))}
            <h2 style={{ margin: '21px 0 8px' }}>自助服务</h2>
            <button
              className="link"
              onClick={() => {
                refreshCoupons()
                setDialog({ type: 'my_coupons' })
              }}
            >
              <span className="tile">
                <Icon name="coupon" size={20} />
              </span>
              <span className="grow">我的优惠券</span>
              <Icon name="next" size={16} />
            </button>
            <button className="link" onClick={() => sendMessage('查看售后进度')}>
              <span className="tile">
                <Icon name="swap" size={20} />
              </span>
              <span className="grow">售后进度</span>
              <Icon name="next" size={16} />
            </button>
            <button className="link" onClick={() => sendMessage('胸背带尺码怎么选？')}>
              <span className="tile">
                <Icon name="bag" size={20} />
              </span>
              <span className="grow">商品咨询</span>
              <Icon name="next" size={16} />
            </button>
            <button className="link" onClick={() => sendMessage('我的猫粮到哪儿了？')}>
              <span className="tile">
                <Icon name="truck" size={20} />
              </span>
              <span className="grow">物流查询</span>
              <Icon name="next" size={16} />
            </button>
          </aside>
        ) : null}
      </div>

      {dialog ? (
        <Dialogs
          dialog={dialog}
          onClose={() => setDialog(null)}
          openDialog={setDialog}
          orders={orders}
          coupons={coupons}
          sessions={sessions}
          activeSessionId={activeId}
          onOrderAction={handleOrderAction}
          onSend={sendMessage}
          onSwitchSession={(id) => selectSession(id)}
          onNewSession={createSession}
          onModifyAftersale={modifyAftersale}
          onInsertEmoji={insertEmoji}
          onClaimCouponById={claimCouponById}
        />
      ) : null}

      {toast ? <div className="toast">{toast}</div> : null}
    </>
  )
}
