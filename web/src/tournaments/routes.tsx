import { Route } from 'react-router'
import { CreatePage } from './CreatePage'
import { JoinPage } from './JoinPage'
import { PlayTournamentPage } from './PlayTournamentPage'
import { TournamentPage } from './TournamentPage'
import { TournamentsPage } from './TournamentsPage'

export const tournamentRoutes = (
  <Route path="tournaments">
    <Route index element={<TournamentsPage />} />
    <Route path="new" element={<CreatePage />} />
    <Route path="join/:code" element={<JoinPage />} />
    <Route path=":tournamentId" element={<TournamentPage />} />
    <Route path=":tournamentId/play" element={<PlayTournamentPage />} />
  </Route>
)
