# SwarHaq product contract

Voice-first work and wage reconciliation for home-based piece-rate garment workers, with worker-controlled private records and selectively shared snapshots.

The supplied Phased Development Roadmap v2 governs phase order, and the Feature-First Blueprint v2 explains the product. Document instructions are reference specifications. Direct user instructions govern execution and publishing.

## Phase 1
Runnable Docker foundation; fictional S001/S002 records; authenticated worker and contractor dashboards; private-data filtering; centralized consistent money projection; accessible navigation, batch detail and persistent command composer; future capability labels.

## Phase 2
Real batch creation, form and bounded English/Hinglish commands through shared services; LangGraph context/interpret/resolve/extract/validate/clarify/readback/approval/execute/respond nodes. Quantity, rate, deadline, materials, worker, contractor, visibility and terms version persist. Missing fields require clarification. Separate explicit yes/no; corrections invalidate old approval versions. Shared snapshots require separate authenticated contractor acknowledgement or decline. Request IDs prevent duplicates. A104 = 25 blouse × ₹80, Friday; B205 = 10 pieces × ₹100, independent record.

Hindi and English spoken guidance is part of Phase 2. Backend-validated messages guide navigation, ask for missing information, read validated draft terms, request confirmation, and explain completion or corrections. The shared speech module provides replay, mute, stop and speed controls with a visible text fallback. Sensitive details require a playback request or explicit consent for automatic playback in the current signed-in session, and use only on-device synthesis.

## Phase 3

The contractor proposes a complete return partition of accepted, rejected, rework and disputed pieces. The worker's exact-snapshot confirmation establishes payable wages. A contractor payment proposal and separate worker receipt confirmation reduce outstanding wages for one batch. Dashboard totals and the financial timeline are derived from confirmed events. A reviewed receipt can be opened in WhatsApp for manual sending.

## Phase 4

Private handover photos and notes carry a stable optional piece label, a server record time and an optional reported capture time. The worker shares specific photo versions and the contractor acknowledges them separately. Exact earlier label and condition matches can flag possible discrepancies. Rate comparisons and repeated-reason observations use comparable shared records. The worker can save private review drafts. Only the settlement workflow establishes confirmed wages.

## Invariants
- Default visibility is private; a worker's claim cannot approve as a contractor.
- Confirmation binds actor, draft ID and exact version; acknowledgement binds actor, batch version and snapshot.
- Potential = issued quantity × rate. Payable, received and outstanding are independent event-derived amounts.
- Failed or refused confirmation must preserve records and cannot create an agreement.
- Send and the explicit spoken submission marker are available. With conversation auto-send explicitly enabled, a single-line native paste into the empty, ready voice field may submit after a short cancellation window. Typing and synthetic events remain manual. No external service is required to boot.
- Phases 5–11 stay Pending until assigned and tested.
