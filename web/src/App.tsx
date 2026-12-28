import { BrowserRouter, Route, Routes } from 'react-router'
import { PlayPage } from './game/PlayPage'
import { ErrorBoundary } from './layout/ErrorBoundary'
import { Layout } from './layout/Layout'
import { usePageTitle } from './layout/usePageTitle'
import { DifficultyPage } from './levels/DifficultyPage'
import { JoinPage } from './live/JoinPage'
import { LivePage } from './live/LivePage'
import { TogetherPage } from './live/TogetherPage'
import { LevelsPage } from './levels/LevelsPage'
import { ConnectionProvider } from './net/ConnectionProvider'
import { NeedsConnection } from './net/NeedsConnection'
import { OfflinePage } from './offline/OfflinePage'
import { OfflinePlayPage } from './offline/OfflinePlayPage'
import { OfflineSync } from './offline/OfflineSync'
import { AccountPage } from './pages/AccountPage'
import { ForgotPasswordPage } from './pages/ForgotPasswordPage'
import { HomePage } from './pages/HomePage'
import { NotFoundPage } from './pages/NotFoundPage'
import { ResetPasswordPage } from './pages/ResetPasswordPage'
import { SignInPage } from './pages/SignInPage'
import { SignUpPage } from './pages/SignUpPage'
import { LeaderboardPage } from './leaderboard/LeaderboardPage'
import { PracticePage } from './practice/PracticePage'
import { PrivacyPage } from './pages/PrivacyPage'
import { TermsPage } from './pages/TermsPage'
import { ProfilePage } from './profile/ProfilePage'
import { SessionProvider } from './session/SessionProvider'
import { AddFriendPage } from './social/AddFriendPage'
import { FriendsPage } from './social/FriendsPage'
import { SocialProvider } from './social/SocialProvider'
import { tournamentRoutes } from './tournaments/routes'
import './pages/pages.css'

function Practice() {
  usePageTitle('Practice')
  return <PracticePage />
}

export default function App() {
  return (
    <ErrorBoundary>
      <SessionProvider>
        <ConnectionProvider>
          <OfflineSync />
          <SocialProvider>
            <BrowserRouter>
              <Routes>
                <Route element={<Layout />}>
                  <Route index element={<HomePage />} />
                  <Route path="practice" element={<Practice />} />
                  <Route path="levels" element={<LevelsPage />} />
                  <Route path="levels/:difficulty" element={<DifficultyPage />} />
                  <Route path="play/:gameId" element={<PlayPage />} />
                  <Route path="offline" element={<OfflinePage />} />
                  <Route path="offline/play/:levelId" element={<OfflinePlayPage />} />
                  <Route path="account" element={<AccountPage />} />
                  <Route path="sign-in" element={<SignInPage />} />
                  <Route path="sign-up" element={<SignUpPage />} />
                  <Route path="forgot-password" element={<ForgotPasswordPage />} />
                  <Route path="reset-password" element={<ResetPasswordPage />} />
                  <Route path="privacy" element={<PrivacyPage />} />
                  <Route path="terms" element={<TermsPage />} />
                  <Route element={<NeedsConnection />}>
                    <Route path="together" element={<TogetherPage />} />
                    <Route path="join/:code" element={<JoinPage />} />
                    <Route path="live/:gameId" element={<LivePage />} />
                    {tournamentRoutes}
                    <Route path="friends" element={<FriendsPage />} />
                    <Route path="friends/add/:code" element={<AddFriendPage />} />
                    <Route path="leaderboard" element={<LeaderboardPage />} />
                    <Route path="profile" element={<ProfilePage />} />
                  </Route>
                  <Route path="*" element={<NotFoundPage />} />
                </Route>
              </Routes>
            </BrowserRouter>
          </SocialProvider>
        </ConnectionProvider>
      </SessionProvider>
    </ErrorBoundary>
  )
}
