# Assistant Architecture

**Not operationally validated.** See the [safety policy](safety-policy.md).

Milestone 9 implements a local, provider-neutral Grid Operations Assistant. It
uses only governed repository evidence from reports, metrics, manifests, outputs,
documentation, and contracts.

```mermaid
flowchart TD
    A["Approved reports, metrics, and manifests"] --> B["Source governance and extraction"]
    B --> C["Chunking and local index"]
    C --> D["Exact allow-list match, then retrieval from one approved file"]
    D --> E["Containment checks"]
    E --> F["Retrieved, unverified extracts"]
    E --> G["Refusal or qualification"]
    F --> H["Citations, audit, metrics, and reports"]
    G --> H
```

No Azure AI Foundry, Azure AI Search, Azure OpenAI, external model, internet
access, or operational action is used.
