import { MessageSquarePlus } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { ChatComposer } from '@/components/chat/ChatComposer'
import { ChatMessageItem } from '@/components/chat/ChatMessageItem'
import { Button } from '@/components/ui/button'
import { EXAMPLE_QUESTIONS } from '@/lib/exampleQuestions'
import { useChatStore } from '@/store/chatStore'

export function ChatPage() {
  const messages = useChatStore((state) => state.messages)
  const isSending = useChatStore((state) => state.isSending)
  const send = useChatStore((state) => state.send)
  const reset = useChatStore((state) => state.reset)
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, isSending])

  return (
    <div className="flex h-full flex-col">
      <header className="flex items-center justify-between border-b px-4 py-3">
        <h1 className="font-semibold">Chat</h1>
        <Button variant="outline" size="sm" onClick={reset} disabled={messages.length === 0}>
          <MessageSquarePlus aria-hidden />
          New chat
        </Button>
      </header>

      <div role="log" aria-live="polite" className="min-h-0 flex-1 overflow-y-auto p-4">
        {messages.length === 0 ? (
          <div className="mx-auto flex max-w-xl flex-col items-center gap-4 pt-10 text-center">
            <h2 className="text-lg font-semibold">Ask a question about your sales data</h2>
            <p className="text-sm text-muted-foreground">
              The assistant turns business questions into SQL, charts and plain-language insights.
              Try one of these:
            </p>
            <div className="flex flex-wrap justify-center gap-2">
              {EXAMPLE_QUESTIONS.map((question) => (
                <Button
                  key={question}
                  variant="outline"
                  size="sm"
                  onClick={() => void send(question)}
                >
                  {question}
                </Button>
              ))}
            </div>
          </div>
        ) : (
          <div className="mx-auto flex max-w-3xl flex-col gap-4">
            {messages.map((message) => (
              <ChatMessageItem key={message.id} message={message} />
            ))}
            {isSending && <p className="text-sm text-muted-foreground">Thinking…</p>}
            <div ref={endRef} />
          </div>
        )}
      </div>

      <div className="border-t p-4">
        <div className="mx-auto max-w-3xl">
          <ChatComposer onSend={(text) => void send(text)} disabled={isSending} />
        </div>
      </div>
    </div>
  )
}
