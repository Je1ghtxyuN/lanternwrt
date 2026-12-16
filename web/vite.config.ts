import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'
export default defineConfig({
  base: './',
  plugins: [vue()],
  build: {
    outDir: '../lanternwrt/static',
    emptyOutDir: true,
    target: 'es2022',
    assetsInlineLimit: 0,
    cssCodeSplit: false,
  },
  server: {
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8787',
        changeOrigin: true,
        configure: (proxy) =>
          proxy.on('proxyReq', (out, req) => {
            if (req.headers.origin === 'http://' + req.headers.host)
              out.setHeader('Origin', 'http://127.0.0.1:8787')
          }),
      },
    },
  },
})
