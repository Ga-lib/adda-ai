import { type ComponentProps, isValidElement, type ReactNode, useEffect, useRef, useState } from 'react'

const LONGEST_RUN = 10 // seconds, after Python has started
const LONGEST_START = 90

/** A block of code in a reply. Python can be run. */
export function Code({ children }: ComponentProps<'pre'>) {
  const code = isValidElement<{ className?: string; children?: ReactNode }>(children)
    ? children.props
    : {}
  return (
    <>
      <pre tabIndex={0}>{children}</pre>
      {/\blanguage-(python|py)\b/.test(code.className ?? '') && (
        <Runner code={String(code.children ?? '')} />
      )}
    </>
  )
}

type Step = 'ready' | 'starting' | 'running'

function Runner({ code }: { code: string }) {
  const [step, setStep] = useState<Step>('ready')
  const [output, setOutput] = useState('')
  const [note, setNote] = useState('')
  const worker = useRef<Worker | null>(null)
  const timer = useRef(0)

  function stop(why = '') {
    worker.current?.terminate()
    worker.current = null
    clearTimeout(timer.current)
    setStep('ready')
    setNote(why)
  }

  useEffect(
    () => () => {
      worker.current?.terminate()
      clearTimeout(timer.current)
    },
    [],
  )

  function run() {
    const failed = 'Python could not start. Check your connection and try again.'
    setOutput('')
    setNote('')
    setStep('starting')
    const mine = new Worker('/python-worker.js', { type: 'module' })
    worker.current = mine
    timer.current = window.setTimeout(() => stop(failed), LONGEST_START * 1000)
    mine.onerror = () => stop(failed)
    mine.onmessage = ({ data }) => {
      if (worker.current !== mine) return
      if (data.output) setOutput((old) => old + data.output)
      if (data.failed) stop(failed)
      if (data.done) stop('Finished.')
      if (data.ready) {
        setStep('running')
        clearTimeout(timer.current)
        timer.current = window.setTimeout(
          () => stop(`Stopped after ${LONGEST_RUN} seconds.`),
          LONGEST_RUN * 1000,
        )
      }
    }
    mine.postMessage(code)
  }

  return (
    <div className="runner">
      <button onClick={() => (step === 'ready' ? run() : stop('Stopped.'))}>
        {step === 'ready' ? 'Run' : 'Stop program'}
      </button>
      <span role="status">
        {step === 'starting' ? 'Starting Python' : step === 'running' ? 'Running' : note}
      </span>
      {output && (
        <pre className="output" tabIndex={0} role="region" aria-label="Output">
          {output}
        </pre>
      )}
    </div>
  )
}
