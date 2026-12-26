import { useNavigate } from 'react-router'
import { Field, Submit } from '../forms/Field'
import { useForm } from '../forms/useForm'
import { CODE_ERROR, normaliseCode } from './code'

/** Takes a code to its invite page. Nothing is asked of the server here. */
export function CodeForm() {
  const navigate = useNavigate()
  const form = useForm({
    initial: { code: '' },
    check: ({ code }) => ({ code: normaliseCode(code) ? undefined : CODE_ERROR }),
    async send({ code }) {
      navigate(`/tournaments/join/${normaliseCode(code)}`)
    },
  })
  return (
    <form className="form" {...form.props}>
      <Field
        label="Tournament code"
        autoCapitalize="characters"
        autoComplete="off"
        autoCorrect="off"
        spellCheck={false}
        {...form.field('code')}
      />
      <Submit busy={form.busy} failure={form.failure} busyText="Opening…">
        Open
      </Submit>
    </form>
  )
}
