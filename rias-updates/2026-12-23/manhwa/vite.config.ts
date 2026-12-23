import { readFileSync, readdirSync } from 'node:fs'
import { defineConfig } from 'vite'
import { viteSingleFile } from 'vite-plugin-singlefile'

// Pertahankan pemberitahuan lisensi saat HTML didistribusikan tanpa ZIP sumber.
const notices = readdirSync('docs/licenses')
  .sort()
  .map((name) => name + '\n' + readFileSync('docs/licenses/' + name, 'utf8'))
  .join('\n\n')
  .replaceAll('--', '- -')
export default defineConfig({
  base: './',
  plugins: [
    viteSingleFile(),
    {
      name: 'novelos-notices',
      apply: 'build',
      transformIndexHtml: {
        order: 'post',
        handler: (html) => html + '\n<!--\n' + notices + '\n-->\n',
      },
    },
  ],
  esbuild: { jsx: 'automatic' },
  build: { target: 'es2022', assetsInlineLimit: 2000000, chunkSizeWarningLimit: 2500 },
})
