import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { SqlPreview } from '@/components/chat/SqlPreview'

const SQL = "SELECT name FROM regions WHERE name = 'West'"

describe('SqlPreview', () => {
  it('is collapsed until the user opens it', async () => {
    render(<SqlPreview sql={SQL} />)

    expect(screen.queryByLabelText('SQL query')).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Show SQL' }))

    expect(screen.getByLabelText('SQL query')).toHaveTextContent(SQL)
    expect(screen.getByRole('button', { name: 'Hide SQL' })).toHaveAttribute(
      'aria-expanded',
      'true',
    )
  })

  it('highlights SQL keywords and strings', async () => {
    render(<SqlPreview sql={SQL} />)
    await userEvent.click(screen.getByRole('button', { name: 'Show SQL' }))

    const code = screen.getByLabelText('SQL query')
    expect(code.querySelector('.hljs-keyword')).toHaveTextContent('SELECT')
    expect(code.querySelector('.hljs-string')).toHaveTextContent("'West'")
  })

  it('does not execute HTML inside the query', async () => {
    render(<SqlPreview sql={'SELECT "<img src=x onerror=alert(1)>"'} />)
    await userEvent.click(screen.getByRole('button', { name: 'Show SQL' }))

    expect(document.querySelector('img')).toBeNull()
  })

  it('copies the SQL to the clipboard', async () => {
    const user = userEvent.setup()
    const writeText = vi.spyOn(navigator.clipboard, 'writeText').mockResolvedValue()
    render(<SqlPreview sql={SQL} />)

    await user.click(screen.getByRole('button', { name: 'Show SQL' }))
    await user.click(screen.getByRole('button', { name: 'Copy' }))

    expect(writeText).toHaveBeenCalledWith(SQL)
    expect(await screen.findByRole('button', { name: 'Copied' })).toBeInTheDocument()
  })
})
