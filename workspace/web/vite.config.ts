import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  publicDir: false,
  plugins: [vue({ template: { transformAssetUrls: { includeAbsolute: false } } })],
  build: {
    assetsDir: 'bundles',
  },
  server: { proxy: { '/api': 'http://127.0.0.1:2575' } },
})
