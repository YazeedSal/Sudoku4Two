import { api } from '../api/client'
import type { Id, SoloGame } from '../contract/rest'
import { storedShowMistakes } from './settings'

export const startLevel = (levelId: Id): Promise<SoloGame> =>
  api('startSoloGame', { body: { level_id: levelId, show_mistakes: storedShowMistakes() } })
