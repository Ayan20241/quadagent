import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import Benchmark from "./Benchmark";
import Metrics from "./Metrics";
import Digest from "./Digest";
import Compare from "./Compare";
import Gallery from "./Gallery";
import Embed from "./Embed";
import ApiKeys from "./ApiKeys";
import Verify from "./Verify";
import Status from "./Status";
import ApiDocs from "./ApiDocs";
import Extension from "./Extension";
import "./index.css";

const path = window.location.pathname;
const Page = path.startsWith("/benchmark") ? Benchmark : path.startsWith("/metrics") ? Metrics : path.startsWith("/digest") ? Digest : path.startsWith("/compare") ? Compare : path.startsWith("/gallery") ? Gallery : path.startsWith("/embed") ? Embed : path.startsWith("/api-keys") ? ApiKeys : path.startsWith("/verify") ? Verify : path.startsWith("/status") ? Status : path.startsWith("/api-docs") ? ApiDocs : path.startsWith("/extension") ? Extension : App;

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Page />
  </StrictMode>,
);
