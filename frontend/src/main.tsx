import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import Benchmark from "./Benchmark";
import Metrics from "./Metrics";
import "./index.css";

const path = window.location.pathname;
const Page = path.startsWith("/benchmark") ? Benchmark : path.startsWith("/metrics") ? Metrics : App;

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Page />
  </StrictMode>,
);
