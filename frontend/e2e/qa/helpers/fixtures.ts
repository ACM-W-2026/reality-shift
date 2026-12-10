import { readFileSync } from 'node:fs'
import type { components } from '../../../src/types/api.generated'

export type SetId = components['schemas']['TeamMonitor']['set_id']
export type PuzzleId = components['schemas']['TeamState']['progress'][number]['puzzle_id']
export type RoundId = NonNullable<components['schemas']['TeamState']['round_id']>
export type Choice = components['schemas']['Decision']['choice']

export interface ParticipantCredential {
  team_id: string
  display_name: string
  set_id: SetId
  code: string
}

export interface OrganiserCredential {
  username: string
  password: string
}

export interface QaCredentials {
  event_slug: string
  organiser: OrganiserCredential
  organiser_alt: OrganiserCredential
  organiser_ops: OrganiserCredential
  projector: OrganiserCredential
  participants: Record<string, ParticipantCredential>
}

export interface SetQaFixture {
  wordle: {
    answer: string
    wrongGuesses: string[]
    hints: [string, string]
  }
  topologicalSort: {
    timestampsUtc: Record<string, string>
    chronologicalOrder: string[]
    latestRecord: string
    edges: { from: string; to: string }[]
    dependencyOrder: string[]
    properties: {
      source: string
      sink: string
      in_degree_2_record: string
    }
  }
  connections: {
    groups: { id: string; title: string; tiles: string[] }[]
  }
  metadataTrail: {
    lockTimeUtc: string
    suspectFile: string
    backupFile: string
    accountId: string
    currentHash: string
  }
}

const EDGES = [
  { from: 'QA1', to: 'QA2' },
  { from: 'QA1', to: 'QA3' },
  { from: 'QA2', to: 'QA4' },
  { from: 'QA3', to: 'QA5' },
  { from: 'QA4', to: 'QA6' },
  { from: 'QA5', to: 'QA6' },
]

const CHRONOLOGY = ['QA2', 'QA4', 'QA1', 'QA6', 'QA3', 'QA5']

function buildSetFixture(
  setId: SetId,
  wordleAnswer: string,
  wrongGuesses: string[],
  date: string,
  hour: number,
  currentHash: string,
): SetQaFixture {
  const hh = String(hour).padStart(2, '0')
  const timestampsUtc = Object.fromEntries(
    CHRONOLOGY.map((node, minute) => [node, `${date}T${hh}:${String(minute).padStart(2, '0')}:00Z`]),
  )
  const tiles = Array.from({ length: 16 }, (_, index) => `QA-${setId}-${String(index + 1).padStart(2, '0')}`)
  return {
    wordle: {
      answer: wordleAnswer,
      wrongGuesses,
      hints: [
        `Synthetic Wordle hint 1 for Set ${setId}: starts with ${wordleAnswer[0]}.`,
        `Synthetic Wordle hint 2 for Set ${setId}: ends with ${wordleAnswer[4]}.`,
      ],
    },
    topologicalSort: {
      timestampsUtc,
      chronologicalOrder: [...CHRONOLOGY],
      latestRecord: 'QA5',
      edges: EDGES,
      dependencyOrder: ['QA1', 'QA2', 'QA3', 'QA4', 'QA5', 'QA6'],
      properties: {
        source: 'QA1',
        sink: 'QA6',
        in_degree_2_record: 'QA6',
      },
    },
    connections: {
      groups: [0, 1, 2, 3].map(groupIndex => ({
        id: `sector-${groupIndex}`,
        title: `Sector ${setId}-${groupIndex + 1}`,
        tiles: tiles.slice(groupIndex * 4, groupIndex * 4 + 4),
      })),
    },
    metadataTrail: {
      lockTimeUtc: `${hh}:25`,
      suspectFile: 'qa-file-6.txt',
      backupFile: 'qa-file-5.txt',
      accountId: `QA-${setId}-6`,
      currentHash,
    },
  }
}

export const SET_FIXTURES: Record<SetId, SetQaFixture> = {
  A: buildSetFixture('A', 'APPLE', ['CRANE', 'SLOTH', 'BRAIN', 'MANGO', 'GHOST', 'FLINT'], '2040-02-04', 9, 'qa-hash-alpha-6'),
  B: buildSetFixture('B', 'ORBIT', ['CRANE', 'SLOTH', 'APPLE', 'MANGO', 'GHOST', 'FLINT'], '2040-02-05', 11, 'qa-hash-beta-6'),
  C: buildSetFixture('C', 'PRISM', ['CRANE', 'SLOTH', 'APPLE', 'MANGO', 'GHOST', 'FLINT'], '2040-02-06', 14, 'qa-hash-gamma-6'),
}

export const ROUND_PUZZLES: Record<RoundId, PuzzleId[]> = {
  r1: ['wordle', 'topological-sort'],
  r2: ['connections', 'metadata-trail'],
  r3: ['deep-dive', 'image-forensics'],
  r4: ['access-network', 'dijkstra', 'evidence-seal'],
}

export const CHOICE_LABELS: Record<Choice, string> = {
  original: 'Preserve original timeline',
  divergent: 'Preserve divergent timeline',
  isolate: 'Isolate anomalous records',
  retain: 'Retain complete archive',
  source: 'Verify source',
  content: 'Verify content',
}

export function getApiOrigin(): string {
  return process.env.QA_API_ORIGIN ?? 'http://127.0.0.1:8110'
}

export function loadQaCredentials(): QaCredentials {
  const file = process.env.QA_CREDENTIALS_FILE
  if (!file) throw new Error('QA_CREDENTIALS_FILE is not set. Run via Playwright QA config.')
  return JSON.parse(readFileSync(file, 'utf8')) as QaCredentials
}
