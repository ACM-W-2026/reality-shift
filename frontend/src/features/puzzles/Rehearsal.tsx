import { useState } from 'react'
import { AttemptIndicator, SubmissionBar, ValidationFeedback } from '../../components/Workspace'
import type { PuzzleProps } from './registry'

export default function Rehearsal({ question, progress, submit }: PuzzleProps) {
  const [value, setValue] = useState('')
  const [feedback, setFeedback] = useState('')
  const [busy, setBusy] = useState(false)
  const operands = question.payload.operands
  if (!Array.isArray(operands) || operands.some(value => typeof value !== 'number')) return null
  return <form onSubmit={async event => {
    event.preventDefault()
    if (busy || !value.trim() || !Number.isSafeInteger(Number(value))) return
    setBusy(true)
    try {
      const result = await submit({answer: Number(value)})
      setFeedback(typeof result.feedback.message === 'string' ? result.feedback.message : result.verdict)
    } catch (error) {
      setFeedback(error instanceof Error ? error.message : 'Submission failed')
    } finally {
      setBusy(false)
    }
  }}>
    <p className="mono">SYNTHETIC REHEARSAL</p>
    <p data-testid="operands">{operands.join(' + ')}</p>
    <SubmissionBar>
      <label htmlFor="rehearsal-answer">Answer</label>
      <input className="bg-black border p-2" id="rehearsal-answer" type="number" required value={value} onChange={event => setValue(event.target.value)} />
      <button className="primary" disabled={busy || progress.status !== 'active'}>Submit answer</button>
      <AttemptIndicator remaining={progress.attempts_remaining}/>
    </SubmissionBar>
    {feedback && <ValidationFeedback>{feedback}</ValidationFeedback>}
  </form>
}
