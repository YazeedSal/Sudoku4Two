import { BrowserRouter, Route, Routes } from 'react-router'
import { PlayPage } from './game/PlayPage'
import { Layout } from './layout/Layout'
import { usePageTitle } from './layout/usePageTitle'
import { DifficultyPage } from './levels/DifficultyPage'
import { JoinPage } from './live/JoinPage'
import { LivePage } from './live/LivePage'
import { TogetherPage } from './live/TogetherPage'
import { LevelsPage } from './levels/LevelsPage'
import { AccountPage } from './pages/AccountPage'
import { ForgotPasswordPage } from './pages/ForgotPasswordPage'
import { HomePage } from './pages/HomePage'
import { NotFoundPage } from './pages/NotFoundPage'
import { ResetPasswordPage } from './pages/ResetPasswordPage'
import { SignInPage } from './pages/SignInPage'
import { SignUpPage } from './pages/SignUpPage'
import { PracticePage } from './practice/PracticePage'
import { SessionProvider } from './session/SessionProvider'
import { tournamentRoutes } from './tournaments/routes'
import './pages/pages.css'

function Practice() {
  usePageTitle('Practice')
  return <PracticePage />
}

export default function App() {
  return (
    <SessionProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<HomePage />} />
            <Route path="practice" element={<Practice />} />
            <Route path="levels" element={<LevelsPage />} />
            <Route path="levels/:difficulty" element={<DifficultyPage />} />
            <Route path="play/:gameId" element={<PlayPage />} />
            <Route path="together" element={<TogetherPage />} />
            <Route path="join/:code" element={<JoinPage />} />
            <Route path="live/:gameId" element={<LivePage />} />
            {tournamentRoutes}
            <Route path="sign-in" element={<SignInPage />} />
            <Route path="sign-up" element={<SignUpPage />} />
            <Route path="forgot-password" element={<ForgotPasswordPage />} />
            <Route path="reset-password" element={<ResetPasswordPage />} />
            <Route path="account" element={<AccountPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </SessionProvider>
  )
}
