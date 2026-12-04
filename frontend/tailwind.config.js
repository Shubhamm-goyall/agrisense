/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        ink: { 950: '#040806', 900: '#07100b', 850: '#0b1510', 800: '#101c16', 700: '#1a2a21' },
        leaf: { DEFAULT: '#c8f169', 300: '#dcf79c', 500: '#b4e04d', 700: '#6f9a1f' },
        wheat: '#f3c969',
        sky: '#7dd3fc',
        ember: '#ff7a59',
        bone: '#eef2ea',
      },
      fontFamily: {
        sans: ['"Inter Variable"', '"Noto Sans Gurmukhi"', '"Noto Sans Devanagari"', 'system-ui', 'sans-serif'],
        serif: ['"Instrument Serif"', 'Georgia', 'serif'],
        mono: ['"JetBrains Mono Variable"', 'ui-monospace', 'monospace'],
      },
      boxShadow: {
        glow: '0 0 0 1px rgba(200,241,105,.35), 0 0 40px -6px rgba(200,241,105,.45)',
      },
    },
  },
  plugins: [],
}
