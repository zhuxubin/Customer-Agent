import { FormEvent, useState } from 'react'
import { api, setAuth } from '../api'
import { Art } from '../art'
import { User } from '../types'

export function LoginPage({ onLogin }: { onLogin: (user: User) => void }) {
  const [username, setUsername] = useState('lin')
  const [password, setPassword] = useState('demo1234')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!username.trim() || !password) {
      setError('请输入用户名和密码')
      return
    }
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
    <div className="login-page">
      <div className="login-card">
        <div className="brand">
          <Art id="bot" size={52} />
          小禾宠物店
        </div>
        <p className="sub">智能客服 · 登录后开始咨询</p>
        <form onSubmit={submit}>
          <label>
            账号
            <input
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="请输入账号"
              autoComplete="username"
            />
          </label>
          <label>
            密码
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="请输入密码"
              autoComplete="current-password"
            />
          </label>
          {error ? <div className="login-error">{error}</div> : null}
          <button className="primary" type="submit" disabled={loading}>
            {loading ? '登录中…' : '登录'}
          </button>
        </form>
        <div className="login-hint">
          演示账号：客户 <b>lin</b> / <b>demo1234</b>
          <br />
          坐席请前往坐席工作台（端口 5174 / 8081）
        </div>
      </div>
    </div>
  )
}
