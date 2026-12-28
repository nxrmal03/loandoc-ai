/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      // Named by role. design-system/loandoc-ai/MASTER.md says where each one is used.
      colors: {
        page: '#F8FAFC',
        sunk: '#E9EEF5',
        ink: '#0F172A',
        muted: '#475569',
        line: { DEFAULT: '#CBD5E1', strong: '#7C8BA1' },
        brand: { DEFAULT: '#1E3A8A', dark: '#152A66', tint: '#E8EDF9' },
        // Highlighter: only for things that point at evidence in a document.
        mark: { DEFAULT: '#FBE08D', ink: '#713F12' },
        danger: { DEFAULT: '#B91C1C', dark: '#8F1515', tint: '#FEF2F2' },
        ok: { DEFAULT: '#166534', tint: '#ECFDF3' },
      },
      fontFamily: {
        sans: ['"IBM Plex Sans"', 'system-ui', '-apple-system', 'sans-serif'],
        serif: ['"IBM Plex Serif"', 'Georgia', 'serif'],
      },
    },
  },
  plugins: [],
}
