import type { Config } from 'tailwindcss'

const config: Config = {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // Page & surface
        bg: '#F4F7F7',
        surface: '#FFFFFF',

        // Borders
        border: '#E1E7E7',
        'divider-subtle': '#EEF2F2',
        'border-strong': '#D5DDDD',

        // Text
        ink: '#0B1215',
        'text-secondary': '#3F4D4F',
        'text-muted': '#5F6E70',

        // Brand accent (teal)
        accent: {
          DEFAULT: '#0F766E',
          hover: '#115E59',
          tint: '#0F766E22',
        },

        // Monitor panel — dark surface, used ONLY on the dashboard vitals strip
        monitor: {
          bg: '#0B1215',
          border: '#1E2A2B',
          text: '#E6EDED',
          secondary: '#A9B6B7',
          muted: '#8A9A9B',
          accent: '#2DD4BF',
        },

        // Status — only ever used for semantic meaning, never decoration
        critical: {
          DEFAULT: '#DC2626',
          text: '#B91C1C',
          dark: '#F87171',
        },
        warning: {
          DEFAULT: '#D97706',
          text: '#B45309',
          dark: '#FBBF24',
        },
        good: {
          DEFAULT: '#0F766E',
          dark: '#4ADE80',
        },

        // Heatmap scale (index 1 = highest waste → index 6 = lowest)
        heatmap: {
          1: '#0F766E',
          2: '#5FA7A0',
          3: '#8CC0BA',
          4: '#B5D6D2',
          5: '#D7E9E7',
          6: '#EEF5F4',
        },
      },

      borderRadius: {
        card: '22px',
        'heatmap-cell': '12px',
        chip: '999px',
      },

      fontFamily: {
        // Space Grotesk — logo, H1, ALL metric figures. Always tabular-nums.
        grotesk: ['"Space Grotesk"', 'sans-serif'],
        // Plus Jakarta Sans — UI and body copy
        jakarta: ['"Plus Jakarta Sans"', 'sans-serif'],
        // JetBrains Mono — micro-labels, batch IDs, data codes
        'mono-label': ['"JetBrains Mono"', 'monospace'],
      },

      maxWidth: {
        content: '1360px',
      },

      boxShadow: {
        // Monitor LIVE dot glow — used ONLY on that one element
        'monitor-glow': '0 0 12px #2DD4BF',
        // Soft ring on status dots
        'ring-critical': '0 0 0 4px #DC262622',
        'ring-warning': '0 0 0 4px #D9770622',
        'ring-good': '0 0 0 4px #0F766E22',
      },
    },
  },
  plugins: [],
}

export default config
