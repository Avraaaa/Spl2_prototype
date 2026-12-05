import process from 'node:process';
import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  return {
    plugins: [react()],
    // @datasoft/shared-api is npm-linked (file:), so without dedupe its own copies of
    // react/@tanstack/react-query would create a second module instance and break
    // hook context (e.g. "Invalid hook call", useQueryClient() returning undefined).
    resolve: { dedupe: ['react', 'react-dom', '@tanstack/react-query'] },
    server: { proxy: { '/api': { target: env.VITE_API_PROXY_TARGET || 'http://localhost:8000', changeOrigin: true } } },
  };
});
