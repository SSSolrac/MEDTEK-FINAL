import { Component, type ReactNode } from "react";

export default class AppErrorBoundary extends Component<
  { children: ReactNode },
  { failed: boolean }
> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (this.state.failed) {
      return (
        <main className="state" role="alert">
          <h1>MedTek could not finish loading</h1>
          <p>Refresh the page to try again.</p>
          <button type="button" onClick={() => window.location.reload()}>
            Refresh MedTek
          </button>
          <a href="/">Go to overview</a>
        </main>
      );
    }
    return this.props.children;
  }
}
