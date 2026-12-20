import { FormEvent, useEffect, useRef, useState } from 'react'
import { api, clearAuth, getStoredUser, getToken, setAuth, wsUrl } from './api'

interface User {
  id: number
  username: string
  display_name: string
  role: string
  agent_status?: 'online' | 'busy' | 'offline'
  max_concurrent?: number
}

interface QueueItem {
  session_id: number
  title: string
  customer_name: string
  ahead_count: number
  waiting_seconds: number
  handoff_summary: string
  last_message_preview: string
  enqueued_at: string
}

interface SessionItem {
  id: number
  title: string
  mode: string
  agent: { id: number; display_name: string } | null
  handoff_summary?: string | null
  queue_position?: number | null
  last_message_at?: string | null
}

interface Block {
  type: string
  text?: string
  card?: any
  items?: string[]
}

interface MessageItem {
  id: number
  session_id: number
  sender_type: 'customer' | 'ai' | 'agent' | 'system'
  sender_id: number | null
  sender_name: string | null
  blocks: Block[]
  created_at: string
}

interface OrderItem {
  id: number
  order_no_tail: string
  status_label: string
  paid_amount: number
  item: { product_name: string; sku_title: string; quantity: number } | null
  aftersale: { ticket_no: string; status_label: string } | null
}

interface AftersaleItem {
  ticket_no: string
  type_label: string
  status_label: string
  product_name: string
  reason: string
  target_title?: string | null
}

interface SessionDetail {
  session: SessionItem
  customer: { id: number; display_name: string } | null
  messages: MessageItem[]
  orders: OrderItem[]
  aftersales: AftersaleItem[]
}

interface MySessionEntry {
  session: SessionItem
  customer_name: string
  last_message_preview: string
}

const QUICK_REPLIES = [
  '你好，我是人工客服小林，很高兴为你服务。',
  '收到，我马上帮你核实一下订单情况。',
  '我已经联系配送员确认，有消息会第一时间在这里回复你。',
  '还有其他可以帮你的吗？',
]

function messageText(m: MessageItem): string {
  return m.blocks
    .filter((b) => b.type === 'text')
    .map((b) => b.text || '')
    .join('\n')
}

function cardSummary(card: any): string {
  if (!card) return ''
  switch (card.type) {
    case 'product':
      return `商品卡片：${card.product?.name || ''}（¥${card.price ?? ''}）`
    case 'orders':
      return `订单卡片：${(card.orders || []).map((o: any) => `尾号${o.order_no_tail} ${o.status_label}`).join('；')}`
    case 'logistics':
      return `物流卡片：尾号${card.order_no_tail}，预计 ${card.eta_text || ''}`
    case 'aftersale_confirm':
      return `换货确认卡片：${card.original_title} → ${card.target_title}，原因：${card.reason}`
    case 'aftersale_progress':
      return `售后进度卡片：${card.ticket_no}（${card.tag}）`
    case 'coupon':
      return `优惠券卡片：${(card.coupons || []).map((c: any) => c.title).join('、')}`
    case 'size_table':
      return `尺码表卡片：${card.title}`
    default:
      return `卡片：${card.type}`
  }
}

function pad(n: number) {
  return String(n).padStart(2, '0')
}

function timeLabel(iso: string): string {
  const d = new Date(iso)
  return `${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function statusLabel(status: string): string {
  return status === 'online' ? '在线' : status === 'busy' ? '忙碌' : '离线'
}

export default function App() {
  const [user, setUser] = useState<User | null>(() => getStoredUser<User>())
  const token = getToken()
  if (!token || !user) {
    return <LoginView onLogin={(u) => setUser(u)} />
  }
  if (user.role !== 'agent') {
    return (
      <div className="wb-login-page">
        <div className="wb-login-card">
          <h1>这是坐席工作台</h1>
          <p className="wb-muted">客户账号请前往客户咨询端。</p>
          <button
            className="wb-primary"
            onClick={() => {
              clearAuth()
              setUser(null)
            }}
          >
            退出并切换账号
          </button>
        </div>
      </div>
    )
  }
  return (
    <Workbench
      user={user}
      setUser={setUser}
      onLogout={() => {
        clearAuth()
        setUser(null)
      }}
    />
  )
}

function LoginView({ onLogin }: { onLogin: (user: User) => void }) {
  const [username, setUsername] = useState('xiaolin')
  const [password, setPassword] = useState('demo1234')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setLoading(true)
    setError('')
    try {
      const res = await api<{ token: string; user: User }>('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({ username: username.trim(), password }),
      })
      setAuth(res.token, res.user)
      onLogin(res.user)
    } catch (err) {
      setError((err as Error).message || '登录失败')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="wb-login-page">
      <div className="wb-login-card">
        <div className="wb-logo">小禾宠物店</div>
        <p className="wb-sub">坐席工作台 · 人工客服登录</p>
        <form onSubmit={submit}>
          <label>
            账号
            <input value={username} onChange={(e) => setUsername(e.target.value)} />
          </label>
          <label>
            密码
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
          {error ? <div className="wb-error">{error}</div> : null}
          <button className="wb-primary wb-full" type="submit" disabled={loading}>
            {loading ? '登录中…' : '登录'}
          </button>
        </form>
        <div className="wb-hint">
          演示坐席：<b>xiaolin</b> / <b>xiaozhou</b> / <b>xiaochen</b>，密码 <b>demo1234</b>
        </div>
      </div>
    </div>
  )
}

function Workbench({
  user,
  setUser,
  onLogout,
}: {
  user: User
  setUser: (u: User) => void
  onLogout: () => void
}) {
  const [queue, setQueue] = useState<QueueItem[]>([])
  const [mySessions, setMySessions] = useState<MySessionEntry[]>([])
  const [maxConcurrent, setMaxConcurrent] = useState(user.max_concurrent || 2)
  const [detail, setDetail] = useState<SessionDetail | null>(null)
  const [input, setInput] = useState('')
  const [toast, setToast] = useState('')
  const [nowTick, setNowTick] = useState(Date.now())
  const wsRef = useRef<WebSocket | null>(null)
  const currentSessionIdRef = useRef<number | null>(null)
  const feedRef = useRef<HTMLDivElement>(null)
  const toastTimer = useRef<number | undefined>(undefined)

  const showToast = (text: string) => {
    setToast(text)
    window.clearTimeout(toastTimer.current)
    toastTimer.current = window.setTimeout(() => setToast(''), 2400)
  }

  useEffect(() => {
    const timer = window.setInterval(() => setNowTick(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [])

  const refreshQueue = () => {
    api<{ queue: QueueItem[] }>('/api/agent/queue')
      .then((res) => setQueue(res.queue))
      .catch(() => undefined)
  }

  const refreshMySessions = () => {
    api<{ sessions: MySessionEntry[]; max_concurrent: number }>('/api/agent/sessions')
      .then((res) => {
        setMySessions(res.sessions)
        setMaxConcurrent(res.max_concurrent)
      })
      .catch(() => undefined)
  }

  const loadDetail = async (sessionId: number) => {
    try {
      const res = await api<SessionDetail>(`/api/agent/sessions/${sessionId}`)
      setDetail(res)
      currentSessionIdRef.current = sessionId
    } catch (err) {
      showToast((err as Error).message)
    }
  }

  const refreshDetailMessages = async (sessionId: number) => {
    try {
      const res = await api<SessionDetail>(`/api/agent/sessions/${sessionId}`)
      if (currentSessionIdRef.current === sessionId) setDetail(res)
    } catch {
      // 会话可能已被结束
    }
  }

  useEffect(() => {
    refreshQueue()
    refreshMySessions()
    const timer = window.setInterval(() => {
      refreshQueue()
    }, 4000)
    return () => window.clearInterval(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    let closed = false
    let timer: number | undefined
    const connect = () => {
      const ws = new WebSocket(wsUrl(getToken()))
      wsRef.current = ws
      ws.onmessage = (event) => {
        let ev: any
        try {
          ev = JSON.parse(event.data)
        } catch {
          return
        }
        const d = ev.data || {}
        if (ev.type === 'agent.queue.updated') {
          setQueue(d.queue || [])
        } else if (ev.type === 'message.created') {
          const msg = d as MessageItem
          if (msg.session_id === currentSessionIdRef.current) {
            setDetail((prev) => {
              if (!prev) return prev
              if (prev.messages.some((m) => m.id === msg.id)) return prev
              return { ...prev, messages: [...prev.messages, msg] }
            })
          }
          refreshMySessions()
        } else if (ev.type === 'session.updated') {
          if (d.id === currentSessionIdRef.current) {
            refreshDetailMessages(d.id)
          }
          refreshMySessions()
        } else if (ev.type === 'toast') {
          showToast(d.text)
        } else if (ev.type === 'error') {
          showToast(d.message || '操作失败')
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
    const el = feedRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [detail?.messages.length])

  const setStatus = async (status: 'online' | 'busy' | 'offline') => {
    try {
      const res = await api<{ user: User }>('/api/agent/status', {
        method: 'PATCH',
        body: JSON.stringify({ status }),
      })
      setUser(res.user)
    } catch (err) {
      showToast((err as Error).message)
    }
  }

  const accept = async (sessionId: number) => {
    try {
      const res = await api<SessionDetail>(`/api/agent/sessions/${sessionId}/accept`, {
        method: 'POST',
      })
      setDetail(res)
      currentSessionIdRef.current = sessionId
      refreshQueue()
      refreshMySessions()
      showToast('已接入会话，请查看交接摘要与订单上下文')
    } catch (err) {
      showToast((err as Error).message)
    }
  }

  const endSession = async () => {
    if (!detail) return
    const sessionId = detail.session.id
    try {
      await api(`/api/agent/sessions/${sessionId}/end`, { method: 'POST' })
      currentSessionIdRef.current = null
      setDetail(null)
      refreshMySessions()
      refreshQueue()
    } catch (err) {
      showToast((err as Error).message)
    }
  }

  const send = async (raw?: string) => {
    const text = (raw ?? input).trim()
    if (!text || !detail) return
    try {
      await api(`/api/agent/sessions/${detail.session.id}/messages`, {
        method: 'POST',
        body: JSON.stringify({ text }),
      })
      if (raw === undefined) setInput('')
    } catch (err) {
      showToast((err as Error).message)
    }
  }

  const currentStatus = user.agent_status || 'offline'
  const activeCount = mySessions.length

  return (
    <div className="wb-app">
      <header className="wb-header">
        <div className="wb-brand">
          小禾宠物店 <span>坐席工作台</span>
        </div>
        <div className="wb-header-right">
          <div className="wb-status-group">
            {(['online', 'busy', 'offline'] as const).map((status) => (
              <button
                key={status}
                className={`wb-status-btn ${currentStatus === status ? 'active ' + status : ''}`}
                onClick={() => setStatus(status)}
              >
                {statusLabel(status)}
              </button>
            ))}
          </div>
          <div className="wb-agent">
            <span className="wb-agent-name">{user.display_name}</span>
            <span className="wb-muted">
              会话 {activeCount}/{maxConcurrent}
            </span>
            <button className="wb-text-btn" onClick={onLogout}>
              退出
            </button>
          </div>
        </div>
      </header>

      <div className="wb-body">
        <aside className="wb-left">
          <section>
            <div className="wb-section-title">
              排队队列 <span className="wb-count">{queue.length}</span>
            </div>
            {queue.length === 0 ? <div className="wb-empty">暂无排队客户</div> : null}
            {queue.map((item) => {
              const waited = Math.max(
                0,
                Math.floor((nowTick - new Date(item.enqueued_at).getTime()) / 1000),
              )
              return (
                <div className="wb-queue-card" key={item.session_id}>
                  <div className="wb-between">
                    <b>{item.customer_name}</b>
                    <small className="wb-muted">
                      {item.ahead_count > 0 ? `前面还有 ${item.ahead_count} 人` : '队首'}
                    </small>
                  </div>
                  <div className="wb-queue-title">{item.title}</div>
                  {item.last_message_preview ? (
                    <div className="wb-queue-preview">{item.last_message_preview}</div>
                  ) : null}
                  <div className="wb-queue-foot">
                    <small className="wb-muted">已等待 {waited} 秒</small>
                    <button className="wb-primary wb-sm" onClick={() => accept(item.session_id)}>
                      接入
                    </button>
                  </div>
                </div>
              )
            })}
          </section>

          <section>
            <div className="wb-section-title">
              我的会话 <span className="wb-count">{mySessions.length}</span>
            </div>
            {mySessions.length === 0 ? <div className="wb-empty">暂未接入会话</div> : null}
            {mySessions.map((entry) => (
              <button
                key={entry.session.id}
                className={`wb-session-item ${
                  detail?.session.id === entry.session.id ? 'active' : ''
                }`}
                onClick={() => loadDetail(entry.session.id)}
              >
                <div className="wb-between">
                  <b>{entry.customer_name}</b>
                  <small className="wb-muted">{entry.session.title}</small>
                </div>
                <div className="wb-session-preview">{entry.last_message_preview || '暂无消息'}</div>
              </button>
            ))}
          </section>
        </aside>

        <main className="wb-chat">
          {!detail ? (
            <div className="wb-placeholder">
              <h2>选择或接入一个会话</h2>
              <p className="wb-muted">
                当客户发起转人工后，会话会出现在左侧「排队队列」，点击「接入」开始接待。
              </p>
            </div>
          ) : (
            <>
              <div className="wb-chat-head">
                <div>
                  <h2>
                    {detail.customer?.display_name || '客户'}{' '}
                    <small className="wb-muted">· {detail.session.title}</small>
                  </h2>
                  <div className="wb-chat-sub">人工接待中</div>
                </div>
                <button className="wb-outline" onClick={endSession}>
                  结束会话
                </button>
              </div>
              <div className="wb-feed" ref={feedRef}>
                {detail.messages.map((m) => {
                  if (m.sender_type === 'customer') {
                    return (
                      <div className="wb-msg-row left" key={m.id}>
                        <div className="wb-avatar customer">
                          {(m.sender_name || detail.customer?.display_name || '客')[0]}
                        </div>
                        <div>
                          <div className="wb-msg-meta">
                            {m.sender_name || detail.customer?.display_name || '客户'} ·{' '}
                            {timeLabel(m.created_at)}
                          </div>
                          <div className="wb-bubble left">{messageText(m)}</div>
                        </div>
                      </div>
                    )
                  }
                  if (m.sender_type === 'agent') {
                    return (
                      <div className="wb-msg-row right" key={m.id}>
                        <div>
                          <div className="wb-msg-meta right">
                            {m.sender_name || user.display_name} · {timeLabel(m.created_at)}
                          </div>
                          <div className="wb-bubble right">{messageText(m)}</div>
                        </div>
                      </div>
                    )
                  }
                  if (m.sender_type === 'system') {
                    return (
                      <div className="wb-notice" key={m.id}>
                        {messageText(m)}
                      </div>
                    )
                  }
                  return (
                    <div className="wb-msg-row left" key={m.id}>
                      <div className="wb-avatar ai">禾</div>
                      <div>
                        <div className="wb-msg-meta">小禾 · 智能客服 · {timeLabel(m.created_at)}</div>
                        {m.blocks.map((block, index) => {
                          if (block.type === 'text') {
                            return (
                              <div className="wb-bubble left ai" key={index}>
                                {block.text}
                              </div>
                            )
                          }
                          if (block.type === 'card' && block.card) {
                            return (
                              <div className="wb-card-summary" key={index}>
                                {cardSummary(block.card)}
                              </div>
                            )
                          }
                          return null
                        })}
                      </div>
                    </div>
                  )
                })}
              </div>
              <div className="wb-composer">
                <div className="wb-quick">
                  {QUICK_REPLIES.map((text) => (
                    <button key={text} className="wb-quick-chip" onClick={() => send(text)}>
                      {text}
                    </button>
                  ))}
                </div>
                <form
                  className="wb-entry"
                  onSubmit={(e) => {
                    e.preventDefault()
                    send()
                  }}
                >
                  <input
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    maxLength={500}
                    placeholder="输入回复内容，按 Enter 发送…"
                  />
                  <button className="wb-primary" type="submit">
                    发送
                  </button>
                </form>
              </div>
            </>
          )}
        </main>

        <aside className="wb-right">
          <h3>交接上下文</h3>
          {!detail ? (
            <div className="wb-empty">接入会话后显示客户信息、AI 对话摘要与订单</div>
          ) : (
            <>
              <div className="wb-context-block">
                <div className="wb-context-label">客户</div>
                <div>{detail.customer?.display_name || '客户'}</div>
              </div>
              <div className="wb-context-block">
                <div className="wb-context-label">AI 交接摘要</div>
                <div className="wb-summary">
                  {detail.session.handoff_summary || '暂无摘要'}
                </div>
              </div>
              <div className="wb-context-block">
                <div className="wb-context-label">最近订单</div>
                {detail.orders.length === 0 ? (
                  <div className="wb-muted">暂无订单</div>
                ) : (
                  detail.orders.map((order) => (
                    <div className="wb-context-card" key={order.id}>
                      <div className="wb-between">
                        <b>尾号 {order.order_no_tail}</b>
                        <span className="wb-tag">{order.status_label}</span>
                      </div>
                      {order.item ? (
                        <div className="wb-muted">
                          {order.item.product_name} · {order.item.sku_title} ×{' '}
                          {order.item.quantity}
                        </div>
                      ) : null}
                      <div className="wb-muted">实付 ¥{order.paid_amount}</div>
                      {order.aftersale ? (
                        <div className="wb-muted">
                          售后 {order.aftersale.ticket_no}（{order.aftersale.status_label}）
                        </div>
                      ) : null}
                    </div>
                  ))
                )}
              </div>
              <div className="wb-context-block">
                <div className="wb-context-label">售后记录</div>
                {detail.aftersales.length === 0 ? (
                  <div className="wb-muted">暂无售后申请</div>
                ) : (
                  detail.aftersales.map((af) => (
                    <div className="wb-context-card" key={af.ticket_no}>
                      <div className="wb-between">
                        <b>
                          {af.type_label} {af.ticket_no}
                        </b>
                        <span className="wb-tag">{af.status_label}</span>
                      </div>
                      <div className="wb-muted">
                        {af.product_name} {af.target_title ? `→ ${af.target_title}` : ''} ·{' '}
                        {af.reason}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </>
          )}
        </aside>
      </div>

      {toast ? <div className="wb-toast">{toast}</div> : null}
    </div>
  )
}
