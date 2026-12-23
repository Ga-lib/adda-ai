import { type Memory as Fact, removeMemory } from './api'

type Props = { facts: Fact[]; onChange: () => void; onFail: (error: unknown) => void }

export function Memory({ facts, onChange, onFail }: Props) {
  async function remove(fact: Fact) {
    if (!confirm(`Forget “${fact.text}”?`)) return
    try {
      await removeMemory(fact.id)
      onChange()
    } catch (error) {
      onFail(error)
    }
  }

  return (
    <details className="files memory">
      <summary>Memory ({facts.length})</summary>
      {facts.length === 0 ? (
        <p>Ask Adda to remember something, and it shows here.</p>
      ) : (
        <ul>
          {facts.map((fact) => (
            <li key={fact.id}>
              <span>{fact.text}</span>
              <button aria-label={`Forget ${fact.text}`} onClick={() => remove(fact)}>
                Forget
              </button>
            </li>
          ))}
        </ul>
      )}
    </details>
  )
}
