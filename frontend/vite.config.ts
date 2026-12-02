import { fileURLToPath } from 'node:url'

import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const backend = env.BACKEND_PROXY_TARGET || 'http://localhost:8000'
  return {
    plugins: [react(), tailwindcss()],
    resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
    server: {
      port: 5173,
      strictPort: true,
      proxy: {
        '/graphql': { target: backend, ws: true, changeOrigin: true },
        '/api': { target: backend, changeOrigin: true },
        '/health': { target: backend, changeOrigin: true },
      },
    },
    build: {
      sourcemap: false,
      rollupOptions: {
        output: {
          manualChunks(id: string) {
            if (!id.includes('node_modules')) return undefined
            if (/[\\/](recharts|d3-|victory)/.test(id)) return 'charts'
            if (/[\\/](react-markdown|remark-|rehype-|micromark|mdast|hast|katex|unified)/.test(id))
              return 'markdown'
            if (/[\\/](@apollo|graphql|rxjs)/.test(id)) return 'graphql'
            return undefined
          },
        },
      },
    },
  }
})
