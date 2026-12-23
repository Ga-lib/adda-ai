import { cpSync, readdirSync } from 'node:fs'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Python for the browser is served by Adda itself, not by another site.
const PYTHON = /^(pyodide\.mjs|pyodide\.asm\.(mjs|wasm)|python_stdlib\.zip|pyodide-lock\.json)$/

export default defineConfig({
  plugins: [
    react(),
    {
      name: 'copy-python',
      apply: 'build',
      writeBundle() {
        for (const file of readdirSync('node_modules/pyodide')) {
          if (PYTHON.test(file)) cpSync(`node_modules/pyodide/${file}`, `dist/pyodide/${file}`)
        }
      },
    },
  ],
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
})
