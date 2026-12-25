import { type ChangeEvent, useRef, useState } from 'react'
import { addFile, removeFile, type Source, type UserFile } from './api'

type Props = {
  files: UserFile[]
  fixed: boolean
  onChange: () => void
  onFail: (error: unknown) => void
}

export function Files({ files, fixed, onChange, onFail }: Props) {
  const picker = useRef<HTMLInputElement>(null)
  const [adding, setAdding] = useState(false)
  const [problem, setProblem] = useState('')

  async function add(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]
    event.target.value = '' // so the same file can be chosen again
    if (!file) return
    setAdding(true)
    setProblem('')
    try {
      const wrong = await addFile(file)
      if (wrong) setProblem(wrong)
      else onChange()
    } catch (error) {
      setProblem('The file was not added. Check your connection.')
      onFail(error)
    } finally {
      setAdding(false)
    }
  }

  async function remove(file: UserFile) {
    if (!confirm(`Remove ${file.name}? Its citations in old chats go too.`)) return
    try {
      await removeFile(file.id)
      onChange()
    } catch (error) {
      onFail(error)
    }
  }

  return (
    <section className="files" aria-labelledby="files-title">
      <h2 id="files-title">Your files</h2>
      <ul>
        {files.map((file) => (
          <li key={file.id}>
            <span title={file.name}>{file.name}</span>
            <button aria-label={`Remove ${file.name}`} onClick={() => remove(file)}>
              Remove
            </button>
          </li>
        ))}
      </ul>
      {!fixed && (
        <>
          <input
            ref={picker}
            type="file"
            accept=".pdf,.txt,.md"
            hidden
            data-testid="file"
            onChange={add}
          />
          <button className="add" disabled={adding} onClick={() => picker.current?.click()}>
            {adding ? 'Reading the file' : 'Add a PDF or text file'}
          </button>
        </>
      )}
      {problem && <p role="alert">{problem}</p>}
    </section>
  )
}

export function Sources({ sources }: { sources: Source[] }) {
  return (
    <ul className="sources" aria-label="Sources">
      {sources.map(({ number, name, page, text }) => (
        <li key={number}>
          <details>
            <summary>
              [{number}] {name}
              {page && `, page ${page}`}
            </summary>
            <blockquote>{text}</blockquote>
          </details>
        </li>
      ))}
    </ul>
  )
}
