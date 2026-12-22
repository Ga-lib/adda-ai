/** The striped tea-stall awning across the top of every screen. */
export function Awning() {
  return (
    <svg className="awning" aria-hidden="true">
      <defs>
        <pattern id="stripes" width="64" height="32" patternUnits="userSpaceOnUse">
          <path className="stripe-brick" d="M0 0h32v18a16 13 0 0 1-32 0z" />
          <path className="stripe-cream" d="M32 0h32v18a16 13 0 0 1-32 0z" />
        </pattern>
      </defs>
      <rect width="100%" height="32" fill="url(#stripes)" />
    </svg>
  )
}

/** A stall tea glass. The steam moves only while Adda is thinking. */
export function TeaGlass({ steaming = false }: { steaming?: boolean }) {
  return (
    <svg
      className={steaming ? 'tea-glass steaming' : 'tea-glass'}
      viewBox="0 0 48 64"
      aria-hidden="true"
    >
      <g className="steam">
        <path d="M17 17q-4-4 0-8t0-8" />
        <path d="M24 17q-4-4 0-8t0-8" />
        <path d="M31 17q-4-4 0-8t0-8" />
      </g>
      <path className="tea" d="M9.500 29h29l-3 30h-23z" />
      <path className="glass" d="M8 22h32l-4 38q-.2 2-2.200 2H14.200q-2 0-2.200-2z" />
      <path className="ribs" d="M17.500 44l1 14M24 44v14M30.500 44l-1 14" />
    </svg>
  )
}
