import { useEffect, useRef } from 'react'

interface HeroRiftShaderProps {
  surge?: boolean
}

const VERTEX_SHADER = `
attribute vec2 a_pos;
void main() {
  gl_Position = vec4(a_pos, 0.0, 1.0);
}
`

const FRAGMENT_SHADER = `
precision mediump float;
uniform vec2 u_res;
uniform float u_time;
uniform vec2 u_mouse;
uniform float u_surge;

float hash(vec2 p) {
  return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);
}

float noise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(
    mix(hash(i + vec2(0.0, 0.0)), hash(i + vec2(1.0, 0.0)), u.x),
    mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x),
    u.y
  );
}

float fbm(vec2 p) {
  float v = 0.0;
  float a = 0.5;
  mat2 rot = mat2(0.8, 0.6, -0.6, 0.8);
  for (int i = 0; i < 4; i++) {
    v += a * noise(p);
    p = rot * p * 2.02;
    a *= 0.5;
  }
  return v;
}

vec4 renderPlanet(vec2 p, vec2 center, float radius, vec3 deepCol, vec3 landCol, vec3 glowCol, float spin) {
  vec2 d = p - center;
  float dist = length(d);
  float rim = exp(-max(0.0, dist - radius) * 14.0) * 0.45;
  if (dist > radius * 1.45) return vec4(0.0);

  vec4 outCol = vec4(glowCol * rim, rim * 0.65);
  if (dist < radius) {
    float z = sqrt(max(0.0, radius * radius - dist * dist)) / radius;
    vec3 nrm = normalize(vec3(d / radius, z));
    vec2 sphUv = vec2(atan(nrm.x, nrm.z) * 0.9 + spin, asin(clamp(nrm.y, -1.0, 1.0)) * 1.4);

    float cont = fbm(sphUv * 2.6);
    float clouds = fbm(sphUv * 4.4 + vec2(spin * 1.35, 0.4));
    vec3 surf = mix(deepCol, landCol, smoothstep(0.45, 0.68, cont));
    surf = mix(surf, glowCol * 0.95, smoothstep(0.56, 0.82, clouds) * 0.28);

    // City grid micro-lights on dark night terminator
    float cities = smoothstep(0.86, 0.97, hash(floor(sphUv * 24.0))) * smoothstep(0.48, 0.72, cont);
    surf += vec3(1.0, 0.82, 0.42) * cities * 0.45;

    // 3D directional lighting + Fresnel atmosphere
    vec3 lightDir = normalize(vec3(-0.55, 0.48, 0.68));
    float diff = max(0.14, dot(nrm, lightDir));
    float fresnel = pow(1.0 - max(0.0, nrm.z), 2.4);
    vec3 lit = surf * diff + glowCol * fresnel * 0.85;

    float edge = smoothstep(radius, radius - 0.006, dist);
    outCol = vec4(lit, edge * 0.95);
  }
  return outCol;
}

void main() {
  vec2 uv = gl_FragCoord.xy / u_res.xy;
  float aspect = u_res.x / max(u_res.y, 1.0);
  vec2 p = vec2((uv.x - 0.5) * aspect, uv.y - 0.5);
  vec2 mouseShift = (u_mouse - 0.5) * vec2(0.06, 0.04);

  // Two worlds travel inward (0.0 -> 0.78s) and collide!
  float collideT = smoothstep(0.0, 0.78, u_time);
  float contactT = smoothstep(0.72, 1.28, u_time);
  float shockT = smoothstep(0.70, 1.45, u_time);

  // Earth-199999 (cool cyan + golden cities) approaches from left-top
  vec2 c1 = mix(vec2(-0.62 * aspect, 0.16), vec2(-0.04 * aspect, 0.08), collideT) + mouseShift * 0.7;
  // Earth-838 (emerald + mystic mist) approaches from right
  vec2 c2 = mix(vec2(0.76 * aspect, -0.06), vec2(0.26 * aspect, -0.03), collideT) - mouseShift * 0.7;

  float r = aspect < 0.95 ? 0.25 : 0.27;
  vec4 p1 = renderPlanet(p, c1, r, vec3(0.04, 0.16, 0.28), vec3(0.16, 0.46, 0.60), vec3(0.40, 0.84, 0.96), u_time * 0.05);
  vec4 p2 = renderPlanet(p, c2, r * 1.05, vec3(0.03, 0.14, 0.10), vec3(0.14, 0.48, 0.30), vec3(0.32, 0.86, 0.62), -u_time * 0.045);

  vec3 col = p1.rgb * p1.a + p2.rgb * p2.a * (1.0 - p1.a * 0.35);
  float alpha = max(p1.a, p2.a);

  // Impact point sits right between c1 and c2 when they collide!
  vec2 impactCenter = (c1 + c2) * 0.5;
  float nRift = fbm(p * 4.5 + vec2(u_time * 0.22, -u_time * 0.18));

  // Collision Shockwave Ring (bursts outward at moment of impact, t = 0.86..1.65s)
  float shockRadius = shockT * 0.72;
  float shockBand = exp(-abs(length(p - impactCenter) - shockRadius) * 24.0) * (1.0 - shockT) * 0.55;
  col += vec3(0.42, 0.92, 0.76) * shockBand;
  alpha = max(alpha, shockBand);

  // Dimensional Crack ONLY forms after collision (contactT > 0) and stays restrained in brightness!
  float verticalMask = smoothstep(0.48, 0.08, abs(p.y - impactCenter.y));
  float crackLine = abs((p.x - impactCenter.x) - (p.y * 0.28) - (nRift - 0.5) * 0.18);
  float bolt = exp(-crackLine * 82.0) * contactT * verticalMask;
  float halo = exp(-crackLine * 16.0) * contactT * verticalMask;

  vec3 crackTint = mix(vec3(0.28, 0.86, 0.66), vec3(0.72, 0.96, 0.92), clamp(bolt, 0.0, 1.0));
  col += crackTint * (bolt * 0.46 + halo * 0.22);
  alpha = clamp(alpha + bolt * 0.44 + halo * 0.22, 0.0, 0.88);

  // Submit pulse ripple when user clicks "Enter the timeline"
  float pulseDist = abs(length(p - impactCenter) - fract(u_time * 0.95) * 1.15);
  float pulse = exp(-pulseDist * 28.0) * u_surge * 0.45;
  col += vec3(0.42, 0.95, 0.74) * pulse;
  alpha = clamp(alpha + pulse, 0.0, 0.90);

  gl_FragColor = vec4(col, alpha);
}
`

function compileShader(gl: WebGLRenderingContext, type: number, src: string) {
  const shader = gl.createShader(type)
  if (!shader) return null
  gl.shaderSource(shader, src)
  gl.compileShader(shader)
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    gl.deleteShader(shader)
    return null
  }
  return shader
}

export function HeroRiftShader({ surge = false }: HeroRiftShaderProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const surgeRef = useRef(surge)
  surgeRef.current = surge

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas || typeof window === 'undefined') return
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return

    const gl = canvas.getContext('webgl', { alpha: true, antialias: false, powerPreference: 'low-power' })
    if (!gl) return

    const vs = compileShader(gl, gl.VERTEX_SHADER, VERTEX_SHADER)
    const fs = compileShader(gl, gl.FRAGMENT_SHADER, FRAGMENT_SHADER)
    if (!vs || !fs) return

    const prog = gl.createProgram()
    if (!prog) return
    gl.attachShader(prog, vs)
    gl.attachShader(prog, fs)
    gl.linkProgram(prog)
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return

    const buf = gl.createBuffer()
    gl.bindBuffer(gl.ARRAY_BUFFER, buf)
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW)

    const aPos = gl.getAttribLocation(prog, 'a_pos')
    const uRes = gl.getUniformLocation(prog, 'u_res')
    const uTime = gl.getUniformLocation(prog, 'u_time')
    const uMouse = gl.getUniformLocation(prog, 'u_mouse')
    const uSurge = gl.getUniformLocation(prog, 'u_surge')

    let mouseX = 0.55
    let mouseY = 0.5
    let targetX = 0.55
    let targetY = 0.5
    let surgeVal = 0

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, window.innerWidth <= 767 ? 1 : 1.5)
      canvas.width = Math.max(1, Math.floor(window.innerWidth * dpr))
      canvas.height = Math.max(1, Math.floor(window.innerHeight * dpr))
      gl.viewport(0, 0, canvas.width, canvas.height)
    }
    resize()

    const fine = window.matchMedia('(pointer: fine)').matches
    const onMove = (e: PointerEvent) => {
      if (!fine) return
      targetX = e.clientX / Math.max(window.innerWidth, 1)
      targetY = 1 - e.clientY / Math.max(window.innerHeight, 1)
    }

    let raf = 0
    const start = performance.now()

    const render = (now: number) => {
      if (document.hidden) {
        raf = 0
        return
      }
      const elapsed = (now - start) / 1000
      mouseX += (targetX - mouseX) * 0.08
      mouseY += (targetY - mouseY) * 0.08
      surgeVal += ((surgeRef.current ? 1 : 0) - surgeVal) * 0.14

      gl.clearColor(0, 0, 0, 0)
      gl.clear(gl.COLOR_BUFFER_BIT)
      gl.useProgram(prog)
      gl.bindBuffer(gl.ARRAY_BUFFER, buf)
      gl.enableVertexAttribArray(aPos)
      gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 0, 0)

      gl.uniform2f(uRes, canvas.width, canvas.height)
      gl.uniform1f(uTime, elapsed)
      gl.uniform2f(uMouse, mouseX, mouseY)
      gl.uniform1f(uSurge, surgeVal)
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4)

      raf = window.requestAnimationFrame(render)
    }

    const onVisibility = () => {
      if (!document.hidden && !raf) raf = window.requestAnimationFrame(render)
    }

    window.addEventListener('resize', resize)
    window.addEventListener('pointermove', onMove, { passive: true })
    document.addEventListener('visibilitychange', onVisibility)
    raf = window.requestAnimationFrame(render)

    return () => {
      if (raf) window.cancelAnimationFrame(raf)
      window.removeEventListener('resize', resize)
      window.removeEventListener('pointermove', onMove)
      document.removeEventListener('visibilitychange', onVisibility)
      gl.deleteProgram(prog)
      gl.deleteShader(vs)
      gl.deleteShader(fs)
      gl.deleteBuffer(buf)
    }
  }, [])

  return <canvas ref={canvasRef} className="hero-rift-canvas" aria-hidden="true" />
}
