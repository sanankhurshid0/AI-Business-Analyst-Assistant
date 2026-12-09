
import {
  ArrowUpRight,
  BarChart3,
  Database,
  MessageSquarePlus,
  Package,
  Sparkles,
  TrendingUp,
} from 'lucide-react'
import { useEffect, useRef } from 'react'
import { ChatComposer } from '@/components/chat/ChatComposer'
import { ChatMessageItem } from '@/components/chat/ChatMessageItem'
import { Button } from '@/components/ui/button'
import { EXAMPLE_QUESTIONS } from '@/lib/exampleQuestions'
import { useChatStore } from '@/store/chatStore'

const QUESTION_ICONS = [TrendingUp, Package, BarChart3, Database, Sparkles]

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
    <div className="flex h-[calc(100vh-9rem)] min-h-0 flex-col">
      {/* Chat header */}
      <header className="flex items-center justify-between border-b border-border pb-5">
        <div>
          <div className="flex items-center gap-2">
            <span className="size-2 rounded-full bg-[#91D936]" />
            <span className="text-[10px] font-semibold uppercase tracking-[0.18em] text-muted-foreground">
              AI-powered analytics
            </span>
          </div>
          <h1 className="mt-2 text-xl font-bold tracking-tight">
            AI Analyst Workspace
          </h1>
        </div>

        <Button
          variant="outline"
          size="sm"
          onClick={reset}
          disabled={messages.length === 0}
          className="rounded-xl"
        >
          <MessageSquarePlus aria-hidden />
          New chat
        </Button>
      </header>

      {/* Conversation */}
      <div
        role="log"
        aria-live="polite"
        className="min-h-0 flex-1 overflow-y-auto overscroll-contain py-6"
      >
        {messages.length === 0 ? (
          <div className="mx-auto flex w-full max-w-4xl flex-col items-center py-8 text-center md:py-12">
            {/* Welcome icon */}
            <div className="mb-6 flex size-16 items-center justify-center rounded-2xl bg-[#B7FF59] text-[#191C19] shadow-[0_8px_25px_rgba(183,255,89,0.20)]">
              <Sparkles className="size-8" />
            </div>

            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">
              Your business data, understood
            </p>

            <h2 className="mt-3 max-w-2xl text-3xl font-bold leading-tight tracking-tight md:text-4xl">
              Turn questions into
              <span className="relative mx-2 inline-block">
                <span className="relative z-10">insights.</span>
                <span className="absolute bottom-1 left-0 z-0 h-3 w-full -rotate-1 bg-[#B7FF59]/70" />
              </span>
            </h2>

            <p className="mt-4 max-w-xl text-sm leading-7 text-muted-foreground md:text-base">
              Ask anything about your retail business. Your AI analyst
              generates SQL, explores your data and helps you understand
              what's happening.
            </p>

            {/* Capability cards */}
            <div className="mt-9 grid w-full grid-cols-1 gap-3 text-left sm:grid-cols-3">
              <div className="rounded-2xl border border-border bg-card p-4 transition-all hover:-translate-y-1 hover:shadow-lg">
                <div className="mb-4 flex size-10 items-center justify-center rounded-xl bg-[#B7FF59]/30 text-[#3F651B]">
                  <Database className="size-5" />
                </div>
                <h3 className="text-sm font-bold">Ask in plain English</h3>
                <p className="mt-1 text-xs leading-5 text-muted-foreground">
                  Ask business questions without writing SQL yourself.
                </p>
              </div>

              <div className="rounded-2xl border border-border bg-card p-4 transition-all hover:-translate-y-1 hover:shadow-lg">
                <div className="mb-4 flex size-10 items-center justify-center rounded-xl bg-[#B7FF59]/30 text-[#3F651B]">
                  <BarChart3 className="size-5" />
                </div>
                <h3 className="text-sm font-bold">Analyze your data</h3>
                <p className="mt-1 text-xs leading-5 text-muted-foreground">
                  Explore KPIs, trends, comparisons and charts.
                </p>
              </div>

              <div className="rounded-2xl border border-border bg-card p-4 transition-all hover:-translate-y-1 hover:shadow-lg">
                <div className="mb-4 flex size-10 items-center justify-center rounded-xl bg-[#B7FF59]/30 text-[#3F651B]">
                  <TrendingUp className="size-5" />
                </div>
                <h3 className="text-sm font-bold">Discover insights</h3>
                <p className="mt-1 text-xs leading-5 text-muted-foreground">
                  Understand business performance and possible causes.
                </p>
              </div>
            </div>

            {/* Suggested questions */}
            <div className="mt-10 w-full text-left">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-bold">Try asking your analyst</h3>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Start with one of these business questions.
                  </p>
                </div>
                <span className="hidden text-[10px] font-semibold uppercase tracking-wider text-muted-foreground sm:block">
                  Suggested prompts
                </span>
              </div>

              <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                {EXAMPLE_QUESTIONS.map((question, index) => {
                  const Icon = QUESTION_ICONS[index % QUESTION_ICONS.length]

                  return (
                    <button
                      key={question}
                      type="button"
                      onClick={() => void send(question)}
                      disabled={isSending}
                      className="group flex items-center gap-3 rounded-xl border border-border bg-card p-4 text-left transition-all hover:border-[#A6E94D] hover:bg-[#B7FF59]/10 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-muted text-foreground transition-colors group-hover:bg-[#B7FF59]">
                        <Icon className="size-4" />
                      </span>

                      <span className="min-w-0 flex-1 text-sm font-medium">
                        {question}
                      </span>

                      <ArrowUpRight className="size-4 shrink-0 text-muted-foreground transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5" />
                    </button>
                  )
                })}
              </div>
            </div>
          </div>
        ) : (
          <div className="mx-auto flex w-full max-w-6xl flex-col gap-5">
            {messages.map((message) => (
              <ChatMessageItem key={message.id} message={message} />
            ))}

            {isSending && (
              <div className="flex items-center gap-3 text-sm text-muted-foreground">
                <span className="flex size-8 items-center justify-center rounded-xl bg-[#B7FF59] text-[#191C19]">
                  <Sparkles className="size-4" />
                </span>
                Your analyst is thinking...
              </div>
            )}

            <div ref={endRef} />
          </div>
        )}
      </div>

      {/* Message composer */}
      <div className="relative z-10 shrink-0 border-t border-border bg-background py-4">
        <div className="mx-auto w-full max-w-6xl">
          <ChatComposer
            onSend={(text) => void send(text)}
            disabled={isSending}
          />
          <p className="mt-2 text-center text-[10px] text-muted-foreground">
            AI-generated insights should be reviewed before making business decisions.
          </p>
        </div>
      </div>
    </div>
  )
}
