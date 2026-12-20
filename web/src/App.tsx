import { useState } from 'react'
import { clearAuth, getStoredUser, getToken } from './api'
import { User } from './types'
import { LoginPage } from './pages/LoginPage'
import { ChatPage } from './pages/ChatPage'
import { Art } from './art'

function AgentNotice({ user, onLogout }: { user: User; onLogout: () => void }) {
  const workbenchUrl = `${location.protocol}//${location.hostname}:5174`
  return (
    <div className="login-page">
      <div className="login-card">
        <div className="brand">
          <Art id="bot" size={52} />
          小禾宠物店
        </div>
        <p className="sub">{user.display_name}，这是客户咨询入口</p>
        <p style={{ marginBottom: 16 }}>坐席账号请前往坐席工作台接待客户。</p>
        <a href={workbenchUrl}>
          <button className="primary full">前往坐席工作台</button>
        </a>
        <div className="login-switch">
          <button onClick={onLogout}>退出并切换账号</button>
        </div>
      </div>
    </div>
  )
}

export default function App() {
  const [user, setUser] = useState<User | null>(() => getStoredUser<User>())
  const token = getToken()

  if (!token || !user) {
    return <LoginPage onLogin={(u) => setUser(u)} />
  }
  if (user.role !== 'customer') {
    return (
      <AgentNotice
        user={user}
        onLogout={() => {
          clearAuth()
          setUser(null)
        }}
      />
    )
  }
  return (
    <ChatPage
      user={user}
      onLogout={() => {
        clearAuth()
        setUser(null)
      }}
    />
  )
}
