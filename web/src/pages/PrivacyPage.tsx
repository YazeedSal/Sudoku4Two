import { Link } from 'react-router'
import { Page } from '../layout/Page'
import { Contact } from './Contact'
import './legal.css'

// Keep this true: it says what the server and the website really store.
export function PrivacyPage() {
  return (
    <div className="legal">
      <Page title="Privacy">
        <p>What Sudoku4Two stores, who can see it and how to delete it.</p>

        <h2>What the server stores</h2>
        <p>
          Just looking around does not make a player. When you start to play without an account, the
          server makes a guest with a random name.
        </p>
        <ul>
          <li>
            For an account: your username, display name, email and the date you joined. Your password
            is stored only in scrambled form (a hash).
          </li>
          <li>
            Your play: games, moves, notes, mistakes, hints, times, results and XP. In tournaments
            also the time between your digits, to spot results that no person could reach.
          </li>
          <li>
            For friends: your friends, requests, blocks, room invites, your invite code, and when you
            were last here.
          </li>
          <li>
            If you turn on notifications: your choices and the address your browser gives for sending
            them.
          </li>
          <li>Sign-ins and password reset links, only as fingerprints (hashes).</li>
        </ul>

        <h2>How long</h2>
        <p>
          Your account and your play are kept until you delete the account. A guest is kept until you
          delete the guest data; guests who have not played for a long time may be removed.
        </p>
        <p>
          A sign-in lasts 30 days (180 for a guest) and is renewed while you keep visiting. A reset
          link works once, for a short time. Its fingerprint is removed when you change your password,
          or when you ask for another link a day or more later.
        </p>

        <h2>On your device</h2>
        <p>
          One cookie keeps you signed in, also as a guest. There are no advertising or tracking
          cookies and no analytics.
        </p>
        <p>
          Your browser also keeps your player name, your settings, which games you have open, the
          levels and results you saved for offline play, and the site’s own files, so that it opens
          without a connection. Clearing the site’s data in your browser removes all of it.
        </p>

        <h2>What other players see</h2>
        <ul>
          <li>Never your email.</li>
          <li>In a game with you: your display name and how far you are. In co-op also your digits and which cell you are on.</li>
          <li>In a tournament: your display name, how many puzzles you solved and when.</li>
          <li>On the leaderboard (accounts only): your username, display name, level and XP.</li>
          <li>
            Friends also see whether you are online and what you are playing. You can hide that on
            the friends page.
          </li>
        </ul>

        <h2>Who else handles data</h2>
        <ul>
          <li>
            A hosting company runs the server and the database. The server and the host keep
            technical logs, which can include your IP address and the pages asked for.
          </li>
          <li>
            Password reset emails are sent through Brevo, an email service. It receives your email
            address and the email, including the link, and records what happens to it, such as
            delivery and possibly opening it or following a link.
          </li>
          <li>
            Notifications travel encrypted through your browser’s maker (such as Google, Mozilla,
            Microsoft or Apple).
          </li>
        </ul>
        <p>
          To stop abuse the server counts attempts by IP address, and by the name or email typed when
          signing in or asking for a reset. These counts are only in its memory.
        </p>

        <h2>Deleting</h2>
        <p>
          You can delete your account or guest data on <Link to="/account">your account page</Link>.
          Signing out does not delete anything.
        </p>
        <p>
          Deleting removes your name, email, password, solo games, XP, friends and notification
          settings. Races, co-op games and tournaments you took part in stay for the others, with you
          shown as “Deleted player”. A tournament you hosted keeps the name you gave it. Copies in the
          host’s backups and logs may remain for a while.
        </p>

        <Contact />
      </Page>
    </div>
  )
}
