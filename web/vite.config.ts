import { sveltekit } from '@sveltejs/kit/vite';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'vitest/config';

// E2E runs the backend on a non-default port so the dev backend (8000) can
// stay running. VITE_E2E_BACKEND points the proxy at it for this process only.
const HTTP_BACKEND = process.env.VITE_E2E_BACKEND ?? 'http://localhost:8000';
const WS_BACKEND = HTTP_BACKEND.replace(/^http/, 'ws');

export default defineConfig({
  plugins: [tailwindcss(), sveltekit()],
  server: {
    port: 5173,
    proxy: {
      '/api': HTTP_BACKEND,
      '/healthz': HTTP_BACKEND,
      '/ws': {
        target: WS_BACKEND,
        ws: true,
        changeOrigin: true
      }
    }
  },
  test: {
    environment: 'happy-dom',
    include: ['tests/**/*.{test,spec}.{js,ts}'],
    server: {
      deps: {
        inline: ['@testing-library/svelte']
      }
    }
  },
  // Force a single Svelte runtime instance. bits-ui ships .svelte sources
  // and pulls Svelte transitively (see `npm ls svelte`: bits-ui declares
  // peer 5.46.4 but installed is 5.55.5, marked invalid). Without dedupe +
  // excluding bits-ui from optimizeDeps, Vite's depscan can prebundle
  // bits-ui against its own snapshot of svelte/internal/client while the
  // app uses another instance — `current_component` is set in one module
  // graph and bits-ui's getContext reads the other, throwing
  // `lifecycle_outside_component` from Dialog.Root.create.
  // bits-ui ships .svelte sources/.svelte.js compiled chunks that read
  // Svelte context (Dialog.Root → DialogRootState.create → runed
  // Context.getOr → svelte getContext). Excluding bits-ui from the
  // prebundle (the previous workaround) leaves its sub-components to
  // be discovered late by Vite's depscan, which can mount them through
  // a different svelte/internal/client instance than the app's,
  // throwing `lifecycle_outside_component` from Dialog at click time.
  // Including bits-ui (and its Svelte-using transitive deps) in the
  // prebundle pins everything to a single deduped svelte instance.
  optimizeDeps: {
    include: ['bits-ui', 'bits-ui > runed', 'bits-ui > svelte-toolbelt']
  },
  resolve: {
    // Svelte's bare `svelte` export defaults to the server runtime unless
    // the browser condition is active. bits-ui/runed import from `svelte`,
    // so this keeps their getContext/onDestroy calls on the client runtime.
    conditions: ['browser'],
    dedupe: ['svelte']
  }
});
