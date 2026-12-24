import { Component } from "react";

import { Button, Card } from "./ui.jsx";

/** Keeps the menu usable when one page fails. React needs a class for this. */
export default class ErrorBoundary extends Component {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <Card className="mx-auto mt-10 max-w-lg p-8 text-center">
        <h1 className="text-xl font-semibold">This page stopped working</h1>
        <p className="mb-4 mt-2 text-sm text-muted">Reload it to continue. Anything you had not saved is lost.</p>
        <Button onClick={() => window.location.reload()}>Reload page</Button>
      </Card>
    );
  }
}
