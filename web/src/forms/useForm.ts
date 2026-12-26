import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ApiError } from '../api/client'
import { friendlyMessage } from '../api/messages'

export type Errors<Name extends string> = Partial<Record<Name, string>>

interface Options<Name extends string> {
  initial: Record<Name, string>
  /** What is wrong before anything is sent. */
  check: (values: Record<Name, string>) => Errors<Name>
  send: (values: Record<Name, string>) => Promise<void>
  /** Which field a failed call is about, and what to say there. Otherwise: under the form. */
  fieldError?: (error: ApiError) => Errors<Name> | null
  /** What to say under the form about any other failure. */
  failureMessage?: (error: unknown) => string
}

/**
 * The state of one form: its values, errors, and whether it is being sent. It cannot be sent
 * twice at once, and after a failure the first wrong field gets the focus.
 */
export function useForm<Name extends string>(options: Options<Name>) {
  const [values, setValues] = useState(options.initial)
  const [{ errors, failure, attempt }, setResult] = useState<{
    errors: Errors<Name>
    failure: string
    attempt: number
  }>({ errors: {}, failure: '', attempt: 0 })
  const [busy, setBusy] = useState(false)
  const sending = useRef(false)
  const form = useRef<HTMLFormElement>(null)

  // After rendering, so that the field already says what is wrong when it gets the focus.
  useEffect(() => {
    if (attempt === 0) return
    form.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
  }, [attempt])

  const fail = (next: Errors<Name>, message = '') =>
    setResult((previous) => ({ errors: next, failure: message, attempt: previous.attempt + 1 }))

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (sending.current) return
    const problems = options.check(values)
    if (Object.values(problems).some(Boolean)) return fail(problems)
    sending.current = true
    setBusy(true)
    setResult((previous) => ({ ...previous, errors: {}, failure: '' }))
    try {
      await options.send(values)
    } catch (error) {
      const fields = error instanceof ApiError ? (options.fieldError?.(error) ?? null) : null
      if (fields) fail(fields)
      else fail({}, (options.failureMessage ?? friendlyMessage)(error))
    } finally {
      sending.current = false
      setBusy(false)
    }
  }

  return {
    values,
    errors,
    failure,
    busy,
    reset: () => setValues(options.initial),
    props: { ref: form, onSubmit: submit, noValidate: true },
    field: (name: Name) => ({
      name,
      value: values[name],
      error: errors[name],
      onChange: (value: string) => {
        setValues((previous) => ({ ...previous, [name]: value }))
        setResult((previous) => ({ ...previous, errors: { ...previous.errors, [name]: undefined } }))
      },
    }),
  }
}

/** The fields the server rejected, with our own texts: the server's are for programmers. */
export function rejectedFields<Name extends string>(
  error: ApiError,
  texts: Partial<Record<string, [Name, string]>>,
): Errors<Name> | null {
  const found: Errors<Name> = {}
  for (const { field } of error.fields) {
    const match = texts[field]
    if (match) found[match[0]] = match[1]
  }
  return Object.keys(found).length > 0 ? found : null
}
