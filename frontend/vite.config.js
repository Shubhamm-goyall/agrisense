import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { '/api': { target: 'http://127.0.0.1:5055', changeOrigin: true } },
  },
  build: {
    chunkSizeWarningLimit: 1100, // maplibre-gl alone is ~1 MB (285 kB gzipped); it is its own cached file
    rollupOptions: {
      output: {
        // libraries change rarely: separate files stay cached in the browser across app updates
        manualChunks: {
          map: ['maplibre-gl'],
          react: ['react', 'react-dom', 'react-router-dom'],
          motion: ['framer-motion'],
        },
      },
    },
  },
})
