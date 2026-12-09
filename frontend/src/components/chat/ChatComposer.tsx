
import { ArrowUp } from 'lucide-react'
import { useState, type FormEvent, type KeyboardEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'

interface ChatComposerProps {
  onSend: (text: string) => void
  disabled?: boolean
}

/** The message box. Enter sends, Shift+Enter adds a new line. */
export function ChatComposer({ onSend, disabled = false }: ChatComposerProps) {
  const [value, setValue] = useState('')
  const canSend = value.trim().length > 0 && !disabled

  function submit(): void {
    if (!canSend) return
    onSend(value.trim())
    setValue('')
  }

  function handleSubmit(event: FormEvent): void {
    event.preventDefault()
    submit()
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>): void {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      submit()
    }
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="flex items-end gap-3 rounded-2xl border border-border/80 bg-white p-3 shadow-sm transition-all focus-within:border-[#B7FF59] focus-within:shadow-md"
    >
      <Textarea
        aria-label="Ask a business question"
        placeholder="Ask about revenue, customers, products..."
        rows={2}
        value={value}
        onChange={(event) => setValue(event.target.value)}
        onKeyDown={handleKeyDown}
        disabled={disabled}
        className="min-h-[56px] flex-1 resize-none border-0 bg-transparent px-2 py-3 text-sm shadow-none placeholder:text-muted-foreground focus-visible:ring-0"
      />

      <Button
        type="submit"
        aria-label="Send"
        disabled={!canSend}
        className="mb-1 h-11 w-11 shrink-0 rounded-xl bg-[#B7FF59] text-[#191C19] shadow-none hover:bg-[#A5ED48] disabled:bg-muted disabled:text-muted-foreground"
      >
        <ArrowUp className="h-5 w-5" aria-hidden="true" />
      </Button>
    </form>
  )
}
