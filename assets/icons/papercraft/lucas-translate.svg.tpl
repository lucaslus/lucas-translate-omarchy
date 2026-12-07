<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">
  <title>Lucas Translate</title>
  <desc>A ring between two dots on a two-tone tile.</desc>
  <defs>
    <linearGradient id="main" x1="0" y1="1" x2="0" y2="0">
      <stop stop-color="{{ icon_main }}"/>
      <stop offset="1" stop-color="{{ icon_main_end }}"/>
    </linearGradient>
  </defs>
  <rect x="64" y="80" width="384" height="384" rx="96" fill="{{ icon_shadow }}"/>
  <rect x="64" y="64" width="384" height="384" rx="96" fill="url(#main)"/>
  <path d="M80 107A96 96 0 0 1 160 64H352A96 96 0 0 1 448 160V352A96 96 0 0 1 422 418Z" fill="{{ icon_mark }}"/>
  <rect x="64" y="64" width="384" height="384" rx="96" fill="none" stroke="{{ icon_edge }}" stroke-width="4"/>
  <circle cx="256" cy="256" r="76" fill="none" stroke="{{ icon_shadow }}" stroke-width="39"/>
  <circle cx="256" cy="256" r="76" fill="none" stroke="{{ icon_paper }}" stroke-width="25"/>
  <g fill="{{ icon_paper }}" stroke="{{ icon_shadow }}" stroke-width="7">
    <circle cx="126" cy="256" r="23"/>
    <circle cx="386" cy="256" r="23"/>
  </g>
</svg>
