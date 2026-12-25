export type Source = { number: number; name: string; page: number | null; text: string }
export type Message = { role: 'user' | 'assistant'; content: string; sources?: Source[]; remembered?: string }
export type Memory = { id: number; text: string }
export type UserFile = { id: number; name: string; pages: number | null }
export type Conversation = { id: number; title: string }
export type ChatEvent = {
  conversation_id?: number
  delta?: string
  remembered?: string
  sources?: Source[]
  done?: true
  error?: string
}

/** The session is missing or has ended. */
export class NeedsLogin extends Error {}

async function request(path: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(path, init)
  if (response.status === 401) throw new NeedsLogin()
  if (!response.ok) throw new Error(`Request failed (${response.status})`)
  return response
}

function post(body: unknown, signal?: AbortSignal): RequestInit {
  return {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  }
}

/** Returns an error message, or null when the code was right. */
export async function login(code: string): Promise<string | null> {
  const response = await fetch('/api/login', post({ code }))
  if (response.ok) return null
  if (response.status === 401) return 'That code is not right. Check it and try again.'
  if (response.status === 429) return 'Too many wrong codes. Wait five minutes, then try again.'
  return 'Adda has a problem. Try again in a moment.'
}

export type Demo = { messages: number; minutes: number }

/** The limits of the public demo, or null when this is someone's own Adda. */
export const getDemo = async (): Promise<Demo | null> => (await request('/api/demo')).json()

/** Returns an error message, or null when the visit has started. */
export async function enterDemo(): Promise<string | null> {
  const response = await fetch('/api/login', post({}))
  if (response.ok) return null
  const answer = await response.json().catch(() => ({}))
  return answer.detail ?? 'Adda has a problem. Try again in a moment.'
}

export const logout = () => request('/api/logout', { method: 'POST' })

export const listConversations = async (): Promise<Conversation[]> =>
  (await request('/api/conversations')).json()

export const loadMessages = async (id: number): Promise<Message[]> =>
  (await request(`/api/conversations/${id}`)).json()

export const listFiles = async (): Promise<UserFile[]> => (await request('/api/documents')).json()

export const listMemories = async (): Promise<Memory[]> => (await request('/api/memories')).json()

export const removeMemory = (id: number) => request(`/api/memories/${id}`, { method: 'DELETE' })

export const removeFile = (id: number) => request(`/api/documents/${id}`, { method: 'DELETE' })

/** Returns what is wrong with the file, or null when it was added. */
export async function addFile(file: File): Promise<string | null> {
  const body = new FormData()
  body.append('file', file)
  const response = await fetch('/api/documents', { method: 'POST', body })
  if (response.status === 401) throw new NeedsLogin()
  if (response.ok) return null
  if (response.status === 413 || response.status === 422) return (await response.json()).detail
  return 'Adda could not add this file. Try again.'
}

/** Turns a recording into text, or says what is wrong. */
export async function writeDown(audio: Blob): Promise<{ text?: string; problem?: string }> {
  const response = await fetch('/api/speech', {
    method: 'POST',
    headers: { 'Content-Type': audio.type },
    body: audio,
  })
  if (response.status === 401) throw new NeedsLogin()
  const answer = await response.json().catch(() => ({}))
  if (response.ok) return { text: answer.text }
  return { problem: answer.detail ?? 'Adda could not write that down. Try again.' }
}

export async function sendMessage(
  message: string,
  conversationId: number | null,
  useFiles: boolean,
  signal: AbortSignal,
  onEvent: (event: ChatEvent) => void,
): Promise<void> {
  const response = await request(
    '/api/chat',
    post({ message, conversation_id: conversationId, use_files: useFiles }, signal),
  )
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  let ended = false
  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    const parts = (buffer + value).split('\n\n')
    buffer = parts.pop()!
    for (const part of parts) {
      const event: ChatEvent = JSON.parse(part.slice('data: '.length))
      ended ||= Boolean(event.done || event.error)
      onEvent(event)
    }
  }
  if (!ended) throw new Error('The reply was cut off')
}
