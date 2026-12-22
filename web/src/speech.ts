// Reading replies aloud with the voices of the device or browser.

export const canSpeak = 'speechSynthesis' in window
if (canSpeak) speechSynthesis.getVoices() // starts loading the list

const NO_VOICE =
  'This device has no Bangla voice. On a phone, add one in the text-to-speech settings. On a PC, try Microsoft Edge.'
const isBangla = (text: string) => /[\u0980-\u09ff]/.test(text)

let turn = 0
let queue: SpeechSynthesisUtterance[] = [] // kept here, or Chrome may drop them midway

/** A reply without the marks that only make sense on screen. */
function sentences(markdown: string): string[] {
  return markdown
    .replace(/```[\s\S]*?(```|$)/g, '\n')
    .replace(/!\[[^\]]*\]\([^)]*\)/g, '')
    .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/\[[\d০-৯,\s]+\]/g, '')
    .replace(/^[\s|:-]+$/gm, '')
    .replace(/^\s*(#+|>|[-*+])\s+/gm, '')
    .replace(/[ \t]*\|[ \t]*/g, ', ')
    .replace(/[*_`~]/g, '')
    .split(/(?<=[।?!])\s+|(?<=\D\.)\s+|\n+/)
    .map((part) => part.replace(/^[\s,]+|[\s,]+$/g, ''))
    .filter((part) => /[\p{L}\p{N}]/u.test(part))
}

function voiceFor(language: string) {
  const voices = speechSynthesis
    .getVoices()
    .filter((voice) => voice.lang.toLowerCase().startsWith(language))
  // A voice on the device keeps the text there.
  return voices.find((voice) => voice.localService) ?? voices[0]
}

export function quiet() {
  turn++
  queue = []
  if (canSpeak) speechSynthesis.cancel()
}

/** iPhones only speak later if something was spoken during a tap. */
export function allowSpeaking() {
  if (canSpeak) speechSynthesis.speak(new SpeechSynthesisUtterance(''))
}

/** Starts reading. Returns what is wrong, or null. */
export function read(markdown: string, onEnd: () => void): string | null {
  quiet()
  const parts = sentences(markdown)
  if (!parts.length) return 'There is nothing to read aloud in this reply.'
  const loaded = speechSynthesis.getVoices().length > 0
  if (loaded && parts.some(isBangla) && !voiceFor('bn')) return NO_VOICE
  const mine = turn
  const finish = () => {
    if (mine === turn) onEnd()
  }
  queue = parts.map((part) => {
    const utterance = new SpeechSynthesisUtterance(part)
    const language = isBangla(part) ? 'bn' : 'en'
    const voice = voiceFor(language)
    if (voice) utterance.voice = voice
    utterance.lang = voice?.lang ?? (language === 'bn' ? 'bn-BD' : 'en-US')
    utterance.onerror = finish
    return utterance
  })
  queue[queue.length - 1].onend = finish
  queue.forEach((utterance) => speechSynthesis.speak(utterance))
  return null
}
