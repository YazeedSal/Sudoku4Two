import type { CellMark } from '../board/Board'
import type { CellIndex, SoloHint } from '../contract/rest'

/** A hint is first only where to look; `full` adds why, one step at a time. */
export interface HintView {
  full: boolean
  step: number
}

/** A wrong digit is not a puzzle to be solved: it is said at once. */
export const isFull = (hint: SoloHint, view: HintView) => view.full || hint.kind === 'wrong_digit'

export function hintMarks(hint: SoloHint, view: HintView): Map<CellIndex, CellMark> {
  const marks = new Map<CellIndex, CellMark>()
  const at = (cell: CellIndex) => {
    const mark = marks.get(cell) ?? {}
    marks.set(cell, mark)
    return mark
  }
  const full = isFull(hint, view)
  const step = hint.steps[full ? view.step : 0]
  for (const cell of step.area) at(cell).area = true
  if (!full) return marks
  for (const cell of step.cells) at(cell).key = true
  for (const { cell, digit } of step.remove) (at(cell).remove ??= []).push(digit)
  if (step.place) at(step.place.cell).place = step.place.digit
  return marks
}
