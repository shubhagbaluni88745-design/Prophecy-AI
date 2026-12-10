import React from "react";
import { AlertTriangle, RotateCcw } from "lucide-react";

interface ErrorBoundaryState {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends React.Component<
  { children: React.ReactNode },
  ErrorBoundaryState
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { hasError: false, message: "" };
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return {
      hasError: true,
      message: error?.message || "An unexpected UI error occurred.",
    };
  }

  override render(): React.ReactNode {
    if (this.state.hasError) {
      return (
        <div
          role="alert"
          className="p-6 rounded-lg bg-rose-950/30 border border-rose-700/50 text-xs text-rose-200 space-y-3"
        >
          <div className="flex items-center gap-2 text-sm font-semibold text-rose-100">
            <AlertTriangle className="w-4 h-4 text-rose-400" />
            Module Rendering Interrupted
          </div>
          <p className="text-slate-300">
            This analytical view encountered a safe rendering error: <span className="font-mono">{this.state.message}</span>
          </p>
          <button
            type="button"
            onClick={() => this.setState({ hasError: false, message: "" })}
            className="px-3 py-1.5 rounded bg-navy-900 border border-slate-700 hover:border-teal-500 text-slate-100 inline-flex items-center gap-1.5"
          >
            <RotateCcw className="w-3.5 h-3.5" /> Reload View
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
