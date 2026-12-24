import { TanStackRouterVite } from '@tanstack/router-plugin/vite'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import path from 'path'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [TanStackRouterVite({ routesDirectory: './src/routes' }), react(), tailwindcss()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    proxy: {
      // The verify skill points this at its own API.
      '/api': process.env.API_PROXY_TARGET ?? 'http://localhost:8004',
    },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes('node_modules')) return
          if (id.includes('@tanstack/react-router')) return 'tanstack-router'
          if (id.includes('@tanstack/react-query')) return 'tanstack-query'
          if (id.includes('plotly')) return 'plotly'
          // before the leaflet rule: '@maplibre/maplibre-gl-leaflet' contains 'leaflet', and landing
          // maplibre in the leaflet chunk would defeat VectorBasemap's dynamic import (freight hit this)
          if (id.includes('maplibre')) return 'maplibre'
          if (id.includes('leaflet')) return 'leaflet'
          if (id.includes('lucide-react')) return 'lucide'
          if (id.includes('recharts') || id.includes('/d3-') || id.includes('/d3/')) return 'recharts'
          if (id.includes('react-dom')) return 'react-dom'
          if (id.match(/[\\/]react[\\/]/)) return 'react'
        },
      },
    },
  },
})
