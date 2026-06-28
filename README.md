# Order Assistant Multi-Tool Agent Pipeline

## Scenario Selection & Tool Architecture

For this assessment, I built an automated **Order Assistant Agent** using a custom Python Reason-Act-Observe loop powered by `gemini-3.1-flash-lite`. The architecture mounts three specific tools designed to process e-commerce support workflows:

1. `lookup_order`: Ingests an alphanumeric identifier string, scans `orders.json`, and extracts key entity fields.
2. `check_warranty`: Takes an ISO purchase date and coverage timeline, cross-referencing it with the reference calendar timeline to determine active coverage statuses.
3. `calculate`: Accepts raw strings of arithmetic configurations and evaluates mathematical products safely.

## Reliability Protections

To establish industrial-grade execution stability, the tracking loop incorporates a hardcoded **Step Limit cap** set at 5 iterations. If the model experiences routing hallucinations or slips into an infinite logical cycle, the orchestration framework catches the loop exception, halts API consumption, and gracefully exits with a structured error log notification to protect application resources.

## Safety Mitigations

This setup treats all incoming tool input parameters as untrusted data payloads. Before any data reaches a backend execution block (like Python's `eval()`), custom regex whitelists evaluate parameter structures:

- `calculate` enforces a strict regex validator (`^[0-9\s\+\-\*\/\(\)\.]+$`) to block unauthorized character input or injection attacks.
- `lookup_order` forces strict regex constraints (`^A[0-9]{4}$`) to neutralize formatting exploits or malicious string insertions.
