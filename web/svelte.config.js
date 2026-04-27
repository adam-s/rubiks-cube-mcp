import adapter from '@sveltejs/adapter-static';
import { vitePreprocess } from '@sveltejs/vite-plugin-svelte';

// `style: false` skips vite's preprocessCSS path. It throws under vitest 2 +
// vite 6 with "Cannot create proxy with a non-object as target or handler"
// because the test worker environment lacks a fully-resolved vite config.
// Svelte still parses plain CSS natively, and Tailwind is wired through
// `@tailwindcss/vite` (a build plugin), not through this preprocessor — so
// disabling the preprocessor here doesn't affect prod styling. We don't use
// `<style lang="scss">` anywhere, so script-only preprocess is sufficient.
// Without this, the Inspector and EmptyState test files cannot be collected.
/** @type {import('@sveltejs/kit').Config} */
const config = {
  preprocess: vitePreprocess({ style: false }),
  kit: {
    adapter: adapter({
      pages: 'build',
      assets: 'build',
      fallback: 'index.html',
      precompress: false,
      strict: false
    })
  }
};

export default config;
