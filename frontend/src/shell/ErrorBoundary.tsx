import { Component, type ErrorInfo, type ReactNode } from 'react';
import { Button, Empty } from '../ui/ui';

export class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('The studio crashed', error, info.componentStack);
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <Empty
        title="This page stopped working"
        action={
          <>
            <Button variant="primary" onClick={() => this.setState({ error: null })}>
              Try again
            </Button>
            <Button onClick={() => location.assign('/')}>Go to all models</Button>
          </>
        }
      >
        <p>Your unsaved changes are still here if you try again. The error was: {this.state.error.message}</p>
      </Empty>
    );
  }
}
