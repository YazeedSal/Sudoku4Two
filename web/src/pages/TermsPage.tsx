import { Link } from 'react-router'
import { Page } from '../layout/Page'
import { Contact } from './Contact'
import './legal.css'

export function TermsPage() {
  return (
    <div className="legal">
      <Page title="Terms">
        <p>Sudoku4Two is free to use. By using it you agree to these few rules.</p>
        <ul>
          <li>Play fairly. No programs that play for you, and no other people’s accounts.</li>
          <li>Pick names that are not offensive and do not pretend to be somebody else.</li>
          <li>Do not attack or overload the site, or try to get at other people’s data.</li>
          <li>Keep your password to yourself. What is done with your account counts as yours.</li>
        </ul>
        <p>
          Results that break these rules may be removed, and so may accounts.
        </p>
        <p>
          The site comes as it is, without promises. It can have mistakes, be unavailable, change or
          close, and progress can be lost.
        </p>
        <p>
          You can stop at any time and <Link to="/account">delete your account</Link>. These terms may
          change; this page always shows the current ones.
        </p>
        <Contact />
      </Page>
    </div>
  )
}
