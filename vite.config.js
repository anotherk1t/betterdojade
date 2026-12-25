import { defineConfig } from 'vite';
import { configDefaults } from 'vitest/config';

import { cloudflare } from '@cloudflare/vite-plugin';

export default defineConfig({
    plugins: [cloudflare()],
    server: {
        host: '0.0.0.0',
        port: 5173,
        watch: { ignored: ['**/services/motis/data/**'] },
        proxy: {
            '/api/status': {
                target: 'http://127.0.0.1:8092',
                changeOrigin: true,
            },
            '/motis': {
                target: 'http://127.0.0.1:8080',
                changeOrigin: true,
                rewrite: path => path.slice('/motis'.length),
            },
            // Proxy /graphhopper/* → GraphHopper server on the Docker host
            '/graphhopper': {
                target: 'http://localhost:8989',
                changeOrigin: true,
                rewrite: (path) => path.replace(/^\/graphhopper/, ''),
            },
        },
    },
    test: {
        environment: 'jsdom',
        globals: true,
        setupFiles: ['./tests/setup.js'],
        exclude: [...configDefaults.exclude, '.test-sources/**'],
        coverage: {
            provider: 'v8',
            reporter: ['text', 'html'],
            include: ['src/data/**', 'src/routing/**'],
            exclude: ['src/ui/**', 'src/main.js'],
        },
    },
});