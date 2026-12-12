export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: '#17324f', muted: '#6f8196', canvas: '#f5f8fc',
        brand: { 50: '#eaf7f8', 100: '#d4eef0', 500: '#1596a4', 600: '#107d8a', 700: '#176372' },
        navy: { 800: '#15314e', 900: '#10283f' },
      },
      boxShadow: { soft: '0 14px 34px rgba(23, 50, 79, .07)' },
    },
  },
  plugins: [],
};

