import { Component, type ErrorInfo, type ReactNode } from "react";
import { Link } from "react-router-dom";

interface ErrorBoundaryProps {
  children: ReactNode;
  fallbackTitle?: string;
}

interface ErrorBoundaryState {
  hasError: boolean;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  public constructor(props: ErrorBoundaryProps) {
    super(props);
    this.state = { hasError: false };
  }

  public static getDerivedStateFromError(): ErrorBoundaryState {
    return { hasError: true };
  }

  public componentDidCatch(error: Error, errorInfo: ErrorInfo): void {
    console.error("UI boundary caught an error", error, errorInfo);
  }

  public render(): ReactNode {
    if (this.state.hasError) {
      return (
        <div className="mx-auto flex min-h-screen w-full max-w-4xl items-center justify-center p-4">
          <section className="card-shell w-full max-w-xl space-y-4 p-6 text-center">
            <h1 className="brand-heading text-4xl">{this.props.fallbackTitle ?? "Panel Error"}</h1>
            <p className="panel-subtle">
              The page hit an unexpected error. You can safely return home and reload.
            </p>
            <div className="flex justify-center gap-2">
              <button
                type="button"
                onClick={() => window.location.reload()}
                className="rounded border border-[var(--accent-gold)] px-3 py-1 text-sm text-[var(--accent-gold)]"
              >
                Reload
              </button>
              <Link
                to="/"
                className="rounded border border-[var(--line)] px-3 py-1 text-sm text-[var(--text-muted)]"
              >
                Back Home
              </Link>
            </div>
          </section>
        </div>
      );
    }
    return this.props.children;
  }
}
