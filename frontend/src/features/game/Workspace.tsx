import {Narrator,Narrative} from '../../components/cinematic/Narrator'
import { useEffect,useState,useRef } from 'react'
import type { ReactNode } from 'react'
import { Scene } from '../../components/cinematic/Scene'
import {Typewriter,Progress} from '../../components/cinematic/Upgrade'
import { rounds } from './catalog'
import type { TeamState } from './commands'
export function Briefing({onNext,label,note,children}:{onNext:()=>void;label:string;note:string;children?:ReactNode}){return <Scene theme="briefing"><div className="briefing-layout"><div className="transmission-art"><span>● SECURE CHANNEL / 838</span></div><div className="center-panel panel reveal"><p className="eyebrow">CLASSIFIED TRANSMISSION / PROJECT MIRROR</p><h1><Typewriter text="The timeline has been compromised."/></h1><p>Two alternate realities. Conflicting records. An unauthorised intervention. Reconstruct the archive and establish the truth before the convergence.</p><p>{note}</p><button className="primary" onClick={onNext}>{label}</button>{children}</div></div></Scene>}
export function RoundIntro({round,onNext}:{round:typeof rounds[number];onNext:()=>void}){const index=rounds.indexOf(round);const names=['Loki','Iron Man','Doctor Strange','Doctor Doom'];return <Scene theme={round.id}><section className="round-intro"><div className="intro-character"><Narrator index={index} name={names[index]}/><span>{names[index]} / MISSION CHANNEL</span></div><article className="intro-copy"><p className="eyebrow">PROJECT MIRROR / ROUND 0{index+1}</p><h1>{round.name}</h1><p className="eyebrow narrator-channel">● {names[index]} / INCOMING TRANSMISSION</p><h2 className="transmission-title">Mission transmission</h2><Narrative key={round.id} text={`${round.transmission}\n\n${round.intro}\n\nMISSION OBJECTIVES\n${round.puzzles.map(([,name],i)=>`0${i+1} / ${name}`).join("\n")}`}/><button className="primary" onClick={onNext}>Begin investigation →</button></article></section></Scene>}
export function Results({score,evidence,onExit,children}:{score:number;evidence:ReactNode[];onExit:()=>void;children?:ReactNode}){return <Scene theme="r4"><div className="report-layout"><div className="report-art"><h1>INVESTIGATION<br/>COMPLETE</h1><p className="eyebrow">PROJECT MIRROR / FINAL REPORT</p></div><div className="panel reveal"><h2>Investigation report</h2><p className="score-large">{score}<small> / 100</small></p><h2>Recovered evidence</h2>{evidence.map((e,i)=><div key={i}>✓ {e}</div>)}{children}<button className="primary" onClick={onExit}>Return to access terminal →</button></div></div></Scene>}
function Clock({ timer, clockOffset = 0, duration }: {
  timer: TeamState['round_timer']
  clockOffset?: number
  duration: number
}) {
  const [, tick] = useState(0)
  useEffect(() => {
    const interval = setInterval(() => tick(previous => previous + 1), 250)
    return () => clearInterval(interval)
  }, [])
  const now = performance.timeOrigin + performance.now() + clockOffset
  const milliseconds = timer?.status === 'paused' ? timer.paused_remaining_ms ?? 0
    : timer?.deadline_at ? Date.parse(timer.deadline_at) - now : 0
  const seconds = Math.max(0, Math.floor(milliseconds / 1000))
  const time = `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`
  return (
    <span className="clock-wrap">
      <svg viewBox="0 0 44 44" className="clock-ring" aria-hidden="true">
        <circle cx="22" cy="22" r="18" className="clock-track" />
        <circle cx="22" cy="22" r="18" pathLength="100"
          strokeDasharray={`${Math.min(100, seconds / duration * 100)} 100`} className="clock-fill" />
      </svg>
      <span className="clock" aria-label="Time remaining">
        {!timer || timer.status === 'idle' ? '--:--' : time}
        {timer?.status === 'paused' ? ' PAUSED' : ''}
      </span>
    </span>
  )
}
function Score({score}:{score:number}){const previous=useRef(score);const [delta,setDelta]=useState(0);const [display,setDisplay]=useState(score);useEffect(()=>{const old=previous.current;previous.current=score;if(old===score)return;setDelta(score-old);let frame=0;const start=performance.now();const tick=(now:number)=>{const p=Math.min(1,(now-start)/500);setDisplay(Math.round(old+(score-old)*p));if(p<1)frame=requestAnimationFrame(tick)};if(matchMedia('(prefers-reduced-motion: reduce)').matches)setDisplay(score);else frame=requestAnimationFrame(tick);const id=setTimeout(()=>setDelta(0),1100);return()=>{cancelAnimationFrame(frame);clearTimeout(id)}},[score]);return <b className="score-readout" aria-label={`${score} points`}>★ {display} PTS{delta!==0&&<span key={score} className="score-delta" aria-hidden="true">{delta>0?'+':''}{delta}</span>}</b>}
export function Workspace({round,score,team,connection,timer,clockOffset,timerLabel,evidence,history,status,error,feedback,busy,onExit,onDownload,children}:{round:typeof rounds[number];score:number;team:string;connection:string;timer:TeamState['round_timer'];clockOffset?:number;timerLabel?:string;evidence:{title:string;summary:string;evidence_id?:string;asset_ids?:string[]}[];history:string[];status:{id:string;status:string;points:number}[];error?:string;feedback?:string;busy?:boolean;onExit:()=>void;onDownload?:(id:string)=>void;children:ReactNode}){const [journal,setJournal]=useState(true),[tab,setTab]=useState('evidence');const index=rounds.indexOf(round);return <Scene theme={round.id}><header className="hud"><div className="hud-brand"><strong>REALITY SHIFT</strong><small>THE CONVERGENCE</small></div><Progress index={index}/><div className="hud-stat"><Clock timer={timer} clockOffset={clockOffset} duration={round.minutes*60}/><small>{timerLabel ?? 'ROUND TIME'}</small></div><div className="hud-stat"><Score score={score}/><small>{connection}</small></div><div className="hud-team">{team}<button onClick={onExit}>Exit</button></div></header><div className="game-layout"><section className="round-header reveal"><p className="eyebrow">ROUND {round.id.slice(1)} / {round.tag}</p><h1>{round.name}</h1><p className="round-summary">{round.transmission}</p></section><div className={`workspace-grid ${journal?'journal-open':''}`}><aside className="panel puzzle-nav"><h2>◈ Mission sequence</h2>{round.puzzles.map(([id,name,points])=>{const s=status.find(x=>x.id===id);return <div className={`puzzle-item ${s?.status==='active'?'active':''}`} key={id}><strong>{name}</strong><small>{s?.status??'locked'} · {s?.points??0}/{points} pts</small></div>})}<button onClick={()=>setJournal(x=>!x)} aria-expanded={journal}>▤ Evidence journal</button><div className="agency">{round.tag}</div></aside><section className="panel puzzle-workspace reveal" key={round.id} aria-busy={busy}>{children}<p role="alert">{error}</p>{feedback&&<p role="status">{feedback}</p>}</section>{journal&&<aside className="panel journal"><div className="journal-head"><h2>▤ Evidence journal</h2><button onClick={()=>setJournal(false)} aria-label="Close journal">×</button></div><div className="journal-tabs"><button aria-pressed={tab==='evidence'} onClick={()=>setTab('evidence')}>Records</button><button aria-pressed={tab==='history'} onClick={()=>setTab('history')}>Timeline</button></div>{tab==='evidence'?evidence.length===0?<p>No evidence recovered yet.</p>:evidence.map((e,i)=><details key={e.evidence_id ?? i}><summary><span className="file-icon">▧</span>{e.title}</summary><p>{e.summary}</p>{onDownload && e.asset_ids?.map(id => <button key={id} disabled={busy} onClick={() => onDownload(id)}>Download {id}</button>)}</details>):history.length?history.map((x,i)=><p key={i}>{x}</p>):<p>No decisions recorded.</p>}</aside>}</div><footer className="mission-footer panel"><span>INVESTIGATION PROGRESS</span><div className="segments">{rounds.map((r,i)=><i key={r.id} className={i<=index?'lit':''}/>)}</div><span>ROUND {index+1} OF 4</span></footer></div></Scene>}
