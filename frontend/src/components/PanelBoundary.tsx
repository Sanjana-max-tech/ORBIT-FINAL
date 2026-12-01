import { Component, type ReactNode } from "react";

type Props = { children: ReactNode; label: string };

export class PanelBoundary extends Component<Props, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    return this.state.failed
      ? <p className="empty-state" role="alert">{this.props.label} could not be displayed.</p>
      : this.props.children;
  }
}
