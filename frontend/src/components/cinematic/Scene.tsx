import { useEffect, useRef } from 'react'
import type { ReactNode } from 'react'
import './transition.css'
import {ScreenTransition} from './Upgrade'
import { Atmosphere } from './Atmosphere'
// The hosted CSP permits same-origin image files.
const images = import.meta.glob('../../assets/cinematic/*.webp', { eager: true, query: '?url&no-inline', import: 'default' }) as Record<string,string>
export type Theme = 'hero' | 'briefing' | 'r1' | 'r2' | 'r3' | 'r4'
export function Scene({theme, children}: {theme:Theme;children:ReactNode}) {
 const root=useRef<HTMLElement>(null)
 useEffect(()=>{
  const el=root.current; if(!el) return
  const media=matchMedia('(prefers-reduced-motion: reduce)'); const fine=matchMedia('(pointer: fine)'); let frame=0
  const layer=el.querySelector<HTMLElement>('.scene-art'); if(!layer) return
  const move=(e:PointerEvent)=>{if(theme!=='hero'||media.matches||!fine.matches)return; cancelAnimationFrame(frame); const x=(e.clientX/innerWidth-.5)*16,y=(e.clientY/innerHeight-.5)*10; frame=requestAnimationFrame(()=>{layer.style.transform=`translate(${x}px,${y}px) scale(1.04)`})}
  const reset=()=>{cancelAnimationFrame(frame);layer.style.transform=''}
  const visibility=()=>el.classList.toggle('motion-paused',document.hidden);document.addEventListener('visibilitychange',visibility);visibility();
  el.addEventListener('pointermove',move);el.addEventListener('pointerleave',reset);media.addEventListener('change',reset)
  return()=>{document.removeEventListener('visibilitychange',visibility);reset();el.removeEventListener('pointermove',move);el.removeEventListener('pointerleave',reset);media.removeEventListener('change',reset)}
 },[theme])
 return <main key={theme} ref={root} className={`scene theme-${theme}`}><div className="scene-art" aria-hidden="true"><picture><source media="(max-width: 767px)" srcSet={images[`../../assets/cinematic/${theme}-mobile.webp`]}/><img src={images[`../../assets/cinematic/${theme}.webp`]} alt="" fetchPriority={theme==='hero'?'high':'auto'}/></picture></div>{theme==='hero'&&<div className="incursion" aria-hidden="true"><i className="planet"/><i className="planet"/></div>}<div className="scene-shade"/><Atmosphere theme={theme}/><div className="scene-content">{children}</div><ScreenTransition theme={theme}/></main>
}
