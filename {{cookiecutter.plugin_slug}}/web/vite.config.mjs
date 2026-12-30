import {defineConfig} from 'vite'
import {svelte, vitePreprocess} from '@sveltejs/vite-plugin-svelte'
import {notices} from './notices.mjs'

// The Shell loads exactly one signed, digest-bound ES module. Build a single main.js and inline the
// component styles into it as a string; src/main.ts adopts them on mount and removes them on unmount.
export default defineConfig({
  plugins: [svelte({preprocess: vitePreprocess({script: true})}), {
    name: 'single-signed-entry',
    enforce: 'post',
    generateBundle(_options, bundle) {
      const entry = bundle['main.js']
      const css = Object.values(bundle).filter(file => file.type === 'asset' && file.fileName.endsWith('.css'))
      if (!entry || entry.type !== 'chunk' || css.length > 1) throw new Error('Expected one entry and at most one stylesheet')
      entry.code += `\nconst pluginStyles = ${JSON.stringify(css.length ? String(css[0].source) : '')};\n`
      for (const file of css) delete bundle[file.fileName]
      const extra = Object.keys(bundle).filter(name => name !== 'main.js')
      if (extra.length) throw new Error(`Unexpected build outputs: ${extra.join(', ')}`)
    }
  }, notices()],
  build: {
    lib: {entry: 'src/main.ts', formats: ['es'], fileName: () => 'main.js'},
    rollupOptions: {output: {inlineDynamicImports: true}}
  }
})
