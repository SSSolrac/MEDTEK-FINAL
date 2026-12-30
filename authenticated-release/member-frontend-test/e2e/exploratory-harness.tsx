// Test-only mount for exercising the evidence panel without production data.
import { createRoot } from "react-dom/client";
import { ExploratoryReplicationEvidence } from "../src/components/ExploratoryReplicationEvidence";

createRoot(document.getElementById("root")!).render(<ExploratoryReplicationEvidence />);
