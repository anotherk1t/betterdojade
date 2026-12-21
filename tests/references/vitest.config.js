import { defineConfig } from 'vitest/config';

export default defineConfig({
    test: {
        include: ['.test-sources/prototype/preferences/**/*.test.js'],
        environment: 'jsdom',
        globals: true,
        setupFiles: ['./tests/setup.js'],
        coverage: {
            provider: 'v8',
            reporter: ['text'],
            reportsDirectory: 'coverage/reference-preferences',
            include: [
                '.test-sources/prototype/preferences/preferences.js',
                '.test-sources/prototype/preferences/ui-preferences.js',
            ],
        },
    },
});
