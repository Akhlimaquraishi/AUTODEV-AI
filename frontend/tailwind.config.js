/** @type {import('tailwindcss').Config} */
export default {
  content: { relative: true, files: ['./index.html', './src/**/*.{ts,tsx}', '../index.html'] },
  theme: { extend: { colors: { ink: '#11131c', panel: '#1d1f29', violet: '#7c3aed', cyan: '#4cd7f6' } } },
  plugins: [],
};
