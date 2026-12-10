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
    modifiedUtcIso: string
  }
  deepDive: {
    answers: {
      tier15: string[]
      tier10: string[]
      tier6: string[]
      tier3: string[]
      tier1: string[]
    }
  }
  imageForensics: {
    calibrationSamples: { label: string; classification: 'clean' | 'locally_manipulated' | 'clean_reencoded' }[]
    manipulatedImageLabel: string
    classifications: { imageId: string; value: 'reference_original' | 'locally_manipulated' | 'authentic_global_alternate' }[]
    localizationRect: [number, number, number, number]
  }
  accessNetwork: {
    genuine: { from: string; to: string; weight: number }[]
    rejected: { from: string; to: string; weight: number }[]
    source: string
  }
  dijkstra: {
    settlementOrder: string[]
    relaxationSteps: Record<
      string,
      {
        distances: Record<string, number | null>
        predecessors: Record<string, string | null>
      }
    >
    route: string[]
    cost: number
    finalPredecessors: Record<string, string | null>
  }
  evidenceSeal: {
    validCardTitles: string[]
    culprit: string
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

const GENUINE_NETWORK = [
  { from: 'A', to: 'B', weight: 1 },
  { from: 'A', to: 'C', weight: 1 },
  { from: 'B', to: 'C', weight: 2 },
  { from: 'B', to: 'D', weight: 1 },
  { from: 'C', to: 'D', weight: 1 },
  { from: 'C', to: 'E', weight: 4 },
  { from: 'D', to: 'E', weight: 1 },
  { from: 'D', to: 'F', weight: 5 },
  { from: 'E', to: 'F', weight: 1 },
]

const REJECTED_NETWORK = [
  { from: 'A', to: 'E', weight: 9 },
  { from: 'B', to: 'F', weight: 8 },
  { from: 'A', to: 'F', weight: 12 },
]

const DIJKSTRA_FINAL_PREDECESSORS: Record<string, string | null> = {
  A: null,
  B: 'A',
  C: 'A',
  D: 'B',
  E: 'D',
  F: 'E',
}

function buildSetFixture(
  setId: SetId,
  wordleAnswer: string,
  wrongGuesses: string[],
  date: string,
  hour: number,
  currentHash: string,
  culprit: string,
): SetQaFixture {
  const hh = String(hour).padStart(2, '0')
  const timestampsUtc = Object.fromEntries(
    CHRONOLOGY.map((node, minute) => [node, `${date}T${hh}:${String(minute).padStart(2, '0')}:00Z`]),
  )
  const tiles = Array.from({ length: 16 }, (_, index) => `QA-${setId}-${String(index + 1).padStart(2, '0')}`)
  const qIds = [1, 2, 3, 4]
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
      modifiedUtcIso: `${date}T${hh}:40:00Z`,
    },
    deepDive: {
      answers: {
        tier15: qIds.map(q => `QATier15Item0Q${q}${setId}`),
        tier10: qIds.map(q => `QATier10Item0Q${q}${setId}`),
        tier6: qIds.map(q => `QATier6Item0Q${q}${setId}`),
        tier3: qIds.map(q => `QATier3Item0Q${q}${setId}`),
        tier1: qIds.map(q => `QATier1Item0Q${q}${setId}`),
      },
    },
    imageForensics: {
      calibrationSamples: [
        { label: 'Calibration Sample 1 (Clean)', classification: 'clean' },
        { label: 'Calibration Sample 2 (Manipulated)', classification: 'locally_manipulated' },
      ],
      manipulatedImageLabel: 'Archive Frame 2',
      classifications: [
        { imageId: 'img-1', value: 'reference_original' },
        { imageId: 'img-2', value: 'locally_manipulated' },
        { imageId: 'img-3', value: 'authentic_global_alternate' },
      ],
      localizationRect: [0.4, 0.4, 0.45, 0.45],
    },
    accessNetwork: {
      genuine: GENUINE_NETWORK,
      rejected: REJECTED_NETWORK,
      source: 'A',
    },
    dijkstra: {
      settlementOrder: ['B', 'C', 'D', 'E', 'F'],
      relaxationSteps: {
        'relaxation-1': {
          distances: { A: 0, B: 1, C: 1, D: 2, E: null, F: null },
          predecessors: { A: null, B: 'A', C: 'A', D: 'B', E: null, F: null },
        },
        'relaxation-2': {
          distances: { A: 0, B: 1, C: 1, D: 2, E: 3, F: 7 },
          predecessors: { A: null, B: 'A', C: 'A', D: 'B', E: 'D', F: 'D' },
        },
      },
      route: ['A', 'B', 'D', 'E', 'F'],
      cost: 4,
      finalPredecessors: DIJKSTRA_FINAL_PREDECESSORS,
    },
    evidenceSeal: {
      validCardTitles: [1, 2, 3, 4, 5].map(i => `Evidence Card ${i} (Valid)`),
      culprit,
    },
  }
}

export const SET_FIXTURES: Record<SetId, SetQaFixture> = {
  A: buildSetFixture(
    'A',
    'APPLE',
    ['CRANE', 'SLOTH', 'BRAIN', 'MANGO', 'GHOST', 'FLINT'],
    '2040-02-04',
    9,
    'qa-hash-alpha-6',
    'QA Culprit Alpha',
  ),
  B: buildSetFixture(
    'B',
    'ORBIT',
    ['CRANE', 'SLOTH', 'APPLE', 'MANGO', 'GHOST', 'FLINT'],
    '2040-02-05',
    11,
    'qa-hash-beta-6',
    'QA Culprit Beta',
  ),
  C: buildSetFixture(
    'C',
    'PRISM',
    ['CRANE', 'SLOTH', 'APPLE', 'MANGO', 'GHOST', 'FLINT'],
    '2040-02-06',
    14,
    'qa-hash-gamma-6',
    'QA Culprit Gamma',
  ),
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
