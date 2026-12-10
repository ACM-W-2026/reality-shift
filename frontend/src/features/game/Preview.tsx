import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Results,Workspace,RoundIntro } from './Workspace'
import { DemoPuzzle } from './DemoPuzzle'
import { rounds,decisions } from './catalog'
const choices=[['original','divergent'],['isolate','retain'],['source','content']] as const
export default function Preview(){const navigate=useNavigate();const [score,setScore]=useState(0),[r,setR]=useState(0),[p,setP]=useState(0),[intro,setIntro]=useState(true),[history,setHistory]=useState<string[]>([]),[evidence,setEvidence]=useState<{title:string;summary:string}[]>([]);const exit=()=>navigate('/');if(r>=rounds.length)return <Results score={score} evidence={evidence.map(e=>e.title)} onExit={exit}/>;const round=rounds[r];const puzzle=round.puzzles[p];if(intro)return <RoundIntro round={round} onNext={()=>setIntro(false)}/>;function next(){if(!puzzle)return;setScore(old=>old+puzzle[2]);setEvidence(old=>[...old,{title:`Preview: ${puzzle[1]}`,summary:'Synthetic demonstration record; not competition evidence.'}]);setP(p+1)}function advance(choice?:string){if(choice)setHistory(old=>[...old,choice]);setP(0);setR(r+1);setIntro(true)}
 return <Workspace round={round} score={score} team="DESIGN PREVIEW" connection="Offline demo" timer={null} evidence={evidence} history={history} status={round.puzzles.map((x,i)=>({id:x[0],status:i<p?'solved':i===p?'active':'locked',points:0}))} onExit={exit}>
 <p className="notice">SYNTHETIC UI PREVIEW · Simulated points only; no real puzzle data</p>{!puzzle?<div className="decision"><h2>{r===3?'Seal the preview':'Butterfly decision'}</h2>{r===3?<button className="primary" onClick={()=>advance()}>View final report</button>:(choices[r]??[]).map(c=><button key={c} onClick={()=>advance(decisions[c])}>{decisions[c]}</button>)}</div>:<><h2>{puzzle[1]}</h2><p>Explore the layout with placeholder content.</p><DemoPuzzle key={puzzle[0]} id={puzzle[0]} onDone={next}/></>}
 </Workspace>}
