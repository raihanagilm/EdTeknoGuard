import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import postcss from 'postcss'
import postcssCascadeLayers from '@csstools/postcss-cascade-layers'
import postcssOklabFunction from '@csstools/postcss-oklab-function'

/**
 * Ratakan blok @layer dan konversi warna oklch/oklab dari Tailwind v4 pada hasil build produksi
 * agar 100% terbaca oleh Android System WebView lama (< Chrome 99 / < 111),
 * termasuk perangkat uji Google Play Console.
 */
function legacyWebViewCssCompat() {
  return {
    name: 'legacy-webview-css-compat',
    enforce: 'post',
    apply: 'build',
    async generateBundle(_, bundle) {
      for (const [fileName, asset] of Object.entries(bundle)) {
        if (asset.type !== 'asset' || !fileName.endsWith('.css')) continue
        const rawCss = typeof asset.source === 'string'
          ? asset.source
          : Buffer.from(asset.source).toString('utf8')

        const transformed = await postcss([
          postcssCascadeLayers(),
          postcssOklabFunction({ preserve: false }),
        ]).process(rawCss, {
          from: fileName,
        })

        asset.source = transformed.css
      }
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
