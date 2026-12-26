/** The tournament calls, each correcting our idea of the server's time on the way. */
import { api } from '../api/client'
import type { CreateTournamentRequest, Id, JoinCode } from '../contract/rest'
import { timed } from './serverClock'

const own = (answer: { server_time: string }) => answer.server_time

export const listTournaments = (signal?: AbortSignal) =>
  timed(
    () => api('listTournaments', { signal }),
    (list) => list.items[0]?.server_time,
  )

export const getTournament = (id: Id, signal?: AbortSignal) =>
  timed(() => api('getTournament', { params: { tournament_id: id }, signal }), own)

export const findByCode = (code: JoinCode, signal?: AbortSignal) =>
  timed(() => api('getTournamentByCode', { params: { join_code: code }, signal }), own)

export const createTournament = (body: CreateTournamentRequest) =>
  timed(() => api('createTournament', { body }), own)

export const joinTournament = (id: Id, join_code: JoinCode | null) =>
  timed(
    () => api('joinTournament', { params: { tournament_id: id }, body: { join_code } }),
    own,
  )

export const startTournament = (id: Id) =>
  timed(() => api('startTournament', { params: { tournament_id: id } }), own)

export const cancelTournament = (id: Id) =>
  timed(() => api('cancelTournament', { params: { tournament_id: id } }), own)

export const getStandings = (id: Id, signal?: AbortSignal) =>
  api('getTournamentStandings', { params: { tournament_id: id }, signal })
