/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: {
          950: '#060b14',
          900: '#0a1120',
          850: '#0d1628',
          800: '#111d33',
          700: '#1a2a45',
          600: '#253a5d',
        },
        brand: {
          200: '#9bf8e8',
          300: '#5ff0d8',
          400: '#38e2c8',
          500: '#14c9ad',
          600: '#0aa78f',
          700: '#07836f',
        },
        accent: '#7c9cff',
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      boxShadow: {
        glow: '0 0 40px rgba(20, 201, 173, 0.18)',
      },
    },
  },
  plugins: [],
};
