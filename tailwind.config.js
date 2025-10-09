/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./templates/**/*.html",
    "./static/**/*.js",
  ],
  theme: {
    extend: {},
  },
  plugins: [
    require("daisyui")
  ],
  daisyui: {
    themes: [
      "light",
      "black",
      {
        mytheme: {
          "primary": "#491eff",
          "secondary": "#ff41c7",
          "accent": "#00cfbd",
          "neutral": "#2b3440",
          "base-100": "#ffffff",
          "info": "#00b3f0",
          "success": "#00ca92",
          "warning": "#ffc22d",
          "error": "#ff6f70",
        },
      },
    ],
    darkTheme: "black",
  },
}
