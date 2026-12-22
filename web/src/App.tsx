import { useEffect, useState } from 'react'
import { listConversations, NeedsLogin } from './api'
import { Chat } from './Chat'
import { Login } from './Login'
import { Awning } from './Stall'

type Status = 'checking' | 'login' | 'chat' | 'offline'

export function App() {
  const [status, setStatus] = useState<Status>('checking')

  function check() {
    setStatus('checking')
    listConversations()
      .then(() => setStatus('chat'))
      .catch((error) => setStatus(error instanceof NeedsLogin ? 'login' : 'offline'))
  }
  useEffect(check, [])

  return (
    <>
      <Awning />
      {status === 'login' && <Login onDone={() => setStatus('chat')} />}
      {status === 'chat' && <Chat onLoggedOut={() => setStatus('login')} />}
      {status === 'offline' && (
        <main className="door">
          <h1>Adda can’t be reached</h1>
          <p>Check that the server is running and you are online.</p>
          <button className="primary" onClick={check}>
            Try again
          </button>
        </main>
      )}
    </>
  )
}
