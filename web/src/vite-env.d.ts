/// <reference types="vite/client" />

// react-plotly.js does not ship first-class React 18 types in a way the
// strict build likes; a minimal shim keeps tsc happy without pulling the
// full @types package into the build graph.
declare module "react-plotly.js" {
  import * as React from "react";
  interface PlotParams {
    data: unknown[];
    layout?: Record<string, unknown>;
    config?: Record<string, unknown>;
    style?: React.CSSProperties;
    useResizeHandler?: boolean;
    className?: string;
  }
  const Plot: React.ComponentType<PlotParams>;
  export default Plot;
}

declare module "plotly.js-dist-min";
