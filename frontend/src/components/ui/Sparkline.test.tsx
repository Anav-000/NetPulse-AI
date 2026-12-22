import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { Sparkline } from '../ui/Sparkline'

describe('Sparkline component', () => {
  it('renders nothing with fewer than 2 finite samples (never fabricates history)', () => {
    const empty = render(<Sparkline data={[]} />)
    expect(empty.container.querySelector('svg')).toBeNull()

    const single = render(<Sparkline data={[98.4]} />)
    expect(single.container.querySelector('svg')).toBeNull()

    const nulls = render(<Sparkline data={[null, 95, null]} />)
    expect(nulls.container.querySelector('svg')).toBeNull()
  })

  it('splits SVG path segments across null outage gaps instead of coercing to zero', () => {
    const { container } = render(<Sparkline data={[20, 22, null, 25, 24]} />)
    const paths = container.querySelectorAll('path')
    expect(paths.length).toBe(2)
  })
})
