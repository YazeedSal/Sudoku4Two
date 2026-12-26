import './counter.css'

export function MistakeCounter({ mistakes, limit }: { mistakes: number | null; limit: number }) {
  if (mistakes === null) return <p className="counter">Mistakes are hidden</p>
  return (
    <p className="counter">
      Mistakes <strong>{mistakes}</strong> of {limit}
      <span className="pips" aria-hidden="true">
        {Array.from({ length: limit }, (_, i) => (
          <span key={i} className={i < mistakes ? 'pip pip-used' : 'pip'} />
        ))}
      </span>
    </p>
  )
}
