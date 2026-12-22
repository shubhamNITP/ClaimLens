import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Keep the browser on one origin. FastAPI still owns every audit and database call.
const proxy = {
  '/api/': {
    target: 'http://127.0.0.1:8000',
    rewrite: path => path.slice('/api'.length),
  },
}

export default defineConfig({
  plugins: [react()],
  server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy },
  preview: { host: '127.0.0.1', port: 4173, strictPort: true, proxy },
})
