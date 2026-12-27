import { createHash } from 'node:crypto'
import { readdirSync, readFileSync } from 'node:fs'
import react from '@vitejs/plugin-react'
import { fileURLToPath } from 'node:url'
import { build, loadEnv, type Plugin } from 'vite'
import { defineConfig } from 'vitest/config'

/** The worker and what it imports, as one plain script: not every browser takes a module. */
async function bundleWorker(): Promise<string> {
  const built = await build({
    configFile: false,
    publicDir: false,
    logLevel: 'warn',
    build: {
      write: false,
      lib: {
        entry: fileURLToPath(new URL('./sw/sw.js', import.meta.url)),
        formats: ['iife'],
        name: 'worker',
      },
    },
  })
  const [output] = [built].flat()
  if (!('output' in output)) throw new Error('The service worker was not built')
  return output.output[0].code
}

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
    async generateBundle(_, bundle) {
      const script = await bundleWorker()
      const hash = createHash('sha256').update(script)
      const files: string[] = []
      for (const [name, output] of Object.entries(bundle).sort()) {
        files.push(`/${name}`)
        hash.update(name).update(output.type === 'chunk' ? output.code : output.source)
      }
      // Only for crawlers and link previews: nothing to keep for offline use.
      const skipped = ['og.png', 'robots.txt']
      for (const name of readdirSync(here('./public')).sort()) {
        if (skipped.includes(name)) continue
        files.push(`/${name}`)
        hash.update(name).update(readFileSync(here(`./public/${name}`)))
      }
      this.emitFile({
        type: 'asset',
        fileName: 'sw.js',
        // The semicolons matter: the bundled script begins with a parenthesis.
        source:
          `const VERSION = '${hash.digest('hex').slice(0, 16)}';\n` +
          `const FILES = ${JSON.stringify(files)};\n${script}`,
      })
    },
  }
}

const proxy = {
  '/api': { target: process.env.API_PROXY_TARGET ?? 'http://localhost:8000', ws: true },
}

export default defineConfig(({ mode }) => {
  // index.html needs the address without a slash at the end, and nothing if there is none.
  const { VITE_SITE_URL = '' } = loadEnv(mode, fileURLToPath(new URL('.', import.meta.url)))
  process.env.VITE_SITE_URL = VITE_SITE_URL.replace(/\/+$/, '')

  return {
    plugins: [react(), serviceWorker()],
    server: { proxy },
    preview: { proxy },
    test: {
      environment: 'jsdom',
      testTimeout: 15_000,
      setupFiles: './src/test-setup.ts',
    },
  }
})
