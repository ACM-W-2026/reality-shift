import { lazy } from 'react'
import type { ComponentType } from 'react'
import type { Question, Submission, SubmissionResult, TeamState } from '../game/commands'

export interface PuzzleProps {
  question: Question
  progress: TeamState['progress'][number]
  decisions: TeamState['decisions']
  evidence: TeamState['evidence']
  submit: (answer: Submission['answer']) => Promise<SubmissionResult>
  fetchAsset: (assetId: string) => Promise<Blob>
  downloadAsset: (assetId: string) => Promise<void>
}

const modules = import.meta.glob<{ default: ComponentType<PuzzleProps> }>('./r[1-4]/*.tsx')
const components = new Map(Object.entries(modules).map(([path, load]) => [path, lazy(load)]))

export function puzzleComponent(id: Question['puzzle_id']) {
  for (const round of [1, 2, 3, 4]) {
    const component = components.get(`./r${round}/${id}.tsx`)
    if (component) return component
  }
}
