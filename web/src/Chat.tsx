import { type KeyboardEvent, useEffect, useLayoutEffect, useRef, useState } from 'react'
import Markdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import {
  type Conversation,
  type Demo,
  listConversations,
  listFiles,
  listMemories,
  loadMessages,
  logout,
  type Memory as Fact,
  type Message,
  NeedsLogin,
  sendMessage,
  type UserFile,
} from './api'
import { Code } from './Code'
import { Files, Sources } from './Files'
import { Memory } from './Memory'
import { allowSpeaking, canSpeak, quiet, read } from './speech'
import { TeaGlass } from './Stall'
import { Talk } from './Talk'

const UNREACHABLE = 'Adda can’t be reached. Check your connection and try again.'
const STARTERS = [
  { text: 'বৃষ্টির দিনে কী রান্না করা যায়?', lang: 'bn' },
  { text: 'Help me plan a quiet weekend', lang: 'en' },
  { text: 'একটা ছোট হাসির গল্প বলো', lang: 'bn' },
]

const DEMO_STARTERS = [
  { text: 'বাসায় অতিথির গাড়ি কতক্ষণ রাখা যায়?', lang: 'bn' },
  { text: 'What is the highest late charge for library books?', lang: 'en' },
  { text: 'একটা ছোট হাসির গল্প বলো', lang: 'bn' },
]

const idFromAddress = () => Number(location.hash.slice(1)) || null

type Props = { demo: Demo | null; onLoggedOut: () => void }

export function Chat({ demo, onLoggedOut }: Props) {
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [currentId, setCurrentId] = useState<number | null>(idFromAddress)
  const [messages, setMessages] = useState<Message[]>([])
  const [draft, setDraft] = useState('')
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const [files, setFiles] = useState<UserFile[]>([])
  const [facts, setFacts] = useState<Fact[]>([])
  const [useFiles, setUseFiles] = useState(() => localStorage.getItem('useFiles') === 'yes')
  const fromFiles = useFiles && files.length > 0
  const [readAloud, setReadAloud] = useState(() => localStorage.getItem('readAloud') === 'yes')
  const [checkWords, setCheckWords] = useState(false)
  const [reading, setReading] = useState<number | null>(null)
  const active = useRef<AbortController | null>(null)
  const page = useRef<HTMLDivElement>(null)
  const atBottom = useRef(true)
  const input = useRef<HTMLTextAreaElement>(null)

  function fail(error: unknown) {
    if (error instanceof NeedsLogin) onLoggedOut()
    else setProblem(UNREACHABLE)
  }

  const refreshList = () => listConversations().then(setConversations).catch(fail)

  const refreshFiles = () => listFiles().then(setFiles).catch(fail)

  const refreshFacts = () => listMemories().then(setFacts).catch(fail)

  function chooseFiles(on: boolean) {
    setUseFiles(on)
    localStorage.setItem('useFiles', on ? 'yes' : 'no')
  }

  function stopReading() {
    quiet()
    setReading(null)
  }

  function startReading(text: string, index: number) {
    const wrong = read(text, () => setReading(null))
    setReading(wrong ? null : index)
    setProblem(wrong ?? '')
  }

  function chooseReading(on: boolean) {
    setReadAloud(on)
    localStorage.setItem('readAloud', on ? 'yes' : 'no')
    if (!on) stopReading()
  }

  // On the window, because opening the menu takes the focus off the page.
  useEffect(() => {
    if (!menuOpen) return
    const close = (event: globalThis.KeyboardEvent) => event.key === 'Escape' && setMenuOpen(false)
    window.addEventListener('keydown', close)
    return () => window.removeEventListener('keydown', close)
  }, [menuOpen])

  /** Shows a chat, or an empty page for null. Leaving a reply midway stops it. */
  async function open(id: number | null) {
    active.current?.abort()
    const controller = new AbortController()
    active.current = controller
    stopReading()
    setBusy(false)
    setMenuOpen(false)
    setProblem('')
    setCurrentId(id)
    setMessages([])
    atBottom.current = true
    if (idFromAddress() !== id) history.pushState(null, '', id ? `#${id}` : location.pathname)
    if (id === null) return
    try {
      const loaded = await loadMessages(id)
      if (active.current === controller) setMessages(loaded)
    } catch (error) {
      if (active.current !== controller) return
      if (error instanceof Error && error.message.includes('404')) open(null)
      else fail(error)
    }
  }

  useEffect(() => {
    refreshList()
    refreshFiles()
    refreshFacts()
    open(idFromAddress())
    const onAddressChange = () => open(idFromAddress())
    addEventListener('popstate', onAddressChange)
    return () => {
      removeEventListener('popstate', onAddressChange)
      active.current?.abort()
      quiet()
    }
  }, [])

  useLayoutEffect(() => {
    if (atBottom.current) page.current?.scrollTo(0, page.current.scrollHeight)
  }, [messages, problem])

  async function send(text: string) {
    text = text.trim()
    if (!text || busy) return
    const controller = new AbortController()
    active.current = controller
    const isCurrent = () => active.current === controller
    let accepted = false
    let answer = ''
    stopReading()
    setCheckWords(false)
    if (readAloud) allowSpeaking()
    atBottom.current = true
    setDraft('')
    setProblem('')
    setBusy(true)
    setMessages((old) => [
      ...old,
      { role: 'user', content: text },
      { role: 'assistant', content: '' },
    ])
    try {
      await sendMessage(text, currentId, fromFiles, controller.signal, (event) => {
        if (!isCurrent()) return
        if (event.conversation_id) {
          accepted = true
          setCurrentId(event.conversation_id)
          history.replaceState(null, '', `#${event.conversation_id}`)
        }
        if (event.delta) {
          answer += event.delta
          setMessages((old) => {
            const last = old[old.length - 1]
            return [...old.slice(0, -1), { ...last, content: last.content + event.delta }]
          })
        }
        if (event.remembered) {
          setMessages((old) => [
            ...old.slice(0, -1),
            { ...old[old.length - 1], remembered: event.remembered },
          ])
          refreshFacts()
        }
        if (event.sources) {
          setMessages((old) => [
            ...old.slice(0, -1),
            { ...old[old.length - 1], sources: event.sources },
          ])
        }
        if (event.error) setProblem(event.error)
        if (event.done && readAloud) startReading(answer, messages.length + 1)
      })
    } catch (error) {
      if (!isCurrent() || controller.signal.aborted) return
      if (!accepted) {
        setMessages((old) => old.slice(0, -2))
        setDraft(text)
      }
      fail(error)
    } finally {
      if (isCurrent()) {
        setBusy(false)
        refreshList()
      }
    }
  }

  function onKeyDown(event: KeyboardEvent) {
    // On touch keyboards Enter makes a new line; the button sends.
    const hasKeyboard = matchMedia('(pointer: fine)').matches
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    if (!hasKeyboard) return
    event.preventDefault()
    send(draft)
  }

  async function leave() {
    try {
      await logout()
      history.replaceState(null, '', location.pathname)
      onLoggedOut()
    } catch (error) {
      fail(error)
    }
  }

  const waiting = busy && messages[messages.length - 1]?.content === ''

  return (
    <div className="stall">
      <nav className={menuOpen ? 'chats open' : 'chats'} aria-label="Chats">
        <p className="name" lang="bn">
          আড্ডা
        </p>
        <button className="new" onClick={() => open(null).then(() => input.current?.focus())}>
          New chat
        </button>
        <ul>
          {conversations.map((chat) => (
            <li key={chat.id}>
              <button
                aria-current={chat.id === currentId ? 'page' : undefined}
                onClick={() => open(chat.id)}
              >
                {chat.title || 'Untitled chat'}
              </button>
            </li>
          ))}
        </ul>
        <Files
          files={files}
          fixed={demo !== null}
          onFail={fail}
          onChange={refreshFiles}
        />
        <Memory facts={facts} onChange={refreshFacts} onFail={fail} />
        <button className="leave" onClick={leave}>
          {demo ? 'Leave and delete' : 'Log out'}
        </button>
      </nav>
      {menuOpen && (
        <button className="shade" aria-label="Close chats" onClick={() => setMenuOpen(false)} />
      )}

      <main inert={menuOpen}>
        <button className="menu" aria-expanded={menuOpen} onClick={() => setMenuOpen(true)}>
          Chats
        </button>
        <div
          className="page"
          ref={page}
          tabIndex={0}
          role="region"
          aria-label="Conversation"
          onScroll={(event) => {
            const { scrollHeight, scrollTop, clientHeight } = event.currentTarget
            atBottom.current = scrollHeight - scrollTop - clientHeight < 60
          }}
        >
          {currentId === null && messages.length === 0 ? (
            <div className="welcome">
              <TeaGlass />
              <h1 lang="bn">কী নিয়ে আড্ডা হবে?</h1>
              <p>Ask anything in Bangla or English.</p>
              <ul>
                {(demo ? DEMO_STARTERS : STARTERS).map(({ text, lang }) => (
                  <li key={text}>
                    <button lang={lang} onClick={() => send(text)}>
                      {text}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <>
              <h1 className="unseen">
                {conversations.find((chat) => chat.id === currentId)?.title || 'Chat'}
              </h1>
              <ol className="talk">
                {messages.map(
                  (message, index) =>
                    message.content && (
                      <li key={index} className={message.role}>
                        <span className="unseen">{message.role === 'user' ? 'You' : 'Adda'}: </span>
                        {message.role === 'user' ? message.content : <Reply text={message.content} />}
                        {message.sources && <Sources sources={message.sources} />}
                        {message.remembered && (
                          <p className="remembered">Remembered: {message.remembered}</p>
                        )}
                        {canSpeak &&
                          message.role === 'assistant' &&
                          !(busy && index === messages.length - 1) && (
                            <button
                              className="listen"
                              onClick={() =>
                                reading === index
                                  ? stopReading()
                                  : startReading(message.content, index)
                              }
                            >
                              {reading === index ? 'Stop reading' : 'Listen'}
                            </button>
                          )}
                      </li>
                    ),
                )}
              </ol>
            </>
          )}
          {waiting && (
            <p className="waiting">
              <TeaGlass steaming /> Adda is thinking
            </p>
          )}
          {problem && (
            <p className="problem" role="alert">
              {problem}
            </p>
          )}
        </div>
        <p className="unseen" role="status">
          {busy ? 'Adda is answering' : ''}
        </p>

        <form
          className="composer"
          onSubmit={(event) => {
            event.preventDefault()
            send(draft)
          }}
        >
          <div className="options">
            {files.length > 0 && (
              <label>
                <input
                  type="checkbox"
                  checked={useFiles}
                  onChange={(event) => chooseFiles(event.target.checked)}
                />
                Answer from my files
              </label>
            )}
            {canSpeak && (
              <label>
                <input
                  type="checkbox"
                  checked={readAloud}
                  onChange={(event) => chooseReading(event.target.checked)}
                />
                Read aloud
              </label>
            )}
          </div>
          <textarea
            ref={input}
            rows={1}
            maxLength={6000}
            aria-label="Your message"
            placeholder="Write or talk"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={onKeyDown}
          />
          <Talk
            disabled={busy}
            onStart={() => {
              stopReading()
              setProblem('')
            }}
            onText={(text) => {
              setCheckWords(/[\u0980-\u09ff]/.test(text))
              setDraft((old) => (old.trim() ? `${old.trim()} ${text}` : text).slice(0, 6000))
              if (matchMedia('(pointer: fine)').matches) input.current?.focus()
            }}
            onProblem={setProblem}
            onFail={fail}
          />
          {busy ? (
            <button type="button" className="primary" onClick={() => active.current?.abort()}>
              Stop
            </button>
          ) : (
            <button className="primary" disabled={!draft.trim()}>
              Send
            </button>
          )}
          {checkWords && (
            <p className="check-words" role="status">
              Bangla speech is experimental. Check the words before you send.
            </p>
          )}
          <p>
            {demo
              ? 'Public demo: messages and recordings go to Groq. Write nothing private.'
              : files.length > 0
              ? 'Messages, recordings and matching parts of your files go to your model provider.'
              : 'Messages and recordings go to your model provider. Your history stays on your server.'}
          </p>
        </form>
      </main>
    </div>
  )
}

// Kept outside Reply: new functions on each render would throw away a program's output.
const ELEMENTS: Components = {
  pre: ({ children }) => <Code>{children}</Code>,
  a: ({ href, children }) => (
    <a href={href} target="_blank" rel="noreferrer">
      {children}
    </a>
  ),
  table: ({ children }) => (
    <div className="table" tabIndex={0} role="region" aria-label="Table">
      <table>{children}</table>
    </div>
  ),
}

function Reply({ text }: { text: string }) {
  return (
    <Markdown
      remarkPlugins={[remarkGfm]}
      // No images: loading one would tell another site about this chat.
      disallowedElements={['img']}
      components={ELEMENTS}
    >
      {text}
    </Markdown>
  )
}
