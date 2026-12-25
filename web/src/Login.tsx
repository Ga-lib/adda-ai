import { type FormEvent, useState } from 'react'
import { type Demo, enterDemo, login } from './api'
import { TeaGlass } from './Stall'

export function Login({ onDone }: { onDone: () => void }) {
  const [code, setCode] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const problem = await login(code)
      if (problem) setError(problem)
      else onDone()
    } catch {
      setError('Adda can’t be reached. Check your connection and try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="door">
      <TeaGlass />
      <h1 lang="bn">আড্ডায় স্বাগতম</h1>
      <p>Enter the access code to open your chats.</p>
      <form onSubmit={submit}>
        <label htmlFor="code">Access code</label>
        <input
          id="code"
          type="password"
          autoComplete="current-password"
          autoCapitalize="none"
          required
          autoFocus
          value={code}
          onChange={(event) => setCode(event.target.value)}
          aria-invalid={Boolean(error)}
          aria-describedby="code-help"
        />
        <p id="code-help" className={error ? 'problem' : 'hint'} role={error ? 'alert' : undefined}>
          {error || 'You set this code, or the server showed it when it started.'}
        </p>
        <button className="primary" disabled={busy}>
          Open Adda
        </button>
      </form>
    </main>
  )
}

export function DemoDoor({ demo, onDone }: { demo: Demo; onDone: () => void }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function enter() {
    setBusy(true)
    setError('')
    try {
      const problem = await enterDemo()
      if (problem) setError(problem)
      else onDone()
    } catch {
      setError('Adda can’t be reached. Check your connection and try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="door">
      <TeaGlass />
      <h1 lang="bn">আড্ডায় স্বাগতম</h1>
      <p>
        Adda is a personal assistant for Bangla and English. In this demo you can send{' '}
        {demo.messages} messages and ask about two sample files.
      </p>
      <p>
        Please write nothing private: messages and recordings go to the model provider, Groq. This
        server deletes your chats when you leave, or after about {demo.minutes} minutes.
      </p>
      <button className="primary" disabled={busy} onClick={enter}>
        Try Adda
      </button>
      {error && (
        <p className="problem" role="alert">
          {error}
        </p>
      )}
      <p>
        <a href="https://github.com/Ga-lib/adda-ai">Run your own copy</a> to add your own files.
      </p>
    </main>
  )
}
