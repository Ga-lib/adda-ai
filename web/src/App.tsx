import { useEffect, useState } from 'react'
import { type Demo, getDemo, listConversations, NeedsLogin } from './api'
import { Chat } from './Chat'
import { DemoDoor, Login } from './Login'
import { Awning } from './Stall'

type Status = 'checking' | 'login' | 'chat' | 'offline'

export function App() {
  const [status, setStatus] = useState<Status>('checking')
  const [demo, setDemo] = useState<Demo | null>(null)

  function check() {
    setStatus('checking')
    getDemo()
      .then(setDemo)
      .then(listConversations)
      .then(() => setStatus('chat'))
      .catch((error) => setStatus(error instanceof NeedsLogin ? 'login' : 'offline'))
  }
  useEffect(check, [])

  return (
    <>
      <Awning />
      {status === 'login' &&
        (demo ? (
          <DemoDoor demo={demo} onDone={() => setStatus('chat')} />
        ) : (
          <Login onDone={() => setStatus('chat')} />
        ))}
      {status === 'chat' && <Chat demo={demo} onLoggedOut={() => setStatus('login')} />}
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
