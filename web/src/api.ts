export type Message = { role: 'user' | 'assistant'; content: string }
export type Conversation = { id: number; title: string }
export type ChatEvent = {
  conversation_id?: number
  delta?: string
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

export const logout = () => request('/api/logout', { method: 'POST' })

export const listConversations = async (): Promise<Conversation[]> =>
  (await request('/api/conversations')).json()

export const loadMessages = async (id: number): Promise<Message[]> =>
  (await request(`/api/conversations/${id}`)).json()

export async function sendMessage(
  message: string,
  conversationId: number | null,
  signal: AbortSignal,
  onEvent: (event: ChatEvent) => void,
): Promise<void> {
  const response = await request(
    '/api/chat',
    post({ message, conversation_id: conversationId }, signal),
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
