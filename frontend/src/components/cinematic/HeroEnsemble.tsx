import { Narrator } from './Narrator'
import { DoomSilhouette } from './Upgrade'

function SpiderManFigure() {
  return (
    <svg className="narrator-art spiderman-art" viewBox="0 0 420 560" role="img" aria-hidden="true">
      <defs>
        <linearGradient id="spidey-red" x2="1" y2="1">
          <stop stopColor="#f2333a" />
          <stop offset="0.55" stopColor="#b81722" />
          <stop offset="1" stopColor="#4f0912" />
        </linearGradient>
        <linearGradient id="spidey-blue" x2="1" y2="1">
          <stop stopColor="#2b558c" />
          <stop offset="1" stopColor="#0b1a33" />
        </linearGradient>
      </defs>
      <g stroke="#101820" strokeWidth="3" strokeLinejoin="round">
        {/* Shoulders & Torso */}
        <path d="M126 248 L52 302 L22 555 H398 L368 302 L294 248 Z" fill="url(#spidey-blue)" />
        <path d="M135 256 L210 296 L285 256 L305 425 L268 555 H152 L115 425 Z" fill="url(#spidey-red)" />
        <path d="M64 306 L128 282 L146 346 L86 382 L44 352 M356 306 L292 282 L274 346 L334 382 L376 352" fill="url(#spidey-red)" />
        {/* Chest Spider Emblem */}
        <path
          d="M210 342 L196 364 L172 346 L192 374 L174 398 L198 386 L210 416 L222 386 L246 398 L228 374 L248 346 L224 364 Z"
          fill="#0c121a"
        />
        {/* Masked Head */}
        <path d="M148 112 L182 84 H238 L272 112 L282 186 L256 248 L210 274 L164 248 L138 186 Z" fill="url(#spidey-red)" />
        {/* Webbing Lines */}
        <path d="M210 84 V274 M145 148 L275 148 M142 195 Q210 212 278 195" fill="none" stroke="#180a0d" strokeWidth="2" opacity="0.65" />
        {/* Expressive White Lenses */}
        <path d="M153 160 L199 180 L192 198 Q166 196 153 160 Z" fill="#f3f9ff" stroke="#101820" strokeWidth="4" />
        <path d="M267 160 L221 180 L228 198 Q254 196 267 160 Z" fill="#f3f9ff" stroke="#101820" strokeWidth="4" />
      </g>
    </svg>
  )
}

export function HeroEnsemble() {
  return (
    <div className="hero-ensemble" aria-hidden="true">
      {/* Standing close directly behind Doctor Doom */}
      <div className="ensemble-member member-strange">
        <Narrator index={2} name="Doctor Strange" />
      </div>
      <div className="ensemble-member member-loki">
        <Narrator index={0} name="Loki" />
      </div>
      <div className="ensemble-member member-ironman">
        <Narrator index={1} name="Iron Man" />
      </div>
      <div className="ensemble-member member-spidey">
        <SpiderManFigure />
      </div>
      {/* Doctor Doom commanding the foreground center-right */}
      <div className="ensemble-doom">
        <DoomSilhouette />
      </div>
    </div>
  )
}
