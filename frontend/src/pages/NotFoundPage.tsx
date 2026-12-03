import { Link } from 'react-router-dom'

export function NotFoundPage() {
  return (
    <div className="flex h-full flex-col items-center justify-center gap-2 p-8 text-center">
      <h1 className="text-lg font-semibold">Page not found</h1>
      <p className="text-sm text-muted-foreground">That address does not exist.</p>
      <Link to="/" className="text-sm font-medium text-primary underline-offset-4 hover:underline">
        Back to chat
      </Link>
    </div>
  )
}
