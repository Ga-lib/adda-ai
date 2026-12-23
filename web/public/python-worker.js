// Runs one Python program, away from the page. The server's rules for this file stop it
// from reaching other sites; the page stops it when it takes too long.
import { loadPyodide } from '/pyodide/pyodide.mjs'

const LONGEST_OUTPUT = 20_000
const send = self.postMessage.bind(self)
let room = LONGEST_OUTPUT

function say(text) {
  if (room <= 0) return
  send({ output: text.slice(0, room) })
  room -= text.length
  if (room <= 0) send({ output: '\n(The rest of the output is left out.)' })
}

self.onmessage = async ({ data: code }) => {
  try {
    const python = await loadPyodide({
      indexURL: '/pyodide/',
      // All a program can see of the browser.
      jsglobals: { Object, Promise, setTimeout, clearTimeout, setInterval, clearInterval },
      stdout: (line) => say(`${line}\n`),
      stderr: (line) => say(`${line}\n`),
    })
    for (const name of ['fetch', 'XMLHttpRequest', 'WebSocket', 'EventSource', 'WebTransport',
      'importScripts', 'Worker', 'indexedDB', 'caches', 'BroadcastChannel']) {
      Object.defineProperty(self, name, { value: undefined })
    }
    send({ ready: true })
    try {
      const result = await python.runPythonAsync(code)
      if (result !== undefined) say(`${result}\n`)
    } catch (error) {
      // Only the part of the report that is about the program.
      const report = String(error.message)
      const start = report.indexOf('  File "<exec>"')
      say(start < 0 ? report : report.slice(start))
    }
    send({ done: true })
  } catch {
    send({ failed: true })
  }
}
