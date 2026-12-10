import {LegacyAtmosphere} from './LegacyAtmosphere'
import type { Theme } from './Scene'
const traces:Record<string,string[]>={r1:['M0 142 Q65 185 133 155 T250 180 T414 205 T565 125 T824 103','M0 202 Q75 170 150 204 T285 157 T414 208 T570 168 T824 160','M0 100 Q95 115 162 175 T310 185 T414 208 T590 220 T824 135','M414 52 L414 305'],r2:['M0 355 L112 355 L150 330 L258 330','M824 335 L708 335 L663 315 L580 315','M270 365 Q450 415 650 365','M45 185 L45 300','M770 185 L770 300'],r3:['M0 0 L295 139 L177 0','M824 0 L518 95 L640 0','M824 464 L594 347 L700 464','M0 464 L224 335 L125 464','M0 250 L130 333 L310 210'],r4:['M0 170 Q35 150 62 164 L82 145 L105 151 L135 126','M824 42 L785 65 L797 78 L755 102 L730 98','M0 310 Q80 275 140 310 T280 295','M570 420 Q670 385 824 405']}
export function Atmosphere({theme}:{theme:Theme}){
 if(!traces[theme]) return <LegacyAtmosphere theme={theme}/>
 const color=theme==='r1'?'#ffbf45':theme==='r2'?'#6eeaff':theme==='r3'?'#e6a5ff':'#64ffc1'
 return <div className={`atmosphere atmosphere-${theme} anchored-atmosphere`} aria-hidden="true"><svg viewBox="0 0 824 464" preserveAspectRatio="xMidYMid slice" fill="none">
 {traces[theme].map((d,i)=><g key={i}><path d={d} stroke={color} strokeWidth="2.5" opacity=".12"/><path d={d} pathLength="100" stroke={color} strokeWidth="2" className="art-trace" style={{animationDelay:`${-i*1.17}s`,animationDuration:`${3.5+i*.7}s`}}/><path d={d} pathLength="100" stroke="#fff7df" strokeWidth="1.2" className="art-trace-core" style={{animationDelay:`${-i*1.17}s`,animationDuration:`${3.5+i*.7}s`}}/></g>)}
 {theme==='r1'&&Array.from({length:12},(_,i)=><circle key={i} cx={404+(i*7)%21} cy={62} r={1.2+i%3*.5} fill="#ffe5a0" className="loom-drop" style={{animationDelay:`${-i*.31}s`}}/>)}
 {theme==='r2'&&<g transform="translate(462 100) scale(1 .66)"><g className="anchored-wheel" stroke={color}><circle r="82" strokeWidth="3" strokeDasharray="24 12"/><circle r="66" strokeWidth="2" strokeDasharray="5 9"/><circle r="51" strokeWidth="3" strokeDasharray="40 18"/></g></g>}
 {theme==='r3'&&<>{[[70,145,89],[770,337,105]].map(([x,y,r])=><g key={x} transform={`translate(${x} ${y}) scale(.7 1)`}><g className="anchored-wheel" stroke="#ffbd62"><circle r={r} strokeWidth="3" strokeDasharray="5 9"/><circle r={r-11} strokeWidth="2" strokeDasharray="18 7"/></g></g>)}</>}
 </svg></div>
}
