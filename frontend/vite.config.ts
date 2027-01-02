import { TanStackRouterVite } from '@tanstack/router-plugin/vite'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import path from 'path'
import { defineConfig } from 'vite'

/** Matches a module of one of these packages, whatever the nesting of node_modules. */
const inPackage = (names: string) => new RegExp(`[\\\\/]node_modules[\\\\/](${names})[\\\\/]`)

export default defineConfig({
  plugins: [
    // One chunk per page: without it every page, and the recharts they share, loads on the landing page.
    TanStackRouterVite({ routesDirectory: './src/routes', autoCodeSplitting: true }),
    react(),
    tailwindcss(),
  ],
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
    rolldownOptions: {
      output: {
        codeSplitting: {
          // A group also takes what its modules import. The shared libraries therefore go first: when
          // React and clsx fell in the leaflet and recharts chunks, every page had to load both.
          groups: [
            { name: 'react', test: inPackage('react|react-dom|scheduler|use-sync-external-store'), priority: 30 },
            { name: 'clsx', test: inPackage('clsx|tailwind-merge'), priority: 30 },
            { name: 'tanstack-router', test: inPackage('@tanstack/(react-router|router-core|history|react-store|store)'), priority: 20 },
            { name: 'tanstack-query', test: inPackage('@tanstack/(react-query|query-core)'), priority: 20 },
            { name: 'lucide', test: inPackage('lucide-react'), priority: 20 },
            { name: 'plotly', test: /node_modules.*plotly/, priority: 10 },
            // Leaflet before maplibre, and by exact package: '@maplibre/maplibre-gl-leaflet' imports
            // leaflet, so maplibre going first would take it and load with every map, which would
            // defeat VectorBasemap's dynamic import (freight hit the reverse case)
            {
              name: 'leaflet',
              // not its stylesheet: main.tsx imports that, and would load the library with it
              test: (id) => inPackage('leaflet|react-leaflet|@react-leaflet/core').test(id) && !id.includes('.css'),
              priority: 15,
            },
            { name: 'maplibre', test: /node_modules.*maplibre/, priority: 9 },
            { name: 'recharts', test: inPackage('recharts|d3-[a-z]+|d3'), priority: 7 },
          ],
        },
      },
    },
  },
})
