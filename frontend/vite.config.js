import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import postcss from 'postcss'
import postcssCascadeLayers from '@csstools/postcss-cascade-layers'
import postcssOklabFunction from '@csstools/postcss-oklab-function'
import { minify as terserMinify } from 'terser'

function minifyCssAst() {
  return {
    postcssPlugin: 'minify-css-ast',
    Once(root) {
      root.walkComments((comment) => comment.remove())
      root.walkAtRules((atRule) => {
        atRule.raws.before = ''
        atRule.raws.after = ''
        atRule.raws.between = ''
        atRule.raws.afterName = atRule.params ? ' ' : ''
        if (atRule.params) {
          atRule.params = atRule.params.replace(/\s+/g, ' ').trim()
        }
      })
      root.walkRules((rule) => {
        rule.raws.before = ''
        rule.raws.after = ''
        rule.raws.between = ''
        rule.raws.semicolon = false
        rule.selector = rule.selector
          .replace(/\s+/g, ' ')
          .replace(/\s*([,>+~])\s*/g, '$1')
          .trim()
      })
      root.walkDecls((decl) => {
        decl.raws.before = ''
        decl.raws.between = ':'
        if (decl.important) {
          decl.raws.important = '!important'
        }
        if (decl.value && !decl.value.includes('url(') && !decl.value.includes('calc(')) {
          decl.value = decl.value.replace(/\s+/g, ' ').trim()
        }
      })
      root.raws.after = ''
    },
  }
}
minifyCssAst.postcss = true

/**
 * Ratakan blok @layer dan konversi warna oklch/oklab dari Tailwind v4 pada hasil build produksi
 * agar 100% terbaca oleh Android System WebView lama (< Chrome 99 / < 111),
 * sekaligus minifikasi JS dengan Terser & CSS dengan PostCSS AST agar ukuran bundle ringan saat refresh.
 */
function legacyWebViewCssCompat() {
  return {
    name: 'legacy-webview-css-compat',
    enforce: 'post',
    apply: 'build',
    async generateBundle(_, bundle) {
      const tasks = []
      for (const [fileName, asset] of Object.entries(bundle)) {
        if (asset.type === 'chunk' && fileName.endsWith('.js')) {
          tasks.push(
            terserMinify(asset.code, {
              compress: true,
              mangle: true,
              format: { comments: false },
            }).then((minified) => {
              if (minified?.code) {
                asset.code = minified.code
              }
            })
          )
          continue
        }
        if (asset.type !== 'asset' || !fileName.endsWith('.css')) continue
        const rawCss = typeof asset.source === 'string'
          ? asset.source
          : Buffer.from(asset.source).toString('utf8')

        tasks.push(
          postcss([
            postcssCascadeLayers(),
            postcssOklabFunction({ preserve: false }),
            minifyCssAst(),
          ]).process(rawCss, {
            from: fileName,
          }).then((transformed) => {
            asset.source = transformed.css
          })
        )
      }
      await Promise.all(tasks)
    },
  }
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    legacyWebViewCssCompat(),
  ],
  build: {
    minify: false,
    cssTarget: 'chrome80',
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('node_modules')) {
            if (
              id.includes('react-dom') ||
              id.includes('/react/') ||
              id.includes('\\react\\') ||
              id.includes('scheduler') ||
              id.includes('@tanstack/react-query')
            ) {
              return 'vendor-react'
            }
            if (id.includes('chart.js')) {
              return 'vendor-chart'
            }
            if (id.includes('lucide-react')) {
              return 'vendor-icons'
            }
          }
        },
      },
    },
  },
  server: {
    host: true,
    port: 7891,
    allowedHosts: true,
    hmr: {
      clientPort: 7891,
    },
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:7890',
        changeOrigin: true,
      },
      '/admin/api': {
        target: 'http://127.0.0.1:7890',
        changeOrigin: true,
      },
      '/users/api': {
        target: 'http://127.0.0.1:7890',
        changeOrigin: true,
      },
      '/portal/api': {
        target: 'http://127.0.0.1:7890',
        changeOrigin: true,
      },
      '/switch-kantor': {
        target: 'http://127.0.0.1:7890',
        changeOrigin: true,
      },
      '/static': {
        target: 'http://127.0.0.1:7890',
        changeOrigin: true,
      },
    },
  },
})
