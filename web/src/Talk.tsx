import { useEffect, useRef, useState } from 'react'
import { writeDown } from './api'
import { TeaGlass } from './Stall'

const LONGEST = 120 // seconds
const KINDS = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus']

type Props = {
  disabled: boolean
  onStart: () => void
  onText: (text: string) => void
  onProblem: (problem: string) => void
  onFail: (error: unknown) => void
}

function microphoneProblem(error: unknown): string {
  const name = error instanceof DOMException ? error.name : ''
  if (name === 'NotAllowedError')
    return 'Allow the microphone for this page in your browser, then try again.'
  if (name === 'NotFoundError') return 'No microphone was found.'
  return 'The microphone could not be started. Close other apps that use it and try again.'
}

export function Talk({ disabled, onStart, onText, onProblem, onFail }: Props) {
  const [step, setStep] = useState<'ready' | 'starting' | 'listening' | 'writing'>('ready')
  const [seconds, setSeconds] = useState(0)
  const recorder = useRef<MediaRecorder | null>(null)
  const kept = useRef(true)
  const here = useRef(true)

  useEffect(() => {
    here.current = true
    return () => {
      here.current = false
      finish(false)
    }
  }, [])

  useEffect(() => {
    if (step !== 'listening') return
    const timer = setInterval(() => setSeconds((old) => old + 1), 1000)
    return () => clearInterval(timer)
  }, [step])

  useEffect(() => {
    if (seconds >= LONGEST) finish(true)
  }, [seconds])

  function finish(keep: boolean) {
    kept.current = keep
    if (recorder.current?.state === 'recording') recorder.current.stop()
  }

  async function start() {
    onStart()
    if (!navigator.mediaDevices || !('MediaRecorder' in window)) {
      onProblem('This browser only allows the microphone on a secure (https) address.')
      return
    }
    setStep('starting')
    let stream: MediaStream | undefined
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const release = () => stream?.getTracks().forEach((track) => track.stop())
      if (!here.current) return release()
      const pieces: Blob[] = []
      const mimeType = KINDS.find((kind) => MediaRecorder.isTypeSupported(kind))
      const recording = new MediaRecorder(stream, { mimeType, audioBitsPerSecond: 48000 })
      recording.ondataavailable = (event) => pieces.push(event.data)
      recording.onstop = () => {
        release()
        if (!here.current) return
        if (kept.current) write(new Blob(pieces, { type: recording.mimeType }))
        else setStep('ready')
      }
      kept.current = true
      recorder.current = recording
      recording.start()
      setSeconds(0)
      setStep('listening')
    } catch (error) {
      stream?.getTracks().forEach((track) => track.stop())
      if (!here.current) return
      setStep('ready')
      onProblem(microphoneProblem(error))
    }
  }

  async function write(audio: Blob) {
    setStep('writing')
    try {
      const { text, problem } = await writeDown(audio)
      if (!here.current) return
      if (text) onText(text)
      else onProblem(problem!)
    } catch (error) {
      if (here.current) onFail(error)
    } finally {
      if (here.current) setStep('ready')
    }
  }

  const listening = step === 'listening'
  return (
    <>
      <button
        type="button"
        className={listening ? 'talk-button on' : 'talk-button'}
        aria-label={listening ? 'Finish talking' : 'Talk'}
        disabled={!listening && (disabled || step !== 'ready')}
        onClick={() => (listening ? finish(true) : start())}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          {listening ? (
            <path d="M5 12.5l4.5 4.5L19 7.5" />
          ) : (
            <path d="M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21" />
          )}
        </svg>
      </button>
      {(listening || step === 'writing') && (
        <div className="hearing">
          <TeaGlass steaming />
          <span role="status">{listening ? 'Listening' : 'Writing down what you said'}</span>
          {listening && (
            <>
              <span aria-hidden="true">
                {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, '0')}
              </span>
              <button type="button" onClick={() => finish(false)}>
                Cancel
              </button>
            </>
          )}
        </div>
      )}
    </>
  )
}
