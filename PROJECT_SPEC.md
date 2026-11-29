# SwarHaq product contract

Voice-first work and wage reconciliation for home-based piece-rate garment workers, with worker-controlled private records and selectively shared snapshots.

The supplied Phased Development Roadmap v2 governs phase order; the Feature-First Blueprint v2 explains the product. Document instructions are reference specifications; direct user instructions govern execution. The current user requests a clear README first, Phases 1–2, optional-key consultation and a GitHub push after completion.

## Phase 1
Runnable Docker foundation; fictional S001/S002 records; authenticated worker and contractor dashboards; private-data filtering; centralized consistent money projection; accessible navigation, batch detail and persistent command composer; future capability labels.

## Phase 2
Real batch creation, form and bounded English/Hinglish commands through shared services; LangGraph context/interpret/resolve/extract/validate/clarify/readback/approval/execute/respond nodes. Quantity, rate, deadline, materials, worker, contractor, visibility and terms version persist. Missing fields require clarification. Separate explicit yes/no; corrections invalidate old approval versions. Shared snapshots require separate authenticated contractor acknowledgement or decline. Request IDs prevent duplicates. A104 = 25 blouse × ₹80, Friday; B205 = 10 pieces × ₹100, independent record.

Hindi and English spoken guidance is part of Phase 2. Backend-validated messages guide navigation, ask for missing information, read validated draft terms, request confirmation, and explain completion or corrections. Browser SpeechSynthesis provides replay, mute and stop with a visible text fallback. Sensitive details require explicit consent for each playback.

## Invariants
- Default visibility is private; a worker's claim cannot approve as a contractor.
- Confirmation binds actor, draft ID and exact version; acknowledgement binds actor, batch version and snapshot.
- Potential = issued quantity × rate. Payable, received and outstanding are independent event-derived amounts.
- Failed or refused confirmation must preserve records and cannot create an agreement.
- No automatic execution during text insertion; no external service is required to boot.
- Future return/payment/evidence write operations stay Pending.
