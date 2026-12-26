/**
 * A game says which level it is by id only. Its number, best time and neighbour are found in
 * the level list.
 */
import { api } from '../api/client'
import type { Difficulty, Id, LevelSummary } from '../contract/rest'

export interface LevelInfo {
  level: LevelSummary
  next: LevelSummary | null
}

const PAGE_SIZE = 100

export async function findLevel(
  difficulty: Difficulty,
  levelId: Id,
  signal?: AbortSignal,
): Promise<LevelInfo | null> {
  const get = (page: number) =>
    api('listLevels', { query: { difficulty, page, page_size: PAGE_SIZE }, signal })
  for (let page = 1; ; page++) {
    const { items, total } = await get(page)
    const index = items.findIndex((level) => level.level_id === levelId)
    if (index >= 0) {
      let next = items[index + 1] ?? null
      if (!next && page * PAGE_SIZE < total) next = (await get(page + 1)).items[0] ?? null
      return { level: items[index], next }
    }
    if (page * PAGE_SIZE >= total) return null
  }
}
