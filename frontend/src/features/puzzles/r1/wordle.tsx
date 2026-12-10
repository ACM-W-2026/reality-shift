import { useState } from 'react'
import type { PuzzleProps } from '../registry'
import './round1.css'

type Mark = 'correct' | 'present' | 'absent'
type Guess = { word: string; tiles: Mark[] }
type WordlePayload = {
  starting_clue: string
  guesses: Guess[]
  max_guesses: number
  hint_thresholds: number[]
}

const keyRows = ['QWERTYUIOP', 'ASDFGHJKL', 'ZXCVBNM']
const markRank = { absent: 1, present: 2, correct: 3 }
const markLabel = { absent: 'absent', present: 'wrong position', correct: 'correct position' }

export default function Wordle({ question, progress, submit }: PuzzleProps) {
  const { starting_clue, guesses, max_guesses, hint_thresholds } = question.payload as WordlePayload
  const [word, setWord] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const exhausted = progress.status === 'exhausted' || guesses.length >= max_guesses
  const disabled = busy || exhausted
  const keyboardMarks = new Map<string, Mark>()
  for (const guess of guesses) {
    guess.tiles.forEach((mark, index) => {
      const letter = guess.word[index]!
      const current = keyboardMarks.get(letter)
      if (!current || markRank[mark] > markRank[current]) keyboardMarks.set(letter, mark)
    })
  }

  async function enter() {
    if (disabled || word.length !== 5) return
    setBusy(true)
    setMessage('')
    try {
      const result = await submit({ guess: word })
      setWord('')
      setMessage(String(result.feedback.message ?? 'Guess recorded.'))
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Could not submit the guess.')
    } finally {
      setBusy(false)
    }
  }

  return <form className="r1-puzzle r1-wordle" onSubmit={event => { event.preventDefault(); void enter() }}>
    <p><strong>Starting clue</strong> · {starting_clue}</p>
    <p className="notice">{guesses.length} of {max_guesses} guesses used</p>
    <div className="word-grid" aria-label="Guess history">
      {Array.from({ length: max_guesses * 5 }, (_, index) => {
        const row = Math.floor(index / 5)
        const column = index % 5
        const guess = guesses[row]
        const letter = guess?.word[column] ?? (row === guesses.length ? word[column] : '')
        const mark = guess?.tiles[column]
        return <span key={index} data-mark={mark} aria-label={mark ? `${letter}, ${markLabel[mark]}` : letter || 'Empty tile'}>{letter}</span>
      })}
    </div>
    <div className="r1-legend" aria-label="Tile colors">
      <span data-mark="correct">Correct position</span>
      <span data-mark="present">Wrong position</span>
      <span data-mark="absent">Absent</span>
    </div>
    <label className="r1-guess">Five-letter guess
      <input value={word} disabled={exhausted} readOnly={busy} autoComplete="off" spellCheck={false}
        autoCapitalize="characters" maxLength={5}
        onChange={event => setWord(event.target.value.replace(/[^A-Za-z]/g, '').toUpperCase())} />
    </label>
    <div className="r1-keyboard" role="group" aria-label="On-screen keyboard">
      {keyRows.map(row => <div className="virtual-keys" key={row}>
        {[...row].map(letter => {
          const mark = keyboardMarks.get(letter)
          return <button type="button" key={letter} data-mark={mark} disabled={disabled}
            aria-label={mark ? `${letter}, ${markLabel[mark]}` : letter}
            onClick={() => setWord(value => (value + letter).slice(0, 5))}>{letter}</button>
        })}
      </div>)}
      <div className="virtual-keys">
        <button type="button" disabled={disabled || !word} onClick={() => setWord(value => value.slice(0, -1))}>Delete</button>
        <button type="submit" disabled={disabled || word.length !== 5}>Enter</button>
      </div>
    </div>
    <p className="notice" role="status">{exhausted ? 'Use emergency assistance to continue.' : message}</p>
    {hint_thresholds.map((threshold, index) => {
      const revealed = question.revealed_hints?.[index]
      return <p key={threshold}>
        <strong>Hint {index + 2}</strong> · {revealed || (guesses.length < threshold
          ? `Unlocks after guess ${threshold}`
          : 'Request from the Hint panel')}
      </p>
    })}
  </form>
}
