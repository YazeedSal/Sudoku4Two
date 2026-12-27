import { createHash } from 'node:crypto'
import { readdirSync, readFileSync } from 'node:fs'
import react from '@vitejs/plugin-react'
import type { Plugin } from 'vite'
import { defineConfig } from 'vitest/config'

/**
 * Writes sw.js beside the build: sw/sw.js with the list of everything built and a version
 * that changes with any of it. Only a build has one, so development never shows old files.
 */
function serviceWorker(): Plugin {
  const here = (path: string) => new URL(path, import.meta.url)
  return {
    name: 'service-worker',
    apply: 'build',
    enforce: 'post',
    generateBundle(_, bundle) {
      const script = readFileSync(here('./sw/sw.js'), 'utf8')
      const hash = createHash('sha256').update(script)
      const files: string[] = []
      for (const [name, output] of Object.entries(bundle).sort()) {
        files.push(`/${name}`)
        hash.update(name).update(output.type === 'chunk' ? output.code : output.source)
      }
      for (const name of readdirSync(here('./public')).sort()) {
        files.push(`/${name}`)
        hash.update(name).update(readFileSync(here(`./public/${name}`)))
      }
      this.emitFile({
        type: 'asset',
        fileName: 'sw.js',
        source:
          `const VERSION = '${hash.digest('hex').slice(0, 16)}'\n` +
          `const FILES = ${JSON.stringify(files)}\n${script}`,
      })
    },
  }
}

const proxy = {
  '/api': { target: process.env.API_PROXY_TARGET ?? 'http://localhost:8000', ws: true },
}

export default defineConfig({
  plugins: [react(), serviceWorker()],
  server: { proxy },
  preview: { proxy },
  test: {
    environment: 'jsdom',
    setupFiles: './src/test-setup.ts',
  },
})
